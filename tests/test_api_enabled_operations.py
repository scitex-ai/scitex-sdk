"""The host's per-operation allowlist: a discovered leaf operation is off by default.

A leaf declares its operations; the host opts each one in through
``SCITEX_API_ENABLED_OPERATIONS``. These tests install a real distribution
(a ``.dist-info`` on ``sys.path``, found by ``importlib.metadata``) whose
plugin declares two operations, enable one, and check that the other is
unreachable on every surface: REST, hosted MCP and the catalogue.
"""

import json
import sys
from types import ModuleType, SimpleNamespace

import pytest
from django.test import Client, override_settings

from scitex_sdk.app.api_exec import ApiCaller
from scitex_sdk.app.api_serve import (
    NOT_ENABLED,
    InMemoryIdempotencyStore,
    admitted_plugins,
    api_urlpatterns,
)

ALLOWED = "gate.papers.list"
DENIED = "gate.drafts.list"


def caller(request):
    if request.headers.get("Authorization", "") != "Bearer gate-token":
        return None
    user = SimpleNamespace(username="alice", pk="alice", is_authenticated=True)
    return ApiCaller(user=user, scopes=("gate:*:read",), via="token", token_id="t")


@pytest.fixture
def installed_leaf(tmp_path):
    """Install ``scitex-gate`` (its ``scitex.apis`` entry point) for real."""
    info = tmp_path / "scitex_gate-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: scitex-gate\nVersion: 1.0\n"
    )
    (info / "entry_points.txt").write_text(
        "[scitex.apis]\ngate = tests._api_allowlist_leaf:PLUGIN\n"
    )
    sys.path.insert(0, str(tmp_path))
    try:
        yield "scitex-gate"
    finally:
        sys.path.remove(str(tmp_path))


def _host(enabled):
    """Settings and a URLconf built from them, as a host's urls.py would."""
    from scitex_sdk.app.api_mcp_http import mcp_urlpattern

    hooks = {
        "SCITEX_API_TRUSTED_DISTRIBUTIONS": ("scitex-gate",),
        "SCITEX_API_CALLER": caller,
        "SCITEX_API_IDEMPOTENCY_STORE": InMemoryIdempotencyStore(),
    }
    if enabled is not None:
        hooks["SCITEX_API_ENABLED_OPERATIONS"] = enabled
    with override_settings(**hooks):
        urls = ModuleType("gate_urls")
        urls.urlpatterns = [mcp_urlpattern()] + api_urlpatterns()
    return dict(hooks, ROOT_URLCONF=urls)


@pytest.fixture
def gate(installed_leaf):
    with override_settings(**_host((ALLOWED,))):
        yield Client()


def _get(client, url):
    return client.get(url, HTTP_AUTHORIZATION="Bearer gate-token")


def _rpc(client, method, params=None):
    return client.post(
        "/api/v1/mcp",
        json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
        ),
        content_type="application/json",
        HTTP_ACCEPT="application/json, text/event-stream",
        HTTP_AUTHORIZATION="Bearer gate-token",
    )


def _operation_ids():
    from scitex_sdk.app.api_ops import operations

    return sorted(
        op.operation_id
        for _ref, plugin in admitted_plugins()
        for op in operations(plugin)
    )


# --- REST ---------------------------------------------------------------------


def test_an_enabled_operation_is_served(gate):
    # Arrange
    url = "/api/v1/gate/papers"
    # Act
    response = _get(gate, url)
    # Assert
    assert (response.status_code, response.json()["data"]) == (200, [{"id": "p1"}])


def test_an_operation_left_out_is_a_404_problem_like_no_route_at_all(gate):
    # Arrange
    denied, missing = "/api/v1/gate/drafts", "/api/v1/gate/nothing-here"
    # Act
    answers = [_get(gate, url) for url in (denied, missing)]
    # Assert
    assert [(r.status_code, r["Content-Type"], r.json()["code"]) for r in answers] == [
        (404, "application/problem+json", "api.not_found")
    ] * 2


# --- hosted MCP ---------------------------------------------------------------


def test_an_operation_left_out_is_not_an_mcp_tool(gate):
    # Arrange
    method = "tools/list"
    # Act
    tools = _rpc(gate, method).json()["result"]["tools"]
    # Assert
    assert [tool["name"] for tool in tools] == ["gate_papers_list"]


def test_calling_an_operation_left_out_over_mcp_is_refused(gate):
    # Arrange
    params = {"name": "gate_drafts_list", "arguments": {}}
    # Act
    answer = _rpc(gate, "tools/call", params).json()
    # Assert
    assert answer["error"]["message"] == "Unknown tool: gate_drafts_list"


# --- catalogue and admission --------------------------------------------------


def test_an_operation_left_out_is_absent_from_the_catalogue(gate):
    # Arrange
    from scitex_sdk.app.api_catalog import build_catalog

    sources = [(ref.distribution, plugin) for ref, plugin in admitted_plugins()]
    # Act
    catalog = build_catalog(sources)
    # Assert
    assert [
        op["operation_id"] for p in catalog["packages"] for op in p["operations"]
    ] == [ALLOWED]


def test_the_default_admits_no_discovered_operation(installed_leaf):
    # Arrange
    NOT_ENABLED.clear()
    # Act
    with override_settings(SCITEX_API_TRUSTED_DISTRIBUTIONS=("scitex-gate",)):
        admitted = admitted_plugins()
    # Assert
    assert (admitted, NOT_ENABLED["gate"]) == ([], (ALLOWED, DENIED))


def test_the_default_mounts_nothing_for_a_trusted_leaf(installed_leaf):
    # Arrange
    settings = _host(None)
    # Act
    with override_settings(**settings):
        response = _get(Client(), "/api/v1/gate/papers")
    # Assert
    assert response.status_code == 404


@pytest.mark.parametrize(
    "enabled, expected",
    [
        (("gate.*",), [DENIED, ALLOWED]),
        (("*",), [DENIED, ALLOWED]),
        (("gate.papers.*",), [ALLOWED]),
        ("gate.papers.list, gate.drafts.list", [DENIED, ALLOWED]),
        (("Gate.Papers.List",), []),
    ],
)
def test_patterns_match_operation_ids_case_sensitively(
    installed_leaf, enabled, expected
):
    # Arrange
    settings = override_settings(
        SCITEX_API_TRUSTED_DISTRIBUTIONS=("scitex-gate",),
        SCITEX_API_ENABLED_OPERATIONS=enabled,
    )
    # Act
    with settings:
        ids = _operation_ids()
    # Assert
    assert ids == expected


def test_a_host_listed_plugin_is_not_filtered_by_the_allowlist():
    # Arrange
    from scitex_sdk.app.api_plugin import ApiPluginRef

    ref = ApiPluginRef("gate", "tests._api_allowlist_leaf:PLUGIN", "host-native")
    # Act
    with override_settings(SCITEX_API_ENABLED_OPERATIONS=()):
        admitted = admitted_plugins([ref])
    # Assert
    assert [r.path for r in admitted[0][1].routes] == ["papers", "drafts"]
