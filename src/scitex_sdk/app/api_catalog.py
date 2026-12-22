#!/usr/bin/env python3
"""The API CATALOGUE: every operation a host serves, as one plain document.

The skills catalogue lists what a package can teach; this one lists what a
host can DO over the API. Both are derived, never written: a catalogue entry
is read from an :class:`~.api_ops.ApiOperation`, so its method, URL, scope,
parameters, MCP tool and examples cannot disagree with what is served.

Three parts, each usable on its own:

``operation_entry(op)``   one operation as a dict, with copyable examples
                          for every interface (curl, Python, CLI, MCP)
``build_catalog(...)``    the whole document (schema :data:`CATALOG_SCHEMA`)
                          from ``(distribution, plugin)`` pairs
``page_operations(...)``  the operations that belong to one app's pages

Which operations belong to a page (the rule a host applies, so every host
shows the same list):

1. the operations the app's manifest names in ``actions[].operation``, in the
   order declared (an operation the host does not serve is left out), then
2. every operation of the API package whose name is the app's name
   (``/apps/stats/`` lists ``/api/v1/stats/...``).

An app with neither gets an empty list, and a host shows nothing for it.

Versioning: :data:`CATALOG_SCHEMA` names the document's major. Within one
major, keys are only ever added (API-C001); a reader ignores keys it does
not know.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence

from .api_ops import API_PREFIX, ApiOperation, operations
from .api_plugin import IDEMPOTENCY_KEY_HEADER

CATALOG_SCHEMA = "scitex.api-catalog/1"
DEFAULT_BASE_URL = "https://scitex.ai"
#: The environment variable every example reads the caller's key from.
KEY_ENV = "SCITEX_API_KEY"
#: Interfaces every entry carries an example for, in display order.
INTERFACES = ("curl", "python", "cli", "mcp")
#: The language each example is written in (for highlighting and labels).
EXAMPLE_LANGUAGES = {"curl": "bash", "python": "python", "cli": "bash", "mcp": "json"}
#: Where a host documents APIs and skills: the same shape for both, keyed by
#: the owning distribution (the provider), so one package's operations and
#: its skills sit side by side:
#:   /docs/api/<distribution>/[<operation_id>/]
#:   /docs/skills/<distribution>/[<namespace>/<name>/]
DOCS_API_ROOT = "/docs/api/"
DOCS_SKILLS_ROOT = "/docs/skills/"
#: Where a host serves the whole catalogue as JSON (``ApiClient`` reads it).
CATALOG_PATH = DOCS_API_ROOT + "catalog.json"


def api_docs_path(distribution: str, operation_id: str = "") -> str:
    """The docs page of a provider's API, or of one of its operations."""
    from urllib.parse import quote

    path = f"{DOCS_API_ROOT}{quote(distribution, safe='')}/"
    return f"{path}{quote(operation_id, safe='')}/" if operation_id else path


def skill_docs_path(distribution: str, namespace: str = "", name: str = "") -> str:
    """The docs page of a provider's skills, or of one skill leaf."""
    from urllib.parse import quote

    path = f"{DOCS_SKILLS_ROOT}{quote(distribution, safe='')}/"
    if namespace and name:
        path += f"{quote(namespace, safe='')}/{quote(name, safe='')}/"
    return path


_OPERATION_ID_RE = re.compile(
    r"^[a-z][a-z0-9]*(-[a-z0-9]+)*\.[a-z][a-z0-9]*(-[a-z0-9]+)*"
    r"\.[a-z][a-z0-9]*(-[a-z0-9]+)*$"
)
_ACTION_ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_ACTION_KEYS = {"id", "title", "description", "operation", "next"}


# ------------------------------------------------------------------ examples
def example_value(field):
    """A placeholder value for ``field`` that reads as one in every language."""
    if field.name == "project":
        return "owner/slug"
    if field.enum:
        return field.enum[0]
    return {
        "integer": 1,
        "number": 1.0,
        "boolean": True,
        "object": {},
        "array": [],
    }.get(field.type, f"<{field.name}>")


