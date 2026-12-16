"""Standalone transport for explicitly configured chat-completions servers."""

from __future__ import annotations

import json
import os
from typing import Any, Iterator
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from ._destination import ChatDestination


#: Sent instead of urllib's default ``Python-urllib/x.y``, which some
#: provider edges refuse (Groq behind Cloudflare answers error 1010).
USER_AGENT = "scitex-sdk-assistant"


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _ConfiguredChatBackend:
    def __init__(self, destination: ChatDestination):
        self._destination = destination
        self._api_key = os.getenv("SCITEX_APP_LLM_API_KEY")

    def stream(
        self, messages, *, model=None, max_tokens=2048, temperature=0.7, system=None
    ) -> Iterator[dict[str, Any]]:
        destination = self._destination
        if model is not None and model != destination.model:
            raise ValueError("Model differs from the configured AI destination.")
        outgoing = [{"role": "system", "content": system}] if system else []
        outgoing.extend(messages)
        payload = {
            "model": destination.model,
            "messages": outgoing,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "User-Agent": USER_AGENT,
        }
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        request = Request(
            f"{destination.api_base}/chat/completions",
            data=json.dumps(payload).encode(),
            headers=headers,
        )
        # A provider redirect or process-wide proxy must never reroute this request.
        opener = build_opener(ProxyHandler({}), _NoRedirect())
        try:
            with opener.open(request, timeout=60) as response:
                for line in response:
                    if not line.startswith(b"data:"):
                        continue
                    data = line[5:].strip()
                    if data == b"[DONE]":
                        yield {"type": "done"}
                        return
                    choices = json.loads(data).get("choices") or []
                    if choices and (text := choices[0]["delta"].get("content")):
                        yield {"type": "chunk", "text": text}
        except (URLError, OSError, ValueError, KeyError, TypeError):
            yield {"type": "error", "error": "The configured AI endpoint failed."}
            return
        yield {"type": "error", "error": "The configured AI endpoint ended the stream early."}
