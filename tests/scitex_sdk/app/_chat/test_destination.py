"""Verify that SDK assistant requests stay on the displayed destination."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from scitex_sdk.app import chat


@pytest.fixture
def inference_server():
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, body["model"], self.headers.get("Authorization")))
            if self.path.startswith("/redirect/"):
                self.send_response(307)
                self.send_header("Location", "/unapproved")
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\n')
            self.wfile.write(b"data: [DONE]\n\n")

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", requests
        finally:
            server.shutdown()
            thread.join()


def test_configured_chat_uses_disclosed_model_without_inheriting_keys(
    inference_server, monkeypatch
):
    # Arrange
    base, requests = inference_server
    destination = chat.ChatDestination("TSUBAME", "qwen-test", f"{base}/v1")
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-test-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "unrelated-test-key")
    monkeypatch.delenv("SCITEX_APP_LLM_API_KEY", raising=False)
    # Act
    list(chat.stream_chat("test", destination=destination))
    # Assert
    assert requests == [("/v1/chat/completions", "qwen-test", None)]


def test_assistant_does_not_follow_redirects(inference_server, monkeypatch):
    # Arrange
    base, requests = inference_server
    destination = chat.ChatDestination("TSUBAME", "qwen-test", f"{base}/redirect")
    monkeypatch.delenv("SCITEX_APP_LLM_API_KEY", raising=False)
    # Act
    list(chat.stream_chat("test", destination=destination))
    # Assert
    assert requests == [("/redirect/chat/completions", "qwen-test", None)]