def _example_params(op: ApiOperation) -> dict:
    """The required inputs of ``op`` with placeholder values (path id first)."""
    params = {}
    if op.id_param:
        params[op.id_param] = f"<{op.id_param}>"
    for item in op.request_fields():
        if item.required:
            params[item.name] = example_value(item)
    return params


def _query(params: Mapping) -> str:
    from urllib.parse import urlencode

    return urlencode(
        {
            k: json.dumps(v) if isinstance(v, (bool, dict, list)) else v
            for k, v in params.items()
        },
        safe="<>/",
    )


def _curl(op: ApiOperation, base_url: str, params: dict) -> str:
    body = {k: v for k, v in params.items() if k != op.id_param}
    path = op.url
    if op.id_param:
        path = path.replace("{" + op.id_param + "}", params[op.id_param])
    url = base_url + path
    lines = []
    if op.method == "GET":
        lines.append(f'curl "{url}?{_query(body)}"' if body else f'curl "{url}"')
    else:
        lines.append(f'curl -X {op.method} "{url}"')
    if not op.public:
        lines.append(f'-H "Authorization: Bearer ${KEY_ENV}"')
    if op.access == "write":
        lines.append(f'-H "{IDEMPOTENCY_KEY_HEADER}: $(uuidgen)"')
    if op.method != "GET" and body:
        lines.append('-H "Content-Type: application/json"')
        lines.append(f"-d '{json.dumps(body)}'")
    return " \\\n  ".join(lines)


def _python_literal(value) -> str:
    return repr(value)


def _python(op: ApiOperation, base_url: str, params: dict) -> str:
    args = [repr(op.operation_id)]
    args += [f"{k}={_python_literal(v)}" for k, v in params.items()]
    return (
        "from scitex_sdk.app.api_client import ApiClient\n\n"
        f'api = ApiClient("{base_url}")  # key from ${KEY_ENV}\n'
        f"api.call({', '.join(args)})"
    )


def _cli(op: ApiOperation, base_url: str, params: dict) -> str:
    parts = ["scitex-sdk api call", op.operation_id]
    for key, value in params.items():
        text = value if isinstance(value, str) else json.dumps(value)
        parts.append(f"-p {key}={_shell_word(text)}")
    if base_url != DEFAULT_BASE_URL:
        parts.append(f"--base-url {base_url}")
    return " ".join(parts)


def _shell_word(text: str) -> str:
    return text if re.fullmatch(r"[A-Za-z0-9_./:@-]+", text) else f"'{text}'"


def _mcp(op: ApiOperation, params: dict) -> str:
    return json.dumps({"name": op.mcp_name, "arguments": params}, ensure_ascii=False)


def examples(op: ApiOperation, base_url: str = DEFAULT_BASE_URL) -> dict:
    """Copyable calls of ``op`` in every interface of :data:`INTERFACES`.

    Each example passes the operation's REQUIRED inputs as placeholders, so it
    is complete yet short; the parameter table lists the optional ones.
    """
    base = base_url.rstrip("/")
    params = _example_params(op)
    return {
        "curl": _curl(op, base, params),
        "python": _python(op, base, params),
        "cli": _cli(op, base, params),
        "mcp": _mcp(op, params),
    }


# -------------------------------------------------------------------- entries
def _params(op: ApiOperation) -> list:
    rows = []
    if op.id_param:
        rows.append(
            {
                "name": op.id_param,
                "in": "path",
                "type": "string",
                "required": True,
                "description": f"Id of the {op.id_param[:-3].replace('_', ' ')}",
            }
        )
    where = "query" if op.method == "GET" else "body"
    for item in op.request_fields():
        row = {
            "name": item.name,
            "in": where,
            "type": item.type,
            "required": bool(item.required),
            "description": item.description,
        }
        if item.label:
            row["label"] = item.label
        if item.enum:
            row["enum"] = list(item.enum)
        rows.append(row)
    return rows


