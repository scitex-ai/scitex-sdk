#!/usr/bin/env python3
"""Call any operation of a SciTeX host by its operation id.

The operation grammar (:mod:`.api_ops`) makes the request derivable from the
id and the inputs alone, so one small client reaches every package::

    from scitex_sdk.app.api_client import ApiClient

    api = ApiClient("https://scitex.ai")          # key from $SCITEX_API_KEY
    api.call("hub.projects.list", limit=5)
    api.call("hub.projects.get", project_id="owner/slug")

``package.resource.verb`` gives the method and the path: a CRUD verb fixes
both. Any other last part is resolved through the host's catalogue
(``/docs/api/catalog.json``, read once per client): a declared action takes
its method and path from there, and an id in place of the verb reads that
item (``hub.users.me`` is ``GET /api/v1/hub/users/me``, the item ``me`` of
``hub.users.get``). A host without a catalogue falls back to the grammar: an
action (``POST``), on an item when the ``<resource_singular>_id`` input is
given. A host whose catalogue exists but cannot be read (a 5xx, an edge
login page instead of JSON) is not a host without one: a call off the CRUD
verbs then raises :class:`ApiCallError` instead of sending a guessed request
(``hub.users.me`` guessed as ``POST`` is a 405), and the next call reads the
catalogue again. ``GET`` inputs go in the query, the others in a JSON body;
only a write carries a fresh ``Idempotency-Key``. Standard library only.
"""

from __future__ import annotations

import json
import os
import uuid
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from .api_catalog import CATALOG_PATH, CATALOG_SCHEMA, entries_by_id

from .api_ops import API_PREFIX, CRUD_VERBS, singular
from .api_plugin import IDEMPOTENCY_KEY_HEADER

DEFAULT_BASE_URL = "https://scitex.ai"
KEY_ENVS = ("SCITEX_API_KEY", "SCITEX_API_TOKEN")
#: Methods that change state: only these carry a body and an Idempotency-Key.
WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
URL_ENV = "SCITEX_API_URL"


class ApiCallError(Exception):
    """A problem+json answer (or another non-2xx) from the host."""

    def __init__(self, status: int, body: Any):
        self.status = status
        self.body = body
        problem = body if isinstance(body, dict) else {}
        self.code = problem.get("code", "")
        detail = problem.get("detail") or problem.get("title") or str(body)[:200]
        super().__init__(f"{status} {self.code}: {detail}".replace(" :", ":"))


def _from_entry(entry: dict, inputs: dict) -> tuple:
    """``(method, path, query, body)`` from a catalogue entry's method and path."""
    method = str(entry["method"]).upper()
    segments = []
    for segment in str(entry["path"]).strip("/").split("/"):
        if segment.startswith("{") and segment.endswith("}"):
            name = segment[1:-1]
            if name not in inputs:
                raise ValueError(f"{entry['operation_id']} needs {name}")
            segment = quote(str(inputs.pop(name)), safe="")
        segments.append(segment)
    path = "/" + "/".join(segments)
    if method not in WRITE_METHODS:
        return method, path, inputs, None
    return method, path, {}, inputs


def request_for(
    operation_id: str, params: dict | None = None, catalog: dict | None = None
) -> tuple:
    """``(method, path, query, body)`` of a call.

    ``catalog`` (entries by operation id, :func:`.api_catalog.entries_by_id`)
    is the host's word for an operation off the CRUD verbs; without it, or
    for an id it does not know, the grammar alone decides.
    """
    parts = operation_id.split(".")
    if len(parts) != 3 or not all(parts):
        raise ValueError(f"operation id {operation_id!r} must be package.resource.verb")
    package, resource, verb = parts
    inputs = dict(params or {})
    id_param = f"{singular(resource)}_id"
    if catalog and verb not in CRUD_VERBS:
        if operation_id in catalog:
            return _from_entry(catalog[operation_id], inputs)
        getter = catalog.get(f"{package}.{resource}.get")
        if getter is not None and id_param not in inputs:
            # `hub.users.me`: an item id where the verb would be.
            return _from_entry(getter, {**inputs, id_param: verb})
    if verb in CRUD_VERBS:
        method, on_item, _ = CRUD_VERBS[verb]
    else:
        method, on_item = "POST", id_param in inputs
    segments = [API_PREFIX, package, resource]
    if on_item:
        if id_param not in inputs:
            raise ValueError(f"{operation_id} needs {id_param}")
        segments.append(quote(str(inputs.pop(id_param)), safe=""))
    if verb not in CRUD_VERBS:
        segments.append(verb)
    path = "/" + "/".join(segments)
    if method not in WRITE_METHODS:
        return method, path, inputs, None
    return method, path, {}, inputs


