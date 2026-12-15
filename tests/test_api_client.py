"""``ApiClient`` and ``scitex-sdk api call``: any operation by its id."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from click.testing import CliRunner

from scitex_sdk.app.api_client import ApiCallError, ApiClient, request_for


@pytest.mark.parametrize(
    "oid, params, expected",
    [
        (
            "hub.projects.list",
            {"limit": 5},
            ("GET", "/api/v1/hub/projects", {"limit": 5}, None),
        ),
        (
            "hub.projects.get",
            {"project_id": "a/b"},
            ("GET", "/api/v1/hub/projects/a%2Fb", {}, None),
        ),
        (
            "hub.projects.create",
            {"name": "x"},
            ("POST", "/api/v1/hub/projects", {}, {"name": "x"}),
        ),
        (
            "hub.projects.update",
            {"project_id": "p", "visibility": "public"},
            ("PATCH", "/api/v1/hub/projects/p", {}, {"visibility": "public"}),
        ),
        (
            "hub.projects.delete",
            {"project_id": "p"},
            ("DELETE", "/api/v1/hub/projects/p", {}, {}),
        ),
        (
            "hub.projects.export",
            {"project_id": "p"},
            ("POST", "/api/v1/hub/projects/p/export", {}, {}),
        ),
        (
            "stats.tests.run",
            {"data": [1]},
            ("POST", "/api/v1/stats/tests/run", {}, {"data": [1]}),
        ),
        (
            "cache.cache-entries.get",
            {"cache_entry_id": "k"},
            ("GET", "/api/v1/cache/cache-entries/k", {}, None),
        ),
    ],
)
def test_request_for_derives_method_and_path_from_the_grammar(oid, params, expected):
    # Arrange
    inputs = dict(params)
    # Act
    request = request_for(oid, inputs)
    # Assert
    assert request == expected


def test_request_for_refuses_an_id_that_is_not_three_parts():
    # Arrange
    oid = "hub.projects"
    # Act
    call = lambda: request_for(oid)
    # Assert
    with pytest.raises(ValueError, match="package.resource.verb"):
        call()


def test_request_for_refuses_an_item_operation_without_its_id():
    # Arrange
    oid = "hub.projects.get"
    # Act
    call = lambda: request_for(oid, {})
    # Assert
    with pytest.raises(ValueError, match="project_id"):
        call()


def _entry(operation_id, method, path):
    return {"operation_id": operation_id, "method": method, "path": path}


#: What a host serves at /docs/api/catalog.json (only the keys the client reads).
CATALOG = {
    "schema": "scitex.api-catalog/1",
    "packages": [
        {
            "package": "hub",
            "operations": [
                _entry("hub.users.get", "GET", "/api/v1/hub/users/{user_id}"),
                _entry("hub.tokens.rotate", "POST", "/api/v1/hub/tokens/{token_id}/rotate"),
                _entry("hub.jobs.logs", "GET", "/api/v1/hub/jobs/{job_id}/logs"),
            ],
        }
    ],
}


class _Recorder(BaseHTTPRequestHandler):
    seen: list = []
    flaky = 0

    def _answer(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode() if length else ""
        self.seen.append((self.command, self.path, dict(self.headers), body))
        if self.path == "/nocatalog/docs/api/catalog.json":
            status, payload = 404, {"status": 404, "code": "not_found"}
        elif self.path == "/broken/docs/api/catalog.json":
            status, payload = 503, {"status": 503}
        elif self.path == "/flaky/docs/api/catalog.json":
            _Recorder.flaky += 1
            status, payload = (503, {}) if _Recorder.flaky == 1 else (200, CATALOG)
        elif self.path == "/login/docs/api/catalog.json":
            # An edge login wall (e.g. Cloudflare Access): a redirect to HTML.
            self.send_response(302)
            self.send_header("Location", "/login-page")
            self.end_headers()
            return
        elif self.path == "/login-page":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<html>sign in</html>")
            return
        elif self.path.endswith("/docs/api/catalog.json"):
            status, payload = 200, CATALOG
        elif "/missing" in self.path:
            status, payload = 404, {"status": 404, "code": "notes.not_found"}
        else:
            status, payload = 200, {"data": {"ok": True}}
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())

    do_GET = do_POST = do_PATCH = do_DELETE = _answer

    def log_message(self, *args):
        pass


@pytest.fixture()
def server():
    _Recorder.seen = []
    _Recorder.flaky = 0
    httpd = HTTPServer(("127.0.0.1", 0), _Recorder)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def test_client_get_sends_inputs_as_query(server):
    # Arrange
    api = ApiClient(server, "k123")
    # Act
    api.call("notes.notes.list", q="a")
    # Assert
    assert _Recorder.seen[0][:2] == ("GET", "/api/v1/notes/notes?q=a")


def test_client_sends_the_key_as_a_bearer(server):
    # Arrange
    api = ApiClient(server, "k123")
    # Act
    api.call("notes.notes.list")
    # Assert
    assert _Recorder.seen[0][2]["Authorization"] == "Bearer k123"


def test_client_write_sends_a_json_body(server):
    # Arrange
    api = ApiClient(server, "k123")
    # Act
    api.call("notes.notes.create", project="o/s", title="t")
    # Assert
    assert json.loads(_Recorder.seen[0][3]) == {"project": "o/s", "title": "t"}


def test_client_write_sends_an_idempotency_key(server):
    # Arrange
    api = ApiClient(server, "k123")
    # Act
    api.call("notes.notes.create", title="t")
    # Assert
    assert _Recorder.seen[0][2].get("Idempotency-Key")


def test_client_names_itself_in_the_user_agent(server):
    # Arrange
    api = ApiClient(server, "k123")
    # Act
    api.call("notes.notes.list")
    # Assert
    assert _Recorder.seen[0][2]["User-Agent"].startswith("scitex-sdk/")


def test_client_returns_the_decoded_answer(server):
    # Arrange
    api = ApiClient(server, "k123")
    # Act
    answer = api.call("notes.notes.list")
    # Assert
    assert answer == {"data": {"ok": True}}


def test_client_raises_the_problem_code_of_an_error(server):
    # Arrange
    api = ApiClient(server, "k123")
    # Act
    call = lambda: api.call("notes.missing.get", missing_id="x")
    # Assert
    with pytest.raises(ApiCallError, match="notes.not_found"):
        call()


@pytest.fixture()
def key_in_env():
    import os

    previous = os.environ.get("SCITEX_API_KEY")
    os.environ["SCITEX_API_KEY"] = "from-env"
    yield
    if previous is None:
        os.environ.pop("SCITEX_API_KEY", None)
    else:
        os.environ["SCITEX_API_KEY"] = previous


def test_client_reads_the_key_from_the_environment(key_in_env):
    # Arrange
    expected = "from-env"
    # Act
    api = ApiClient("https://example.org")
    # Assert
    assert api.api_key == expected


def test_cli_call_prints_the_answer_as_json(server):
    # Arrange
    from scitex_sdk.app.api_inventory import sdk_api_group

    args = ["call", "notes.notes.list", "-p", "limit=2", "--base-url", server]
    # Act
    result = CliRunner().invoke(sdk_api_group(), args, env={"SCITEX_API_KEY": "k"})
    # Assert
    assert json.loads(result.output) == {"data": {"ok": True}}


def test_cli_call_parses_json_param_values(server):
    # Arrange
    from scitex_sdk.app.api_inventory import sdk_api_group

    args = ["call", "notes.notes.list", "-p", "limit=2", "--base-url", server]
    # Act
    CliRunner().invoke(sdk_api_group(), args, env={"SCITEX_API_KEY": "k"})
    # Assert
    assert _Recorder.seen[-1][1] == "/api/v1/notes/notes?limit=2"


def test_cli_call_refuses_a_param_without_equals():
    # Arrange
    from scitex_sdk.app.api_inventory import sdk_api_group

    args = ["call", "notes.notes.list", "-p", "x"]
    # Act
    result = CliRunner().invoke(sdk_api_group(), args)
    # Assert
    assert result.exit_code != 0


def _api_requests():
    return [seen[:2] for seen in _Recorder.seen if "/api/v1/" in seen[1]]


def test_an_item_alias_in_place_of_a_verb_is_a_get_of_that_item(server):
    # Arrange: hub.users.me reads the item `me` of hub.users.get
    api = ApiClient(server, "k123")
    # Act
    api.call("hub.users.me")
    # Assert
    assert _api_requests() == [("GET", "/api/v1/hub/users/me")]


def test_an_action_verb_takes_its_method_and_path_from_the_catalogue(server):
    # Arrange
    api = ApiClient(server, "k123")
    # Act
    api.call("hub.tokens.rotate", token_id="t1")
    # Assert
    assert _api_requests() == [("POST", "/api/v1/hub/tokens/t1/rotate")]


def test_the_catalogue_is_read_once_per_client(server):
    # Arrange
    api = ApiClient(server, "k123")
    # Act
    api.call("hub.users.me")
    api.call("hub.users.me")
    # Assert
    assert [s[1] for s in _Recorder.seen].count("/docs/api/catalog.json") == 1


def test_a_crud_verb_needs_no_catalogue(server):
    # Arrange
    api = ApiClient(server, "k123")
    # Act
    api.call("hub.projects.list")
    # Assert
    assert [s[1] for s in _Recorder.seen] == ["/api/v1/hub/projects"]


def test_without_a_catalogue_an_unknown_verb_falls_back_to_the_grammar(server):
    # Arrange: a host that serves no catalogue
    api = ApiClient(server + "/nocatalog", "k123")
    # Act
    api.call("stats.tests.run", data=[1])
    # Assert
    assert _api_requests()[-1] == ("POST", "/nocatalog/api/v1/stats/tests/run")


def test_cli_call_resolves_an_item_alias(server):
    # Arrange
    from scitex_sdk.app.api_inventory import sdk_api_group

    args = ["call", "hub.users.me", "--base-url", server]
    # Act
    CliRunner().invoke(sdk_api_group(), args, env={"SCITEX_API_KEY": "k"})
    # Assert
    assert _api_requests() == [("GET", "/api/v1/hub/users/me")]


def test_a_declared_get_action_sends_its_inputs_as_query(server):
    # Arrange: a GET the catalogue declares off the CRUD verbs
    api = ApiClient(server, "k123")
    # Act
    api.call("hub.jobs.logs", job_id="j1", tail=20)
    # Assert
    assert _api_requests() == [("GET", "/api/v1/hub/jobs/j1/logs?tail=20")]


def test_a_declared_get_carries_no_idempotency_key_and_no_body(server):
    # Arrange
    api = ApiClient(server, "k123")
    # Act
    api.call("hub.users.me")
    # Assert
    method, path, headers, body = _Recorder.seen[-1]
    assert (method, "Idempotency-Key" in headers, body) == ("GET", False, "")


def test_a_declared_write_carries_an_idempotency_key_and_a_json_body(server):
    # Arrange
    api = ApiClient(server, "k123")
    # Act
    api.call("hub.tokens.rotate", token_id="t1", note="n")
    # Assert
    method, path, headers, body = _Recorder.seen[-1]
    assert (method, bool(headers.get("Idempotency-Key")), json.loads(body)) == (
        "POST",
        True,
        {"note": "n"},
    )


@pytest.mark.parametrize("prefix", ["/broken", "/login"])
def test_an_unreadable_catalogue_refuses_to_guess_an_undeclared_verb(server, prefix):
    # Arrange: the host has a catalogue the client cannot read (5xx, login wall)
    api = ApiClient(server + prefix, "k123")
    # Act
    call = lambda: api.call("hub.users.me")
    # Assert
    with pytest.raises(ApiCallError, match="catalog"):
        call()


@pytest.mark.parametrize("prefix", ["/broken", "/login"])
def test_an_unreadable_catalogue_sends_no_guessed_request(server, prefix):
    # Arrange
    api = ApiClient(server + prefix, "k123")
    # Act
    with pytest.raises(ApiCallError):
        api.call("hub.users.me")
    # Assert
    assert _api_requests() == []


def test_an_unreadable_catalogue_is_read_again_on_the_next_call(server):
    # Arrange: the first catalogue read fails, the second succeeds
    api = ApiClient(server + "/flaky", "k123")
    with pytest.raises(ApiCallError):
        api.call("hub.users.me")
    # Act
    api.call("hub.users.me")
    # Assert
    assert _api_requests() == [("GET", "/flaky/api/v1/hub/users/me")]


def test_a_crud_verb_works_while_the_catalogue_is_unreadable(server):
    # Arrange
    api = ApiClient(server + "/broken", "k123")
    # Act
    api.call("hub.projects.list", limit=1)
    # Assert
    assert _api_requests() == [("GET", "/broken/api/v1/hub/projects?limit=1")]


def test_cli_call_reports_an_unreadable_catalogue_without_a_request(server):
    # Arrange
    from scitex_sdk.app.api_inventory import sdk_api_group

    args = ["call", "hub.users.me", "--base-url", server + "/broken"]
    # Act
    result = CliRunner().invoke(sdk_api_group(), args, env={"SCITEX_API_KEY": "k"})
    # Assert
    assert (result.exit_code, _api_requests()) == (1, [])


def test_cli_call_sends_a_declared_get_as_query(server):
    # Arrange
    from scitex_sdk.app.api_inventory import sdk_api_group

    args = ["call", "hub.jobs.logs", "-p", "job_id=j1", "-p", "tail=5"]
    args += ["--base-url", server]
    # Act
    CliRunner().invoke(sdk_api_group(), args, env={"SCITEX_API_KEY": "k"})
    # Assert
    assert _api_requests() == [("GET", "/api/v1/hub/jobs/j1/logs?tail=5")]
