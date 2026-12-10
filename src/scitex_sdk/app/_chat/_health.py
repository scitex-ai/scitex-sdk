"""Probe the configured vLLM server without sending conversation data."""

from __future__ import annotations

import json
import os
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from ._compatible import _NoRedirect
from ._destination import ChatDestination

_MODEL_LIST_LIMIT = 64 * 1024
_REQUEST_TIMEOUT = 2


def configured_health_status(destination: ChatDestination) -> str | None:
    """Return health metadata for the explicitly enabled vLLM probe."""
    if os.getenv("SCITEX_APP_LLM_HEALTH_CHECK") != "vllm":
        return None
    if not destination.api_base.endswith("/v1"):
        return "invalid-configuration"

    opener = build_opener(ProxyHandler({}), _NoRedirect())
    api_root = destination.api_base.removesuffix("/v1")
    headers = {"Accept": "application/json"}
    if api_key := os.getenv("SCITEX_APP_LLM_API_KEY"):
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        with opener.open(
            Request(f"{api_root}/health", headers=headers), timeout=_REQUEST_TIMEOUT
        ) as response:
            if response.status != 200:
                return "unavailable"
        with opener.open(
            Request(f"{destination.api_base}/models", headers=headers),
            timeout=_REQUEST_TIMEOUT,
        ) as response:
            content = response.read(_MODEL_LIST_LIMIT + 1)
    except HTTPError as error:
        with error:
            return "access-denied" if error.code in {401, 403} else "unavailable"
    except (URLError, OSError, HTTPException):
        return "unavailable"

    if len(content) > _MODEL_LIST_LIMIT:
        return "invalid-response"
    try:
        models = json.loads(content)["data"]
    except (KeyError, TypeError, ValueError):
        return "invalid-response"
    if not isinstance(models, list) or not all(
        isinstance(model, dict) and isinstance(model.get("id"), str) for model in models
    ):
        return "invalid-response"
    return (
        "healthy"
        if any(model["id"] == destination.model for model in models)
        else "model-mismatch"
    )