def user_agent() -> str:
    """``scitex-sdk/<version> python/<x.y>``: who is calling, for the host."""
    import platform

    from scitex_sdk import __version__

    return f"scitex-sdk/{__version__} python/{platform.python_version()}"


def _query_value(value):
    return json.dumps(value) if isinstance(value, (bool, dict, list)) else value


class ApiClient:
    """A host's operations, called by id. ``base_url``/``api_key`` default
    to ``$SCITEX_API_URL`` / ``$SCITEX_API_KEY`` (or ``$SCITEX_API_TOKEN``)."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        *,
        timeout: float = 60.0,
    ):
        self.base_url = (
            base_url or os.environ.get(URL_ENV) or DEFAULT_BASE_URL
        ).rstrip("/")
        self.api_key = api_key or next(
            (os.environ[k] for k in KEY_ENVS if os.environ.get(k)), ""
        )
        self.timeout = timeout
        self._catalog: dict | None = None

    def catalog(self) -> dict:
        """The host's catalogue entries by operation id (read once; ``{}`` if
        the host serves none). Raises :class:`ApiCallError` when the host's
        catalogue cannot be read; that failure is not remembered."""
        if self._catalog is None:
            self._catalog = self._read_catalog()
        return self._catalog

    def _read_catalog(self) -> dict:
        url = self.base_url + CATALOG_PATH
        req = Request(
            url, headers={"Accept": "application/json", "User-Agent": user_agent()}
        )
        try:
            with urlopen(req, timeout=self.timeout) as resp:
                document = json.loads(resp.read())
            schema = document.get("schema") if isinstance(document, dict) else None
            if not str(schema or "").startswith(CATALOG_SCHEMA.split("/")[0] + "/"):
                raise ValueError(f"not an API catalog (schema {schema!r})")
            return entries_by_id(document)
        except HTTPError as exc:
            if exc.code in (404, 410):
                return {}  # no catalogue: the grammar alone decides
            reason = f"HTTP {exc.code}"
        except (OSError, ValueError, KeyError, TypeError) as exc:
            reason = f"{type(exc).__name__}: {exc}"[:200]
        raise ApiCallError(
            0,
            {
                "code": "api.catalog_unreadable",
                "detail": (
                    f"cannot read the operation catalog at {url} ({reason}); "
                    "an operation off list/get/create/update/delete needs it "
                    "for its declared method and path"
                ),
            },
        )

    def call(self, operation_id: str, **params) -> Any:
        """Run ``operation_id`` with ``params``; the decoded JSON answer.

        Raises :class:`ApiCallError` for a non-2xx answer. A ``204`` is
        ``None``.
        """
        verb = operation_id.rsplit(".", 1)[-1]
        catalog = None if verb in CRUD_VERBS else self.catalog()
        method, path, query, body = request_for(operation_id, params, catalog)
        url = self.base_url + path
        if query:
            url += "?" + urlencode({k: _query_value(v) for k, v in query.items()})
        # A named client: an edge firewall in front of a host (Cloudflare on
        # scitex.ai) refuses urllib's default "Python-urllib/3.x" with a 403
        # before the request reaches the API.
        headers = {"Accept": "application/json", "User-Agent": user_agent()}
        if self.api_key:
            from .sdk._transport import require_secure_transport

            require_secure_transport(url)
            headers["Authorization"] = f"Bearer {self.api_key}"
        data = None
        if method in WRITE_METHODS:
            headers[IDEMPOTENCY_KEY_HEADER] = str(uuid.uuid4())
            headers["Content-Type"] = "application/json"
            data = json.dumps(body or {}).encode()
        req = Request(url, data=data, method=method, headers=headers)
        try:
            with urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except HTTPError as exc:
            raw = exc.read()
            try:
                problem = json.loads(raw)
            except ValueError:
                problem = raw.decode(errors="replace")
            raise ApiCallError(exc.code, problem) from None
        return json.loads(raw) if raw else None


__all__ = ["ApiCallError", "ApiClient", "request_for", "user_agent"]

# EOF