def operation_entry(
    op: ApiOperation, *, base_url: str = DEFAULT_BASE_URL, distribution: str = ""
) -> dict:
    """``op`` as one catalogue entry (a JSON-ready dict)."""
    return {
        "operation_id": op.operation_id,
        "package": op.package,
        "distribution": distribution,
        "resource": op.resource,
        "verb": op.verb,
        "summary": op.summary,
        "method": op.method,
        "path": op.url,
        "success_status": op.success_status,
        "async": op.is_async,
        "changes_data": op.access == "write",
        "auth": {
            "public": bool(op.public),
            "scope": None if op.public else op.scope,
            "project_scoped": bool(op.project_scoped),
            "idempotency_key": op.access == "write",
        },
        "paginated": bool(op.paginated),
        "params": _params(op),
        "mcp_tool": op.mcp_name,
        "examples": examples(op, base_url),
        "docs_path": (
            api_docs_path(distribution, op.operation_id) if distribution else None
        ),
    }


def build_catalog(sources: Iterable, *, base_url: str = DEFAULT_BASE_URL) -> dict:
    """The catalogue of ``sources``: ``(distribution, plugin)`` pairs.

    Packages are sorted by name and operations keep their declaration order.
    """
    packages = []
    for distribution, plugin in sources:
        packages.append(
            {
                "package": plugin.id,
                "title": plugin.title,
                "distribution": distribution or "",
                "api_version": plugin.api_version,
                "base_path": f"/{API_PREFIX}/{plugin.id}",
                "docs_path": api_docs_path(distribution) if distribution else None,
                "operations": [
                    operation_entry(op, base_url=base_url, distribution=distribution)
                    for op in operations(plugin)
                ],
            }
        )
    packages.sort(key=lambda row: row["package"])
    return {
        "schema": CATALOG_SCHEMA,
        "base_url": base_url.rstrip("/"),
        "key_env": KEY_ENV,
        "interfaces": list(INTERFACES),
        "example_languages": dict(EXAMPLE_LANGUAGES),
        "grammar": grammar_section(packages),
        "packages": packages,
    }


def grammar_section(packages: Sequence = ()) -> dict:
    """How every URL of the catalogue is built, so one can be read at a glance.

    ``packages`` are catalogue package rows; the actions in use are read from
    them. The rules behind each line are in ``api_rules`` (API-R/V/F ids).
    """
    from .api_ops import CRUD_VERBS
    from .api_rules import KNOWN_PACKAGES, SHARED_FIELDS, URL_GRAMMAR

    def _crud(verb):
        method, item, _access = CRUD_VERBS[verb]
        return f"{method} /<resource>" + ("/{<resource>_id}" if item else "")

    actions = sorted(
        {
            entry["verb"]
            for row in packages
            for entry in row.get("operations", ())
            if entry["verb"] not in CRUD_VERBS
        }
    )
    return {
        "url": URL_GRAMMAR,
        "package": (
            "the short product name, never prefixed scitex "
            "(live-paper, not scitex-live-paper)"
        ),
        "packages": sorted(KNOWN_PACKAGES),
        "resource": (
            "a plural noun in lowercase kebab-case, whole words "
            "(projects, credit-entries)"
        ),
        "verbs": {verb: _crud(verb) for verb in CRUD_VERBS},
        "action": (
            "POST /<resource>[/{<resource>_id}]/<action>: one lowercase verb, "
            "only where no CRUD verb fits (validate, export, cancel)"
        ),
        "actions_in_use": actions,
        "fields": dict(SHARED_FIELDS),
        "case": "path segments kebab-case; JSON fields and parameters snake_case",
        "operation_id": "<package>.<resource>.<verb>",
        "scope": "<package>:<resource>:<read|write>",
        "mcp_tool": "<package>_<resource>_<verb> (- becomes _)",
    }


