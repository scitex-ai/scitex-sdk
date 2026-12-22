"""Numbers in Japanese and English text: read them, and say when two are the same value.

For a host that checks what an AI says against what it was given: a table holds
``38,260`` 百万円, the article prints ``383億円``, the reply says ``1万4,008台``
for ``14,008``. Standard library only; no input raises.

* :func:`find_numbers` reads every number of a text: value (万, 億, 百万,
  million ... applied), unit, sign, place in the text, and whether it states a
  value or only names something (a date, a version, a page, a cell).
* :func:`same_value` compares two of them, also when one is the rounded form of
  the other.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

__all__ = ["Number", "find_numbers", "same_value"]


@dataclass(frozen=True)
class Number:
    """One number of a text.

    ``value`` has its scale applied and is negative behind △ ▲ − -; ``unit`` is
    as written (``""`` without one); ``step`` is one unit of the last place
    shown (383億 -> 100,000,000), which is how far the writer rounded.
    ``text[start:end]`` is the number with its sign, scale and unit.
    ``kind`` is ``"value"``, or ``"other"`` for dates, versions, ordinals,
    addresses, entries of a list and small counts (3件).
    """

    value: Decimal
    unit: str
    sign: str
    step: Decimal
    kind: str
    start: int
    end: int


# One character for one, so that places in the text stay right.
_HALF_WIDTH = str.maketrans("０１２３４５６７８９．，％＋－−▲", "0123456789.,%+---")
_SCALES = {
    "兆": 12, "億": 8, "万": 4, "十億": 9, "百万": 6, "十万": 5, "千": 3,
    "trillion": 12, "billion": 9, "million": 6, "thousand": 3,
}  # fmt: skip
_DIGITS = r"(?:[0-9]{1,3}(?:,[0-9]{3})+(?![0-9])|[0-9]+)(?:\.[0-9]+)?"
_JA_SCALE = r"十億|百万|十万|兆|億|万|千"
_EN_SCALE = r"trillion|billion|million|thousand"
#: Units whose number states a value; the longer one first where one begins with another.
_UNITS = (
    "ポイント|パーセント|percent|%|円|銭|ドル|ユーロ|元|倍|割|台|人泊|人日|人|名|世帯|戸|棟|室|社|店舗|店|事業所|"
    "トン|キロ|か月|カ月|ヶ月|ヵ月|ケ月|箇月|週間|時間|歳|位|本|頭|点|件|つ|回|個|枚|項目|カ所|か所|箇所"
)
_NUMBER = re.compile(
    rf"(?P<sign>[△+-][ 　]?)?(?P<body>{_DIGITS}(?:{_JA_SCALE})?(?:{_DIGITS}(?:{_JA_SCALE})?)*)"
    rf"(?:[ ]?(?P<en>{_EN_SCALE})(?![A-Za-z]))?"
    rf"(?:(?P<yen>円)(?P<sen>[0-9]{{1,2}})銭|[ ]?(?P<unit>{_UNITS})|(?P<latin>[A-Za-z]{{1,12}}))?",
    re.IGNORECASE,
)
_PART = re.compile(rf"({_DIGITS})({_JA_SCALE})?")
#: What only names something: dates and ranges of dates, clock times, versions.
_NAMED = re.compile(
    r"[0-9]{4}[-/][0-9]{1,2}(?:[-/][0-9]{1,2})?(?![0-9])"
    r"|[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?(?![0-9])"
    r"|[0-9]+(?:\.[0-9]+){2,}"
    r"|[0-9]{1,4}(?:[・~～〜、–-][0-9]{1,4}){1,3}(?=年|月|日)"
)
_NAMING_AFTER = re.compile(
    r"年|月|日|時(?!間)|分(?!の)|秒|号|版|番|章|節|行|列|頁|ページ|丁目|条|(?:人|つ|回|件|個|枚|本|点)目"
)
_NAMING_BEFORE = re.compile(
    # not 発表14,008台, 代表3人, 受注3億円
    r"(?:[A-Za-z_]|第|図表?|(?<![発代公])表|(?<![受発外])注|資料|[A-Za-z][.:-]|(?:page|p\.|no\.|table|figure|fig\.)[ ]?)$",
    re.IGNORECASE,
)
_QUOTED_ONE = re.compile(r"(?:ドル|ユーロ|元)(?=[ ]?[=＝]|につき|あたり|当たり)")
_LISTED = re.compile(r"[.)）](?:[ 　\n]|$)")
_COUNTS = {"件", "つ", "回", "個", "枚", "項目", "カ所", "か所", "箇所", "点", "本"}
_ORDINALS = {"st", "nd", "rd", "th"}
_ALIKE = {
    "パーセント": "%", "percent": "%", "名": "人", "店舗": "店",
    "か月": "カ月", "ヶ月": "カ月", "ヵ月": "カ月", "ケ月": "カ月", "箇月": "カ月",
    "か所": "カ所", "箇所": "カ所", "yen": "円", "jpy": "円", "usd": "ドル",
}  # fmt: skip
#: Longer than any number people write: an identifier.
_LONGEST = 40
_BARE_SCALES = tuple(Decimal(10) ** power for power in (3, 4, 6, 8))


def find_numbers(text: str) -> list[Number]:
    """Every number of ``text``, in its order."""
    text = text if isinstance(text, str) else str(text or "")
    plain = text.translate(_HALF_WIDTH)
    found: list[Number] = []
    at = 0
    while match := _NUMBER.search(plain, at):
        begins = match.start("body")
        if named := _NAMED.match(plain, begins):
            found.append(_named(named, begins))
            at = named.end()
            continue
        number = _read(plain, text, match)
        found.append(number)
        at = number.end
    return found


def _named(match: re.Match, start: int) -> Number:
    first = re.match(r"[0-9]{1,40}", match.group())
    return Number(Decimal(first.group()), "", "", Decimal(1), "other", start, match.end())


def _read(plain: str, text: str, match: re.Match) -> Number:
    begins, end = match.start("body"), match.end("body")
    if end - begins > _LONGEST:
        return Number(Decimal(0), "", "", Decimal(1), "other", begins, end)
    value, step, end = _amount(plain, begins, end)
    whole = end == match.end("body")  # else what follows belongs to the next number
    unit = ""
    if whole and match.group("en"):
        factor = Decimal(10) ** _SCALES[match.group("en").lower()]
        value, step, end = value * factor, step * factor, match.end("en")
    if whole and match.group("yen"):
        sen = match.group("sen")
        value, step = value + Decimal(sen) / 100, Decimal("0.01")
        unit, end = "円", match.end()
    elif whole and match.group("unit"):
        unit, end = text[match.start("unit"):match.end("unit")], match.end("unit")
    elif whole and match.group("latin"):
        unit, end = match.group("latin"), match.end("latin")
    start, sign = begins, ""
    if match.group("sign") and _is_sign(plain, match.start("sign")):
        start = match.start("sign")
        sign = "+" if match.group("sign")[0] == "+" else "-"
    kind = "other" if _names(plain, match, begins, end, value, unit) else "value"
    return Number(-value if sign == "-" else value, unit, sign, step, kind, start, end)


def _amount(plain: str, begins: int, end: int) -> tuple[Decimal, Decimal, int]:
    """``1億2,000万`` as one amount; a scale that does not fall ends it (``3万5万`` are two)."""
    value, step, before = Decimal(0), Decimal(1), 99
    at = begins
    while at < end and (part := _PART.match(plain, at, end)):
        power = _SCALES.get(part.group(2) or "", 0)
        if power >= before:
            break
        digits = part.group(1).replace(",", "")
        factor = Decimal(10) ** power
        value += Decimal(digits) * factor
        step = factor.scaleb(-len(digits.partition(".")[2]))
        before, at = power, part.end()
    return value, step, at


def _is_sign(plain: str, at: int) -> bool:
    """A minus between two numbers or words (``10-20``, ``2026-12``, ``A-3``) is none."""
    if plain[at] != "-" or at == 0:
        return True
    before = plain[at - 1]
    return not (before.isascii() and before.isalnum()) and before not in ")_"


def _names(plain, match, begins: int, end: int, value: Decimal, unit: str) -> bool:
    if _NAMING_BEFORE.search(plain[max(0, begins - 8) : begins]):
        return True
    if _NAMING_AFTER.match(plain, match.end("body")):
        return True
    if (begins == 0 or plain[begins - 1] in "\n(（") and _LISTED.match(plain, end):
        return True  # 1. or (1) before an entry of a list
    if value == 1 and _QUOTED_ONE.match(plain, match.end("body")):
        return True
    if match.group("latin") and unit == match.group("latin"):
        # 1st, 4f60bf4, 3a
        return unit.lower() in _ORDINALS or bool(re.match(r"[0-9_]", plain[end : end + 1]))
    return unit in _COUNTS and value < 10


def _unit(number: Number) -> str:
    unit = number.unit.translate(_HALF_WIDTH).lower()
    return _ALIKE.get(unit, unit)


def same_value(a: Number, b: Number) -> bool:
    """Whether ``a`` and ``b`` can be the same value, one perhaps rounded.

    38,260百万円 is 383億円, and 14,008 is 1万4,008台. The coarser of the two
    decides how far they may differ: half a unit of its last place. A number
    without a unit fits any unit; as a table's cell it may also be in thousands
    or millions, when it has three digits or more. Different units never fit.

    A direction is often said in words (「6.8%下回った」 for △6.8%), so signs
    are held against each other only when both are written.
    """
    left, right = _unit(a), _unit(b)
    if left and right and left != right:
        return False
    if a.sign and b.sign and a.sign != b.sign and a.value:
        return False
    try:
        if _near(a, b, Decimal(1)):
            return True
        for bare, scaled in ((a, b), (b, a)):
            if not _unit(bare) and bare.step <= 1 and scaled.step >= 1000 and abs(bare.value) >= 100:
                if any(_near(scaled, bare, factor) for factor in _BARE_SCALES):
                    return True
    except InvalidOperation:  # amounts beyond what Decimal compares
        return False
    return False


def _near(a: Number, b: Number, factor: Decimal) -> bool:
    apart = abs(abs(a.value) - abs(b.value) * factor)
    return apart * 2 <= max(a.step, b.step * factor) if a.step != b.step * factor else apart == 0
