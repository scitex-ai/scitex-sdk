#!/usr/bin/env python3
# Timestamp: 2026-07-13
# File: tests/scitex_sdk/app/test_embed.py

"""Tests for scitex_sdk.app.embed — the public host-embedding API surface."""

from __future__ import annotations

import socket

import pytest

from scitex_sdk import app as scitex_app
import scitex_sdk.app.embed as embed
from scitex_sdk.app import _django, _standalone


def test_embed_run_standalone_is_standalone_impl():
    # Arrange
    # Act
    # Assert
    assert embed.run_standalone is _standalone.run_standalone


def test_embed_scitex_app_config_is_django_impl():
    # Arrange
    # Act
    # Assert
    assert embed.ScitexAppConfig is _django.ScitexAppConfig


def test_embed_scitex_api_dispatch_is_django_impl():
    # Arrange
    # Act
    # Assert
    assert embed.scitex_api_dispatch is _django.scitex_api_dispatch


def test_embed_scitex_editor_page_is_django_impl():
    # Arrange
    # Act
    # Assert
    assert embed.scitex_editor_page is _django.scitex_editor_page


def test_embed_scitex_urlpatterns_is_django_impl():
    # Arrange
    # Act
    # Assert
    assert embed.scitex_urlpatterns is _django.scitex_urlpatterns


def test_embed_reachable_via_lazy_attribute_on_package():
    # Arrange
    # Act
    resolved = scitex_app.embed
    # Assert
    assert resolved is embed


def test_embed_in_public_all():
    # Arrange
    # Act
    # Assert
    assert "embed" in scitex_app.__all__


def test_embed_all_exports_resolve_to_non_none():
    # Arrange
    missing = [name for name in embed.__all__ if getattr(embed, name) is None]
    # Act
    # Assert
    assert missing == []


def _ipv6_listener():
    try:
        listener = socket.create_server(("::1", 0), family=socket.AF_INET6)
    except OSError:
        pytest.skip("this machine has no IPv6 loopback")
    return listener


def test_a_free_port_on_an_ipv6_address_is_free():
    # Arrange
    with _ipv6_listener() as listener:
        port = listener.getsockname()[1]
    # Act
    free = embed._port_is_free("::1", port)
    # Assert
    assert free is True


def test_a_used_port_on_an_ipv6_address_is_not_free():
    # Arrange
    with _ipv6_listener() as listener:
        port = listener.getsockname()[1]
        # Act
        free = embed._port_is_free("::1", port)
    # Assert
    assert free is False


# EOF
