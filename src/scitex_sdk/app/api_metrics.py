#!/usr/bin/env python3
"""A month of an app's calls: a meter that writes files, and their summary.

A host that books calls itself (SciTeX Hub) sets its own ``SCITEX_API_METER``.
An app that runs alone can use :class:`FileMeter`: one JSON line per call in
``<folder>/<YYYY-MM>.jsonl``. :func:`month_summary` adds up such lines, or the
same events from anywhere else.

Prices are USD per million tokens by model, and always the caller's::

    {"some-model": {"input_per_mtok": 2.0, "output_per_mtok": 8.0}}

A model without a price has no cost (``None``), never a guessed one.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta, timezone
from pathlib import Path

import scitex_logging as slogging

_LOG = slogging.getLogger(__name__)
_MONTH = re.compile(r"[0-9]{4}-(0[1-9]|1[0-2])")
_DATED = re.compile(r"-[0-9]{4}-[0-9]{2}-[0-9]{2}$")
#: Of the event; who called and with which credential stays out of the file.
_KEPT = (
    "request_id",
    "operation_id",
    "package",
    "project",
    "status",
    "wall_seconds",
    "cpu_seconds",
    "egress_bytes",
    "model_use",
)
_ADDED_UP = ("wall_seconds", "cpu_seconds", "egress_bytes")


class FileMeter:
    """``SCITEX_API_METER`` for a host of its own: ``FileMeter("~/.scitex/<app>/metrics")``."""

    def __init__(self, folder: str | Path):
        self.folder = Path(folder).expanduser()

    def record(self, event: Mapping) -> None:
        """Append the call; measuring never breaks the call it measures."""
        started = datetime.now(timezone.utc) - timedelta(
            seconds=event.get("duration_seconds") or 0
        )
        line = {"started_at": started.isoformat(timespec="milliseconds")}
        line.update({key: event.get(key) for key in _KEPT})
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            with (self.folder / f"{started:%Y-%m}.jsonl").open(
                "a", encoding="utf-8"
            ) as stream:
                stream.write(json.dumps(line, ensure_ascii=False) + "\n")
        except (OSError, TypeError, ValueError) as error:
            _LOG.warning("Could not record the call: %s", error)

    def month(self, month: str) -> list[dict]:
        """The lines of ``month`` (``YYYY-MM``); a line that was cut off is left out."""
        if not _MONTH.fullmatch(month):
            raise ValueError("month must be YYYY-MM")
        path = self.folder / f"{month}.jsonl"
        lines = []
        for text in (
            path.read_text(encoding="utf-8").splitlines() if path.is_file() else ()
        ):
            try:
                lines.append(json.loads(text))
            except ValueError:
                _LOG.warning("A line of %s cannot be read", path)
        return lines


def cost_usd(use: Mapping, prices: Mapping) -> float | None:
    """The cost of one model's tokens, or ``None`` when the model has no price.

    APIs report a dated snapshot (``name-2025-04-14``); its price may be listed
    under the plain name.
    """
    model = use.get("model") or ""
    price = prices.get(model) or prices.get(_DATED.sub("", model))
    if price is None:
        return None
    return (
        (use.get("input_tokens") or 0) * price["input_per_mtok"]
        + (use.get("output_tokens") or 0) * price["output_per_mtok"]
    ) / 1e6


def month_summary(events: Iterable[Mapping], prices: Mapping | None = None) -> dict:
    """``{"operations": {id: totals}, "total": totals}`` of ``events``.

    Totals: calls, errors (status 400 and above), seconds, bytes, tokens,
    ``cost_usd`` and ``unpriced_models``. With a model in that list the cost is
    ``None``: a partial sum would read like the whole.
    """
    prices = prices or {}
    by_operation: dict[str, dict] = {}
    total = _empty()
    for event in events:
        row = by_operation.setdefault(event["operation_id"], _empty())
        for target in (row, total):
            _add(target, event, prices)
    return {
        "operations": {key: _closed(by_operation[key]) for key in sorted(by_operation)},
        "total": _closed(total),
    }


def _empty() -> dict:
    return {
        "calls": 0,
        "errors": 0,
        **{key: 0 for key in _ADDED_UP},
        "input_tokens": 0,
        "output_tokens": 0,
        "cost_usd": 0.0,
        "unpriced_models": set(),
    }


def _add(row: dict, event: Mapping, prices: Mapping) -> None:
    row["calls"] += 1
    row["errors"] += (event.get("status") or 0) >= 400
    for key in _ADDED_UP:
        row[key] += event.get(key) or 0
    for use in event.get("model_use") or ():
        row["input_tokens"] += use.get("input_tokens") or 0
        row["output_tokens"] += use.get("output_tokens") or 0
        cost = cost_usd(use, prices)
        if cost is None:
            row["unpriced_models"].add(use.get("model") or "(not named)")
        else:
            row["cost_usd"] += cost


def _closed(row: dict) -> dict:
    unpriced = sorted(row["unpriced_models"])
    return {
        **row,
        "wall_seconds": round(row["wall_seconds"], 6),
        "cpu_seconds": round(row["cpu_seconds"], 6),
        "cost_usd": None if unpriced else round(row["cost_usd"], 6),
        "unpriced_models": unpriced,
    }


__all__ = ["FileMeter", "cost_usd", "month_summary"]
