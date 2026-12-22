"""Numbers of Japanese and English text: what they are worth, and when two are the same."""

from __future__ import annotations

import time
from decimal import Decimal

import pytest

from scitex_sdk.numbers_in_text import find_numbers, same_value


def _one(text: str):
    (number,) = find_numbers(text)
    return number


@pytest.mark.parametrize(
    ("text", "value", "unit"),
    [
        ("14,008台", "14008", "台"),
        ("1万4,008台", "14008", "台"),
        ("1万4008台", "14008", "台"),
        ("１万４，００８台", "14008", "台"),
        ("2万台", "20000", "台"),
        ("383億円", "38300000000", "円"),
        ("38,260百万円", "38260000000", "円"),
        ("32億7,100万円", "3271000000", "円"),
        ("3万5千人", "35000", "人"),
        ("157円56銭", "157.56", "円"),
        ("△6.8%", "-6.8", "%"),
        ("▲6.8％", "-6.8", "％"),
        ("−0.1ポイント", "-0.1", "ポイント"),
        ("＋1.2%", "1.2", "%"),
        ("1.35倍", "1.35", "倍"),
        ("6カ月連続", "6", "カ月"),
        ("38件", "38", "件"),
        ("1.2 million", "1200000", ""),
        ("3.5 percent", "3.5", "percent"),
        ("10kmの道", "10", "km"),
        ("受注3億円", "300000000", "円"),
        ("発表14,008台", "14008", "台"),
    ],
)
def test_a_number_is_read_with_its_scale_sign_and_unit(text, value, unit):
    # Arrange
    expected = (Decimal(value), unit, "value")
    # Act
    number = _one(text)
    # Assert
    assert (number.value, number.unit, number.kind) == expected


@pytest.mark.parametrize(
    "text",
    [
        "2026年", "10月", "1月号", "2026-10", "2026/12/23", "7～9月期", "07:28", "v10", "0.5.30",
        "第3", "図2", "表1", "注3", "D9", "L5", "34ページ", "p. 12", "3件", "2つ", "1st", "1. 直しました",
        "(1) 直しました", "shihyo202612.xlsx", "3番目", "2人目",
    ],
)  # fmt: skip
def test_what_only_names_something_is_no_value(text):
    # Arrange
    expected = {"other"}
    # Act
    kinds = {number.kind for number in find_numbers(text)}
    # Assert
    assert kinds == expected


def test_an_identifier_holds_no_value():
    # Arrange
    text = "4f60bf4"
    # Act
    values = [number for number in find_numbers(text) if number.kind == "value"]
    # Assert
    assert values == []


def test_the_quoted_dollar_is_no_value_but_its_price_is():
    # Arrange
    text = "1ドル＝157円56銭"
    # Act
    values = [number.value for number in find_numbers(text) if number.kind == "value"]
    # Assert
    assert values == [Decimal("157.56")]


def test_the_place_in_the_text_holds_the_number_as_written():
    # Arrange
    text = "9月は１万３，７９０台で、前年比 △2.8％だった。"
    # Act
    written = [text[n.start : n.end] for n in find_numbers(text) if n.kind == "value"]
    # Assert
    assert written == ["１万３，７９０台", "△2.8％"]


def test_a_dash_between_two_numbers_is_no_minus():
    # Arrange
    text = "10-20台"
    # Act
    values = [number.value for number in find_numbers(text)]
    # Assert
    assert values == [10, 20]


def test_two_amounts_side_by_side_stay_two():
    # Arrange
    text = "3万5万"
    # Act
    values = [number.value for number in find_numbers(text)]
    # Assert
    assert values == [30000, 50000]


@pytest.mark.parametrize(
    ("said", "given", "same"),
    [
        ("1万4,008台", "14,008", True),
        ("1万4,008台", "14,008台", True),
        ("383億円", "38,260百万円", True),
        ("383億円", "38,260", True),
        ("1.2%", "1.23％", True),
        ("6.8%", "△6.8%", True),
        ("157円56銭", "157.56", True),
        ("5店舗", "5店", True),
        ("1万4,008台", "1万3,790台", False),
        ("2万台", "14,008台", False),
        ("384億円", "38,260百万円", False),
        ("6.8台", "6.8%", False),
        ("1.0%", "1.0ポイント", False),
        ("＋6.8%", "△6.8%", False),
        ("3億円", "3", False),
        ("0%", "0.4%", True),
        ("14,008台", "14,009台", False),
    ],
)
def test_two_numbers_are_the_same_value_or_not(said, given, same):
    # Arrange
    a, b = _one(said), _one(given)
    # Act
    both_ways = (same_value(a, b), same_value(b, a))
    # Assert
    assert both_ways == (same, same)


@pytest.mark.parametrize(
    "text",
    [
        "", None, 42, "△", "-", ".", ",,,", "1,", "1.", "万", "9" * 100_000, "1," * 5_000, "1.1." * 5_000,
        "9" * 38 + "兆", "٣٤ ² ½ 三", "\x00\ud8001", "1-" * 5_000, "1、" * 5_000, "0" * 39,
    ],
    ids=lambda value: repr(value)[:14],
)  # fmt: skip
def test_no_input_raises(text):
    # Arrange
    numbers = find_numbers(text)
    # Act
    answers = {same_value(a, b) for a in numbers[:30] for b in numbers[:30]}
    # Assert
    assert answers <= {True, False}


def test_a_long_text_is_read_quickly():
    # Arrange
    text = "9月の新車販売台数は1万3,790台で前年比＋1.2%、大型小売店は383億円だった。" * 4_000
    begun = time.perf_counter()
    # Act
    find_numbers(text)
    # Assert
    assert time.perf_counter() - begun < 5
