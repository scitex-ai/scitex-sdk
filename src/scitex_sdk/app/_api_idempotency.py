#!/usr/bin/env python3
"""Idempotency-key stores for write operations (``SCITEX_API_IDEMPOTENCY_STORE``).

``get(key) -> (digest, status, body) | None`` and
``put(key, digest, status, body)``; re-exported by :mod:`.api_serve`.
"""

from __future__ import annotations

import threading
from collections import OrderedDict


class InMemoryIdempotencyStore:
    """A bounded single-process idempotency store (tests, local hosts)."""

    def __init__(self, capacity: int = 10_000):
        self._data: OrderedDict = OrderedDict()
        self._lock = threading.Lock()
        self._capacity = capacity

    def get(self, key):
        with self._lock:
            return self._data.get(key)

    def put(self, key, digest, status, body):
        with self._lock:
            self._data[key] = (digest, status, body)
            while len(self._data) > self._capacity:
                self._data.popitem(last=False)


class CacheIdempotencyStore:
    """Idempotency keys in the host's Django cache (shared across workers).

    Keys live ``timeout`` seconds (default 24 h, the replay window clients
    are promised). A host whose cache is per-process should use a shared
    backend (Redis) for this to hold across workers.
    """

    def __init__(self, timeout: int = 24 * 3600, alias: str = "default"):
        self.timeout = timeout
        self.alias = alias

    def _key(self, key) -> str:
        import hashlib

        return "scitex-api-idem:" + hashlib.sha256(repr(key).encode()).hexdigest()

    def get(self, key):
        from django.core.cache import caches

        value = caches[self.alias].get(self._key(key))
        return tuple(value) if value is not None else None

    def put(self, key, digest, status, body):
        from django.core.cache import caches

        caches[self.alias].set(self._key(key), (digest, status, body), self.timeout)


__all__ = ["CacheIdempotencyStore", "InMemoryIdempotencyStore"]