def entries_by_id(catalog: Mapping) -> dict:
    """Every entry of ``catalog`` keyed by operation id."""
    return {
        entry["operation_id"]: entry
        for package in catalog.get("packages", ())
        for entry in package.get("operations", ())
    }


# ----------------------------------------------------------- page association
def _package_name(app: str) -> str:
    return str(app or "").strip().lower().replace("_", "-")


def page_operations(
    index: Mapping, *, app: str = "", declared: Sequence[str] = ()
) -> list:
    """The entries of ``index`` (operation id -> entry) for one app's pages.

    See the module docstring for the rule. ``declared`` is the app's manifest
    ``actions[].operation`` ids; ids the host does not serve are skipped, and
    no entry appears twice.
    """
    out, seen = [], set()
    for oid in declared:
        if oid in index and oid not in seen:
            out.append(index[oid])
            seen.add(oid)
    package = _package_name(app)
    if package:
        for oid, entry in index.items():
            if entry.get("package") == package and oid not in seen:
                out.append(entry)
                seen.add(oid)
    return out


def declared_operations(actions: Sequence) -> list:
    """The operation ids a manifest's ``actions`` name, in order."""
    return [
        item["operation"]
        for item in actions or ()
        if isinstance(item, Mapping) and item.get("operation")
    ]


def unserved_operations(actions: Sequence, index: Mapping) -> list:
    """The operation ids ``actions`` declares that ``index`` does not serve.

    The registration rule's check (API-P002): an app's manifest may only
    name operations its host actually serves, so a page never links to an
    operation that does not exist.
    """
    return [oid for oid in declared_operations(actions) if oid not in index]


def normalize_actions(value) -> list:
    """Validate a manifest ``actions`` list; ``ValueError`` names the problem.

    Each action is ``{"id", "title", "description"?, "operation"?, "next"?}``:
    ``id`` is kebab-case and unique, ``operation`` an operation id
    (``package.resource.verb``), ``next`` a list of ``<app>.<action-id>``.
    An action without ``operation`` is web-only today (an API gap).
    """
    if not isinstance(value, list):
        raise ValueError("'actions' must be a list of objects")
    seen = set()
    for position, item in enumerate(value):
        where = f"'actions'[{position}]"
        if not isinstance(item, dict):
            raise ValueError(f"{where} must be an object")
        unknown = set(item) - _ACTION_KEYS
        if unknown:
            raise ValueError(
                f"{where} has unknown key(s) {sorted(unknown)}; "
                f"allowed: {sorted(_ACTION_KEYS)}"
            )
        ident = item.get("id")
        if not isinstance(ident, str) or not _ACTION_ID_RE.match(ident):
            raise ValueError(f"{where} 'id' must be kebab-case (got {ident!r})")
        if ident in seen:
            raise ValueError(f"{where} repeats id {ident!r}")
        seen.add(ident)
        title = item.get("title")
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"{where} needs a non-empty 'title'")
        if "description" in item and not isinstance(item["description"], str):
            raise ValueError(f"{where} 'description' must be a string")
        operation = item.get("operation")
        if operation is not None and not (
            isinstance(operation, str) and _OPERATION_ID_RE.match(operation)
        ):
            raise ValueError(
                f"{where} 'operation' must be an operation id "
                f"package.resource.verb (got {operation!r})"
            )
        nxt = item.get("next", [])
        if not isinstance(nxt, list) or not all(isinstance(n, str) for n in nxt):
            raise ValueError(f"{where} 'next' must be a list of strings")
    return value


__all__ = [
    "CATALOG_SCHEMA",
    "DEFAULT_BASE_URL",
    "DOCS_API_ROOT",
    "DOCS_SKILLS_ROOT",
    "EXAMPLE_LANGUAGES",
    "INTERFACES",
    "KEY_ENV",
    "api_docs_path",
    "build_catalog",
    "declared_operations",
    "entries_by_id",
    "example_value",
    "examples",
    "grammar_section",
    "normalize_actions",
    "operation_entry",
    "page_operations",
    "skill_docs_path",
    "unserved_operations",
]

# EOF
