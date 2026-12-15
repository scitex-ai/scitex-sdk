#!/usr/bin/env python3
"""The host's per-operation opt-in: which declared leaf operations it serves.

A leaf declares its operations (:mod:`.api_ops`); declaring one is not the
host choosing to expose it. The host names the operations it serves in
``SCITEX_API_ENABLED_OPERATIONS``:

* operation ids (``scholar.papers.list``) or fnmatch patterns over them
  (``stats.*``), matched case-sensitively; a comma-separated string is
  accepted too (an environment variable passed through);
* DEFAULT DENY: absent or empty, a plugin from a trusted distribution
  exposes nothing;
* ``"*"`` opts in every declared operation — the deliberate way back to the
  behaviour before this setting existed.

:func:`.api_serve.admitted_plugins` applies it to every DISCOVERED plugin and
returns each restricted to its enabled routes, so every surface built from
that list — URL mounting, hosted MCP ``tools/list`` and ``tools/call``, the
catalogue, OpenAPI — sees one set. An operation left out answers exactly what
a host without it answers: a 404 problem (a 405 when an enabled operation
shares its path), no MCP tool, no catalogue entry. Plugins the HOST lists by
ref (its own native dock) are its code and already its decision; the setting
does not apply to them.
"""

from __future__ import annotations

import dataclasses
import fnmatch

from .api_ops import operation_of

SETTING = "SCITEX_API_ENABLED_OPERATIONS"

#: Plugin name -> declared operation ids the host has not enabled (diagnostics).
NOT_ENABLED: dict = {}


def enabled_operation_patterns() -> tuple:
    """The host's ``SCITEX_API_ENABLED_OPERATIONS`` patterns (default: none)."""
    from django.conf import settings

    value = getattr(settings, SETTING, ()) or ()
    if isinstance(value, str):
        value = value.split(",")
    return tuple(p.strip() for p in value if p and p.strip())


def is_enabled(operation_id: str, patterns) -> bool:
    """Whether ``operation_id`` matches one of ``patterns`` (case-sensitive)."""
    return any(fnmatch.fnmatchcase(operation_id, p) for p in patterns)


def restrict(name: str, plugin, patterns):
    """``plugin`` with only its enabled routes, or ``None`` when none is.

    Records the operations left out under ``NOT_ENABLED[name]``.
    """
    kept, left_out = [], []
    for route in plugin.routes:
        operation_id = operation_of(plugin, route).operation_id
        if is_enabled(operation_id, patterns):
            kept.append(route)
        else:
            left_out.append(operation_id)
    if left_out:
        NOT_ENABLED[name] = tuple(left_out)
    else:
        NOT_ENABLED.pop(name, None)
    if not kept:
        return None
    if len(kept) == len(plugin.routes):
        return plugin
    return dataclasses.replace(plugin, routes=tuple(kept))


__all__ = [
    "NOT_ENABLED",
    "SETTING",
    "enabled_operation_patterns",
    "is_enabled",
    "restrict",
]
