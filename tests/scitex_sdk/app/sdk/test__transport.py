"""A bearer credential travels only over HTTPS or to loopback HTTP."""

import os

import pytest

from scitex_sdk.app.sdk._client import PlatformClient
from scitex_sdk.app.sdk._transport import (
    ALLOW_INSECURE_ENV,
    InsecureTransportError,
    require_secure_transport,
)

TOKEN = "scitex_" + "a" * 64


@pytest.fixture
def no_opt_in():
    """The insecure-HTTP opt-in is unset for the test, then restored."""
    saved = os.environ.pop(ALLOW_INSECURE_ENV, None)
    yield
    if saved is not None:
        os.environ[ALLOW_INSECURE_ENV] = saved


@pytest.fixture
def opt_in():
    """The insecure-HTTP opt-in is set for the test, then restored."""
    saved = os.environ.get(ALLOW_INSECURE_ENV)
    os.environ[ALLOW_INSECURE_ENV] = "1"
    yield
    if saved is None:
        os.environ.pop(ALLOW_INSECURE_ENV, None)
    else:
        os.environ[ALLOW_INSECURE_ENV] = saved


@pytest.mark.parametrize(
    "url",
    [
        "https://scitex.ai/api/v1/",
        "http://127.0.0.1:8000/api/",
        "http://localhost:8000/",
        "http://[::1]:8000/",
        "http://app.localhost/",
    ],
)
def test_https_and_loopback_http_are_allowed(url, no_opt_in):
    # Arrange
    target = url
    # Act
    result = require_secure_transport(target)
    # Assert
    assert result is None


@pytest.mark.parametrize(
    "url", ["http://scitex.ai/api/", "http://10.0.0.5:8000/", "ftp://scitex.ai/"]
)
def test_cleartext_off_host_is_refused(url, no_opt_in):
    # Arrange
    target = url
    # Act
    call = lambda: require_secure_transport(target)
    # Assert
    with pytest.raises(InsecureTransportError):
        call()


def test_private_network_opt_in_allows_http(opt_in):
    # Arrange
    target = "http://hub:8000/"
    # Act
    result = require_secure_transport(target)
    # Assert
    assert result is None


def test_client_refuses_before_any_request(no_opt_in):
    # Arrange: nothing listens here; the guard must fire before any I/O
    client = PlatformClient(token=TOKEN, base_url="http://remote.invalid")
    # Act
    call = lambda: client.request("GET", "/api/v1/whoami/")
    # Assert
    with pytest.raises(InsecureTransportError):
        call()


def test_refusal_message_never_contains_the_token(no_opt_in):
    # Arrange
    client = PlatformClient(token=TOKEN, base_url="http://remote.invalid")
    # Act
    try:
        client.request("GET", "/api/v1/whoami/")
        message = ""
    except InsecureTransportError as exc:
        message = str(exc)
    # Assert
    assert message and TOKEN not in message
