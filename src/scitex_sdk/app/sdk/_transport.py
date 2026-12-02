#!/usr/bin/env python3
# File: scitex_sdk/app/sdk/_transport.py

"""Where the SDK may send a bearer credential.

An API key or access token travels only over HTTPS, or over plain HTTP to
this machine's loopback interface (a local dev server). Any other ``http://``
target is refused before a request is made, because the key would cross the
network in cleartext. A private network that really has no TLS (for example
a container-to-container hop) opts in with ``SCITEX_ALLOW_INSECURE_HTTP=1``.
"""

from __future__ import annotations

import ipaddress
import os
from urllib.parse import urlsplit

#: Opt-in for plain HTTP to a non-loopback host.
ALLOW_INSECURE_ENV = "SCITEX_ALLOW_INSECURE_HTTP"

_LOOPBACK_NAMES = frozenset({"localhost"})


class InsecureTransportError(ValueError):
    """A credential would be sent over cleartext HTTP off this machine."""


def _is_loopback(host: str) -> bool:
    if host.lower() in _LOOPBACK_NAMES or host.lower().endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def require_secure_transport(url: str) -> None:
    """Raise :class:`InsecureTransportError` unless ``url`` may carry a key.

    The message names the host, never the credential.
    """
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    if scheme == "https":
        return
    host = parts.hostname or ""
    if scheme == "http" and (
        _is_loopback(host) or os.environ.get(ALLOW_INSECURE_ENV) == "1"
    ):
        return
    raise InsecureTransportError(
        f"Refusing to send an API credential to {scheme or '?'}://{host or '?'}: "
        "use https:// (plain http is allowed only for localhost). For a "
        f"private network without TLS set {ALLOW_INSECURE_ENV}=1."
    )


__all__ = ["ALLOW_INSECURE_ENV", "InsecureTransportError", "require_secure_transport"]

# EOF
