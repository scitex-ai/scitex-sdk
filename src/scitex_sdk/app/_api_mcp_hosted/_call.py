#!/usr/bin/env python3
"""One hosted ``tools/call``: the REST execution core, an MCP result shape.

Success (API-M004): ``structuredContent`` is the REST body (``{data}`` /
``{data, has_more, next_cursor}`` / ``{job}``), the same JSON is the text
content, ``_meta`` carries ``request_id`` and ``operation_id``.

Failure (API-M003): ``isError: true`` and ``structuredContent`` is the full
RFC 9457 problem (``type, title, status, detail, code, request_id,
retryable, errors``), the same body REST answers with problem+json.

Rate limits: the host limiter runs per call, as for REST. Its state is
``_meta.rate_limit`` and, through ``headers``, the HTTP ``RateLimit-Policy``
/ ``RateLimit`` headers of the answer; a refusal is an ``isError`` result
with the ``api.rate_limited`` problem and ``_meta.retry_after`` (seconds).

Idempotency: a write may carry a client key as ``_meta.idempotency_key`` or,
for clients that cannot set ``_meta``, as the optional ``idempotency_key``
argument (:data:`IDEMPOTENCY_ARGUMENT`). Without one a write still runs, so
existing clients keep working; with one, a retry replays the first answer.
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Mapping
from typing import Any

from ..api_exec import ApiCaller, ApiProblem, execute, params_digest, problem_from
from ..api_ops import redact_secrets
from ..api_tier import (
    rate_limit_headers,
    TieredCall,
    anonymous_allowed,
    anonymous_caller,
    decide,
    run_tiered,
)
from ._policy import denial
from ._wire import McpHooks

#: The optional tool argument naming a write's client idempotency key.
IDEMPOTENCY_ARGUMENT = "idempotency_key"


def takes_idempotency_argument(op) -> bool:
    """Whether ``op``'s tool accepts :data:`IDEMPOTENCY_ARGUMENT`.

    Writes only, and never when the operation declares a field of that name.
    """
    return op.access == "write" and IDEMPOTENCY_ARGUMENT not in {
        f.name for f in op.request_fields()
    }


def call_hosted_tool(
    spec,
    tier: str,
    arguments: Mapping[str, Any],
    caller: ApiCaller,
    *,
    hooks: McpHooks,
    native: Any = None,
    rpc_id: Any = None,
    idempotency_key: str | None = None,
    headers: dict | None = None,
) -> tuple[dict, str]:
    """``(CallToolResult, request_id)`` of one tool call for ``caller``.

    ``headers``, when given, receives the HTTP headers this call adds to the
    transport's answer (the REST rate-limit headers).
    """
    op = spec.operation
    arguments = dict(arguments)
    if takes_idempotency_argument(op):
        argument = arguments.pop(IDEMPOTENCY_ARGUMENT, None)
        idempotency_key = idempotency_key or (str(argument) if argument else None)
    rate: dict = {}
    request_id = uuid.uuid4().hex
    started = time.monotonic()
    replayed = False
    if caller.via == "anonymous" and not op.public and anonymous_allowed(op)[0]:
        # The per-operation anonymous caller of the public tier: this
        # operation's scope only, keyed by client IP (contract §12.3).
        caller = anonymous_caller(op, native)
    tiered = TieredCall(decide(op, caller, native))
    try:
        status, body, replayed = _run(
            spec,
            tier,
            dict(arguments),
            caller,
            hooks,
            native,
            request_id,
            idempotency_key,
            tiered,
            rate,
        )
    except Exception as exc:  # noqa: BLE001 - the one problem boundary
        problem = problem_from(exc)
        status, body = problem.status, problem.body(request_id)
        if problem.code == "api.rate_limited":
            rate["headers"] = dict(problem.headers)
    if body is None:  # 204: nothing to say beyond success
        body = {"data": None}
    meta = {
        "request_id": request_id,
        "operation_id": op.operation_id,
        "status": status,
        "priority_class": tiered.decision.priority_class,
    }
    if replayed:
        meta["idempotent_replayed"] = True
    if rate.get("state") is not None and hasattr(rate["state"], "as_meta"):
        meta["rate_limit"] = rate["state"].as_meta()
    retry_after = rate.get("headers", {}).get("Retry-After")
    if retry_after and str(retry_after).isdigit():
        meta["retry_after"] = int(retry_after)
    if headers is not None:
        headers.update(rate.get("headers", {}))
    text = json.dumps(body, default=str)
    if hooks.meter is not None:
        egress = len(text.encode())
        hooks.meter.record(
            {
                "request_id": request_id,
                "operation_id": op.operation_id,
                "package": op.package,
                "status": status,
                "duration_seconds": round(time.monotonic() - started, 6),
                "egress_bytes": egress,
                "caller": caller.identity,
                "token_id": caller.token_id,
                "user_id": getattr(caller.user, "pk", None),
                "transport": "mcp",
                "jsonrpc_id": rpc_id,
                **tiered.meter_fields(egress),
            }
        )
    result = {
        "content": [{"type": "text", "text": text}],
        "structuredContent": body,
        "isError": status >= 400,
        "_meta": meta,
    }
    return result, request_id


def _run(
    spec, tier, args, caller, hooks, native, request_id, idempotency_key, tiered, rate
):
    """``(status, body, replayed)``; raises for a refusal before execution."""
    op = spec.operation
    refused = denial(caller, spec, tier)
    if refused is not None:
        raise refused
    if op.project_scoped and caller.project and not args.get("project"):
        # A project token's calls default to its own project.
        args["project"] = caller.project
    if hooks.rate_limiter is not None:
        rate["state"] = hooks.rate_limiter.check(caller, op, native)
        rate["headers"] = rate_limit_headers(rate["state"])
    item_id = args.pop(op.id_param, None) if op.id_param else None
    store = hooks.idempotency_store if op.access == "write" else None
    idem = digest = None
    if store is not None and idempotency_key:
        # Only a key the client chose (`_meta.idempotency_key`): JSON-RPC ids
        # restart at 0 in every client session, so an id cannot tell a retry
        # from a new call.
        idem = (caller.identity, op.operation_id, f"mcp:{idempotency_key}")
        digest = params_digest({"params": args, "id": item_id})
        previous = store.get(idem)
        if previous is not None:
            if previous[0] != digest:
                raise ApiProblem(
                    409,
                    "api.idempotency_mismatch",
                    "this idempotency_key was used with other arguments",
                )
            return previous[1], previous[2], True
    resolver = (
        hooks.project_resolver(native) if hooks.project_resolver is not None else None
    )
    body_bytes = len(json.dumps(args, default=str).encode())
    result, _ = run_tiered(
        op,
        caller,
        native,
        lambda decision: execute(
            op,
            caller,
            args,
            item_id=item_id,
            resolve_project=resolver,
            request=native,
            request_id=request_id,
            tier=decision,
        ),
        request_bytes=body_bytes,
        tiered=tiered,
    )
    if idem is not None and result.status < 500:
        # The replay copy never keeps a one-time secret (API-I001).
        store.put(idem, digest, result.status, redact_secrets(op, result.body))
    return result.status, result.body, False


__all__ = ["IDEMPOTENCY_ARGUMENT", "call_hosted_tool", "takes_idempotency_argument"]
