#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Django views for chat streaming — mountable by any SciTeX app.

Usage::

    # In your Django app's urls.py:
    from scitex_sdk.app import chat
    urlpatterns += chat.chat_urlpatterns

    # Or mount directly:
    from scitex_sdk.app import chat
    path("api/chat/stream", chat.chat_stream_view, name="chat-stream"),
"""

from __future__ import annotations

import json
from django.middleware.csrf import get_token

try:
    from django.http import JsonResponse, StreamingHttpResponse
    from django.urls import path
    from django.views.decorators.csrf import csrf_protect
    from django.views.decorators.http import require_http_methods
except ImportError as exc:
    raise ImportError(
        "scitex_sdk.app._chat._django needs django: pip install scitex-sdk[all]"
    ) from exc

from ._destination import configured_destination, planned_destination
from ._health import configured_health_status
from ._sse import sse_keepalive_wrap
from ._stream import stream_chat

# Default system prompt — apps can override via request body
_DEFAULT_SYSTEM = (
    "You are a helpful AI assistant in a SciTeX application. "
    "Help users with their scientific work."
)


@csrf_protect
@require_http_methods(["GET"])
def chat_destination_view(request):
    """Disclose the exact configured destination before a prompt is sent."""
    try:
        destination = configured_destination()
    except ValueError:
        detail = {"error": "AI destination is not configured."}
        if planned := planned_destination():
            detail["planned_destination"] = planned
        response = JsonResponse(detail, status=503)
    else:
        detail = {"destination": destination.as_dict(), "csrf_token": get_token(request)}
        if health := configured_health_status(destination):
            detail["health"] = health
        response = JsonResponse(detail)
    response["Cache-Control"] = "no-store"
    return response


@csrf_protect
@require_http_methods(["POST"])
def chat_stream_view(request):
    """SSE streaming chat endpoint.

    Request body (JSON)::

        {
            "prompt": "user message",
            "history": [{"role": "user", "content": "..."}, ...],
            "system_prompt": "optional override",
            "destination_id": "id from the destination endpoint",
            "context": {}
        }

    Response: text/event-stream with SSE events.
    """
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    if not isinstance(data, dict):
        return JsonResponse({"error": "Invalid JSON payload"}, status=400)
    prompt = data.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return JsonResponse({"error": "prompt required"}, status=400)

    try:
        destination = configured_destination()
    except ValueError:
        return JsonResponse({"error": "AI destination is not configured."}, status=503)
    if not destination.matches(data.get("destination_id")):
        return JsonResponse(
            {"error": "AI destination changed. Review it before sending again."},
            status=409,
        )

    events = stream_chat(
        prompt.strip(),
        history=data.get("history"),
        system_prompt=data.get("system_prompt", _DEFAULT_SYSTEM),
        destination=destination,
    )
    generator = sse_keepalive_wrap(events)

    response = StreamingHttpResponse(generator, content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response


# Session views
from ._session_views import (
    session_detail_view,
    session_list_view,
    session_messages_view,
)

# TWO MOUNT POINTS, BECAUSE THERE ARE TWO DEPLOYMENTS.
#
# `chat_stream_urlpatterns` needs NO database. `chat_urlpatterns` does, because
# it adds the session CRUD routes and every one of those queries the ORM.
#
# Until 0.21.0 only the second existed, so a host that configures no database —
# `scitex_sdk.app.run_standalone` is one — had no correct thing to mount. Mounting
# the only list on offer wired in three routes that answer 500 per request. The
# fix is a NAME for the subset that was always safe, not a list that silently
# changes shape depending on settings: a host that adds a database later should
# get different routes because it changed the mount, not because the SDK
# guessed.

chat_stream_urlpatterns = [
    path("api/chat/destination", chat_destination_view, name="scitex-chat-destination"),
    path("api/chat/stream", chat_stream_view, name="scitex-chat-stream"),
]

# Everything. REQUIRES a configured database. Built from the DB-free subset
# rather than repeating it, so the two lists cannot drift apart.
chat_urlpatterns = chat_stream_urlpatterns + [
    # Session CRUD
    path(
        "api/chat/sessions/",
        session_list_view,
        name="scitex-chat-sessions",
    ),
    path(
        "api/chat/sessions/<int:session_id>/",
        session_detail_view,
        name="scitex-chat-session-detail",
    ),
    path(
        "api/chat/sessions/<int:session_id>/messages/",
        session_messages_view,
        name="scitex-chat-session-messages",
    ),
]
