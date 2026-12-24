"""Verify that SDK assistant requests stay on the displayed destination."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from scitex_sdk.app import chat


@pytest.fixture
def agents():
    """The User-Agent of each request the inference server got."""
    return []


@pytest.fixture
def inference_server(agents):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, body["model"], self.headers.get("Authorization")))
            agents.append(self.headers["User-Agent"])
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


def test_assistant_says_who_it_is(inference_server, agents):
    # Arrange
    base, _ = inference_server
    destination = chat.ChatDestination("Groq", "qwen-test", f"{base}/v1")
    # Act
    list(chat.stream_chat("test", destination=destination))
    # Assert
    assert agents == ["scitex-sdk-assistant"]


def test_assistant_does_not_follow_redirects(inference_server, monkeypatch):
    # Arrange
    base, requests = inference_server
    destination = chat.ChatDestination("TSUBAME", "qwen-test", f"{base}/redirect")
    monkeypatch.delenv("SCITEX_APP_LLM_API_KEY", raising=False)
    # Act
    list(chat.stream_chat("test", destination=destination))
    # Assert
    assert requests == [("/redirect/chat/completions", "qwen-test", None)]


@pytest.fixture
def health_server():
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((self.path, self.headers.get("Authorization")))
            if self.path == "/redirect/health":
                self.send_response(302)
                self.send_header("Location", "/unexpected")
                self.end_headers()
            elif self.path.endswith("/health"):
                self.send_response(200)
                self.end_headers()
            elif self.path == "/denied/v1/models":
                self.send_response(401)
                self.end_headers()
            else:
                model_id = "other-model" if self.path == "/different/v1/models" else "qwen-test"
                body = json.dumps({"data": [{"id": model_id}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", requests
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize(
    ("prefix", "expected_status", "paths"),
    [
        ("", "healthy", ["/health", "/v1/models"]),
        ("/different", "model-mismatch", ["/different/health", "/different/v1/models"]),
        ("/denied", "access-denied", ["/denied/health", "/denied/v1/models"]),
        ("/redirect", "unavailable", ["/redirect/health"]),
    ],
)
def test_configured_vllm_health_and_model_check(
    health_server, monkeypatch, prefix, expected_status, paths
):
    # Arrange
    base, requests = health_server
    destination = chat.ChatDestination("TSUBAME", "qwen-test", f"{base}{prefix}/v1")
    # Two seconds are right for a user who waits, too few for a loaded CI host.
    monkeypatch.setattr("scitex_sdk.app._chat._health._REQUEST_TIMEOUT", 30)
    monkeypatch.setenv("SCITEX_APP_LLM_HEALTH_CHECK", "vllm")
    monkeypatch.setenv("SCITEX_APP_LLM_API_KEY", "fixture-token")
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-token")
    # Act
    result = chat.configured_health_status(destination)
    # Assert
    assert (result, requests) == (
        expected_status,
        [(path, "Bearer fixture-token") for path in paths],
    )
