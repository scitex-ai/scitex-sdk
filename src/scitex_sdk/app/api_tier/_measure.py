#!/usr/bin/env python3
"""Per-call measurement and the ``cost_class_exceeded`` flags (API-K002/K003).

``execute`` is wrapped in :func:`measured`: wall time (``perf_counter``) and
thread CPU time (``thread_time``) on every call, peak memory with
:mod:`tracemalloc` on a sample of calls (``SCITEX_API_MEMORY_SAMPLE_RATE``,
default 1 %). The storage-write and external-call flags are exact: a handler
can do either only through a ``scitex_sdk.host`` capability, and the
capability calls :func:`flag_call`.

What only the operation knows, it says itself: :func:`note_use` names the
language model it called and the tokens. Like the call's project this is
information for the meter event; no price or limit follows from it here.
"""

from __future__ import annotations

import contextvars
import random
import time
import tracemalloc
from contextlib import contextmanager
from dataclasses import dataclass, field

from ._profiles import EXCEEDED_FLAGS, LimitsProfile, setting

DEFAULT_MEMORY_SAMPLE_RATE = 0.01
_EXACT_FLAGS = ("storage_write", "external")
_FLAGS: contextvars.ContextVar = contextvars.ContextVar("scitex_api_call_flags")
_CURRENT: contextvars.ContextVar = contextvars.ContextVar("scitex_api_measurement")


def flag_call(name: str) -> None:
    """Mark the running call (``storage_write`` or ``external``).

    A no-op outside a measured call, so a capability can call it unconditionally.
    """
    if name not in _EXACT_FLAGS:
        raise ValueError(f"unknown call flag {name!r}; one of {_EXACT_FLAGS}")
    flags = _FLAGS.get(None)
    if flags is not None:
        flags.add(name)


def note_use(*, model: str, input_tokens: int = 0, output_tokens: int = 0) -> None:
    """Say that the running call used ``model``; several uses of one add up.

    A no-op outside a measured call. A thread the operation starts itself does
    not see the call: note the use where its result comes back.
    """
    if not isinstance(model, str) or not model.strip():
        raise ValueError("name the model that was used")
    counts = (input_tokens, output_tokens)
    if any(type(count) is not int or count < 0 for count in counts):
        raise ValueError("token counts are whole numbers from 0")
    current = _CURRENT.get(None)
    if current is not None:
        used = current.model_use.setdefault(model, [0, 0])
        used[0] += input_tokens
        used[1] += output_tokens


def note_project(project_id: str) -> None:
    """Name the project of the running call (``execute`` does this once it is authorized)."""
    current = _CURRENT.get(None)
    if current is not None:
        current.project = str(project_id)


@dataclass
class Measurement:
    """What one call used."""

    wall_seconds: float = 0.0
    cpu_seconds: float = 0.0
    peak_memory_bytes: int | None = None
    flags: set = field(default_factory=set)
    project: str | None = None
    #: model -> [input tokens, output tokens]
    model_use: dict = field(default_factory=dict)

    def exceeded(self, limits: LimitsProfile | None, response_bytes: int) -> list:
        """API-K003: the flags of this call against ``limits``, in report order."""
        out = {f for f in self.flags if f in _EXACT_FLAGS}
        if limits is not None:
            checks = (
                ("cpu", limits.cpu_seconds, self.cpu_seconds),
                ("wall", limits.wall_seconds, self.wall_seconds),
                ("memory", limits.memory_bytes, self.peak_memory_bytes),
                ("bytes", limits.max_response_bytes, response_bytes),
            )
            for flag, bound, used in checks:
                if bound is not None and used is not None and used > bound:
                    out.add(flag)
        return [f for f in EXCEEDED_FLAGS if f in out]

    def as_meter_fields(self) -> dict:
        return {
            "wall_seconds": round(self.wall_seconds, 6),
            "cpu_seconds": round(self.cpu_seconds, 6),
            "peak_memory_bytes": self.peak_memory_bytes,
            "project": self.project,
            "model_use": [
                {"model": model, "input_tokens": used[0], "output_tokens": used[1]}
                for model, used in self.model_use.items()
            ],
        }


def _sample_rate(explicit: float | None) -> float:
    if explicit is not None:
        return float(explicit)
    return float(setting("SCITEX_API_MEMORY_SAMPLE_RATE", DEFAULT_MEMORY_SAMPLE_RATE))


@contextmanager
def measured(sample_rate: float | None = None):
    """Measure the enclosed call; yields the :class:`Measurement` it fills."""
    rate = _sample_rate(sample_rate)
    sample = rate > 0 and random.random() < rate and not tracemalloc.is_tracing()
    result = Measurement()
    token = _FLAGS.set(result.flags)
    current = _CURRENT.set(result)
    if sample:
        tracemalloc.start()
    started_wall = time.perf_counter()
    started_cpu = time.thread_time()
    try:
        yield result
    finally:
        result.cpu_seconds = time.thread_time() - started_cpu
        result.wall_seconds = time.perf_counter() - started_wall
        if sample:
            result.peak_memory_bytes = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
        _CURRENT.reset(current)
        _FLAGS.reset(token)


__all__ = [
    "DEFAULT_MEMORY_SAMPLE_RATE",
    "Measurement",
    "flag_call",
    "measured",
    "note_project",
    "note_use",
]
