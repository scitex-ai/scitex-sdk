"""The public light compute tier over hosted MCP: the same rules as REST (§12).

A real MCP client over a socket calls an anonymous-capable endpoint serving
the tier test leaf, with ``SCITEX_API_PUBLIC_TIER`` enabling some of its
operations.
"""

import pytest
from django.test import override_settings

from tests import _api_mcp_host as host
from tests import _api_ops_tier as leaf
from tests.test_api_mcp_http import _call, _tool_names, mcp_host  # noqa: F401

TIER = {"SCITEX_API_PUBLIC_TIER": leaf.TIER}


@pytest.fixture(autouse=True)
def _tier():
    host.METERED.clear()
    with override_settings(**TIER):
        yield


def test_anonymous_agents_list_only_the_anonymous_tier_tools(mcp_host):  # noqa: F811
    # Arrange
    url = f"{mcp_host}/api/v1/mcp-tier"
    # Act
    names = _tool_names(url, None)
    # Assert
    assert names == ["calc_sums_run"]


def test_an_anonymous_tool_call_runs_in_the_public_class(mcp_host):  # noqa: F811
    # Arrange
    url = f"{mcp_host}/api/v1/mcp-tier"
    # Act
    result = _call(url, None, "calc_sums_run", {"values": [2, 3]})
    # Assert
    assert (result["structuredContent"]["data"], result["_meta"]["priority_class"]) == (
        {"total": 5, "class": "public"},
        "public",
    )


def test_an_anonymous_tool_call_is_metered_as_sponsored(mcp_host):  # noqa: F811
    # Arrange
    url = f"{mcp_host}/api/v1/mcp-tier"
    # Act
    _call(url, None, "calc_sums_run", {"values": [1]})
    # Assert
    event = host.METERED[-1]
    assert (event["payer"], event["usage_kind"], event["transport"]) == (
        "promotion",
        "public_compute",
        "mcp",
    )


def test_an_anonymous_call_of_a_key_only_tool_says_a_key_is_required(
    mcp_host,  # noqa: F811
):
    # Arrange
    from tests.test_api_mcp_http import _post, _rpc

    url = f"{mcp_host}/api/v1/mcp-tier"
    message = _rpc(
        "tools/call", {"name": "calc_renders_create", "arguments": {"values": [1]}}
    )
    # Act
    _status, _headers, body = _post(url, message, token=None)
    # Assert
    assert b"api.key_required" in body


def test_an_anonymous_call_of_a_member_tool_says_how_to_get_a_key(
    mcp_host,  # noqa: F811
):
    # Arrange
    from tests.test_api_mcp_http import _post, _rpc

    url = f"{mcp_host}/api/v1/mcp-tier"
    message = _rpc(
        "tools/call", {"name": "calc_notes_create", "arguments": {"values": [1]}}
    )
    # Act
    with override_settings(SCITEX_API_KEYS_URL="https://hub.example/keys/"):
        _status, _headers, body = _post(url, message, token=None)
    # Assert
    assert b"Create a key at https://hub.example/keys/" in body


# ------------------------------------------------------------- rate limits


class _FixedClock:
    """30 s into a minute and a UTC day: calls never straddle a window."""

    def __call__(self):
        return 86_400 * 20_000 + 30.0


def _limited(per_minute):
    from scitex_sdk.app.api_tier import TierRateLimiter

    return override_settings(
        SCITEX_API_RATE_LIMITER=TierRateLimiter(clock=_FixedClock()),
        SCITEX_API_RATE_BUCKETS={"public": {"per_minute": per_minute, "per_day": 100}},
    )


def client_ip_from_header(request):
    """A proxy-aware client IP hook: the address a trusted proxy forwarded."""
    return request.headers.get("X-Test-Client-Ip", "")


def _anonymous_sum(url, client_ip="203.0.113.7"):
    import json

    from tests.test_api_mcp_http import _post, _rpc

    message = _rpc(
        "tools/call", {"name": "calc_sums_run", "arguments": {"values": [1]}}
    )
    _status, headers, body = _post(url, message, token=None, X_Test_Client_Ip=client_ip)
    return headers, json.loads(body)["result"]


@pytest.fixture()
def fresh_limits():
    from django.core.cache import caches

    caches["default"].clear()
    with override_settings(
        SCITEX_API_CLIENT_IP="tests.test_api_mcp_tier.client_ip_from_header"
    ):
        yield
    caches["default"].clear()


def test_an_mcp_call_answers_the_rest_rate_limit_headers(
    mcp_host,
    fresh_limits,
):
    # Arrange
    url = f"{mcp_host}/api/v1/mcp-tier"
    with _limited(10):
        _anonymous_sum(url)
        # Act
        headers, _result = _anonymous_sum(url)
    # Assert
    assert (headers["RateLimit-Policy"], headers["RateLimit"]) == (
        '"per_minute";q=10;w=60, "per_day";q=100;w=86400',
        '"per_minute";r=8;t=30',
    )


def test_an_mcp_call_names_its_rate_limit_state_in_meta(
    mcp_host,
    fresh_limits,
):
    # Arrange
    url = f"{mcp_host}/api/v1/mcp-tier"
    with _limited(10):
        # Act
        _headers, result = _anonymous_sum(url)
    # Assert
    assert result["_meta"]["rate_limit"] == {
        "policy": "per_minute",
        "limit": 10,
        "remaining": 9,
        "reset_seconds": 30,
    }


def test_an_mcp_call_over_the_limit_is_a_retryable_error_result(
    mcp_host,
    fresh_limits,
):
    # Arrange
    url = f"{mcp_host}/api/v1/mcp-tier"
    with _limited(1):
        _anonymous_sum(url)
        # Act
        headers, result = _anonymous_sum(url)
    # Assert
    problem = result["structuredContent"]
    assert (
        result["isError"],
        problem["code"],
        problem["retryable"],
        result["_meta"]["retry_after"],
        headers["Retry-After"],
    ) == (True, "api.rate_limited", True, 31, "31")


def test_anonymous_mcp_calls_are_limited_per_client_ip(
    mcp_host,
    fresh_limits,
):
    # Arrange
    url = f"{mcp_host}/api/v1/mcp-tier"
    with _limited(1):
        _anonymous_sum(url, client_ip="203.0.113.7")
        # Act
        same_ip = _anonymous_sum(url, client_ip="203.0.113.7")[1]
        other_ip = _anonymous_sum(url, client_ip="198.51.100.1")[1]
    # Assert
    assert (same_ip["isError"], other_ip["isError"]) == (True, False)


def test_anonymous_mcp_calls_from_one_ipv6_64_share_a_bucket(
    mcp_host,
    fresh_limits,
):
    # Arrange
    url = f"{mcp_host}/api/v1/mcp-tier"
    with _limited(1):
        _anonymous_sum(url, client_ip="2001:db8:1:2::1")
        # Act
        result = _anonymous_sum(url, client_ip="2001:db8:1:2:ffff::9")[1]
    # Assert
    assert result["structuredContent"]["code"] == "api.rate_limited"
