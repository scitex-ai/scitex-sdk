"""What a call used, written to a file and added up by month."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from scitex_sdk.app.api_metrics import FileMeter, cost_usd, month_summary
from scitex_sdk.app.api_tier import measured, note_project, note_use

PRICES = {"small": {"input_per_mtok": 2.0, "output_per_mtok": 8.0}}


def _event(operation="app.items.run", status=200, use=(), **more):
    return {
        "request_id": "r1",
        "operation_id": operation,
        "package": "app",
        "project": "lab/one",
        "status": status,
        "duration_seconds": 0.5,
        "wall_seconds": 0.4,
        "cpu_seconds": 0.1,
        "egress_bytes": 10,
        "caller": "someone@example.org",
        "token_id": "t1",
        "user_id": 7,
        "model_use": list(use),
        **more,
    }


def _use(model="small", given=1_000_000, taken=500_000):
    return {"model": model, "input_tokens": given, "output_tokens": taken}


def _this_month():
    return f"{datetime.now(timezone.utc):%Y-%m}"


def test_two_uses_of_one_model_add_up():
    # Arrange
    # Act
    with measured(0) as call:
        note_use(model="small", input_tokens=10, output_tokens=2)
        note_use(model="small", input_tokens=5)
    # Assert
    assert call.as_meter_fields()["model_use"] == [_use(given=15, taken=2)]


def test_a_call_names_its_project():
    # Arrange
    # Act
    with measured(0) as call:
        note_project("lab/one")
    # Assert
    assert call.as_meter_fields()["project"] == "lab/one"


def test_a_use_outside_a_call_is_not_kept_for_the_next():
    # Arrange
    note_use(model="small", input_tokens=10)
    # Act
    with measured(0) as call:
        pass
    # Assert
    assert call.as_meter_fields()["model_use"] == []


@pytest.mark.parametrize(
    "use",
    [
        {"model": ""},
        {"model": "small", "input_tokens": -1},
        {"model": "small", "output_tokens": 1.5},
    ],
)
def test_a_use_that_makes_no_sense_is_refused(use):
    # Arrange
    # Act
    # Assert
    with pytest.raises(ValueError):
        note_use(**use)


def test_a_use_changes_no_limit():
    # Arrange
    # Act
    with measured(0) as call:
        note_use(model="small", input_tokens=10**9)
    # Assert
    assert call.exceeded(None, 0) == []


def test_the_file_holds_one_line_per_call(tmp_path):
    # Arrange
    meter = FileMeter(tmp_path / "metrics")
    # Act
    meter.record(_event())
    meter.record(_event(status=404))
    # Assert
    assert [line["status"] for line in meter.month(_this_month())] == [200, 404]


def test_the_file_does_not_say_who_called(tmp_path):
    # Arrange
    meter = FileMeter(tmp_path)
    # Act
    meter.record(_event())
    # Assert
    (line,) = meter.month(_this_month())
    assert not {"caller", "token_id", "user_id"} & line.keys()


def test_a_folder_that_cannot_be_written_does_not_break_the_call(tmp_path):
    # Arrange
    blocked = tmp_path / "file"
    blocked.write_text("not a folder")
    # Act
    FileMeter(blocked).record(_event())
    # Assert
    assert blocked.read_text() == "not a folder"


def test_a_line_that_was_cut_off_does_not_cost_the_month(tmp_path):
    # Arrange
    meter = FileMeter(tmp_path)
    meter.record(_event())
    with (tmp_path / f"{_this_month()}.jsonl").open("a") as stream:
        stream.write(json.dumps(_event())[:40])
    # Act
    lines = meter.month(_this_month())
    # Assert
    assert len(lines) == 1


@pytest.mark.parametrize("month", ["2026-13", "../2026-12", "2026"])
def test_a_month_is_a_month(tmp_path, month):
    # Arrange
    meter = FileMeter(tmp_path)
    # Act
    # Assert
    with pytest.raises(ValueError, match="YYYY-MM"):
        meter.month(month)


def test_a_dated_model_has_the_price_of_its_name():
    # Arrange
    use = _use("small-2026-04-14")
    # Act
    cost = cost_usd(use, PRICES)
    # Assert
    assert cost == pytest.approx(6.0)


def test_calls_errors_and_cost_are_added_up_per_operation():
    # Arrange
    events = [_event(use=[_use()]), _event(status=500), _event("app.items.list")]
    # Act
    row = month_summary(events, PRICES)["operations"]["app.items.run"]
    # Assert
    assert (row["calls"], row["errors"], row["cost_usd"]) == (2, 1, 6.0)


def test_the_total_covers_every_operation():
    # Arrange
    events = [_event(), _event("app.items.list")]
    # Act
    total = month_summary(events)["total"]
    # Assert
    assert (total["calls"], total["wall_seconds"], total["egress_bytes"]) == (
        2,
        0.8,
        20,
    )


def test_a_model_without_a_price_makes_the_cost_unknown():
    # Arrange
    events = [_event(use=[_use(), _use("other")])]
    # Act
    total = month_summary(events, PRICES)["total"]
    # Assert
    assert (total["cost_usd"], total["unpriced_models"]) == (None, ["other"])


def test_an_empty_month_costs_nothing():
    # Arrange
    # Act
    total = month_summary([])["total"]
    # Assert
    assert (total["calls"], total["cost_usd"]) == (0, 0.0)
