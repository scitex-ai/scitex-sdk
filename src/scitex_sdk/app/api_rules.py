#!/usr/bin/env python3
"""Stable rule ids of the SciTeX API contract v1, and the checks that need them.

Every declaration-time refusal of the operation layer names the rule it
enforces, so a leaf author, the contract test (:mod:`scitex_sdk.testing.api_contract`),
the Dev audit (``PS-SDK-WEB``) and a host's refusal log all print the same line::

    ApiContractViolation: [API-R003] clew.data.list: resource 'data' must be a plural noun

The registry lives in ``docs/design/api-contract-v1/01-rules.md``; :data:`RULES`
names the ids this SDK enforces in code. :class:`ApiContractViolation` is an
:class:`~.api_plugin.ApiPluginContractError`, so existing ``except`` clauses keep
working.
"""

from __future__ import annotations

import re

from .api_plugin import EXPOSURES, ApiPluginContractError
from .api_plugin._base import DEFAULT_CONTRACT

RULES_DOC = "docs/design/api-contract-v1/01-rules.md"

#: Rule ids enforced in code, with where they are enforced (D = declaration,
#: C = contract test, R = runtime host, W = warning: reported by
#: :func:`grammar_warnings`, never refuses a declaration or a mount).
RULES = {
    "API-D001": ("C", "every public route is generated from an ApiOperation"),
    "API-D003": ("D", "declared contract major is supported"),
    "API-A004": ("D", "only a non-project read may be public"),
    "API-D005": ("D", "no catch-all or dynamic dispatcher route"),
    "API-D006": ("D", "handler is a module:function string"),
    "API-R001": ("D", "URL grammar /api/v1/<package>/<resource>[/{id}][/<action>]"),
    "API-R002": ("D", "lowercase kebab-case package, resource and action names"),
    "API-R003": ("D", "resource is a plural noun (ends in s, not ss)"),
    "API-R004": ("R", "no trailing slash"),
    "API-R006": ("D", "reserved top-level names are not packages"),
    "API-R007": ("D", "package is the product name, never prefixed scitex"),
    "API-R008": ("W", "package is a known short product name"),
    "API-R009": ("W", "resource reads as a plural of whole words"),
    "API-V006": ("W", "an action is one verb from the canonical catalogue"),
    "API-F006": ("W", "common fields use the shared names"),
    "API-V001": ("D", "CRUD verbs fix method, item-ness and status"),
    "API-V002": ("D", "actions state item=True or item=False"),
    "API-V003": ("C", "action verbs come from the canonical verb catalogue"),
    "API-V004": ("D", "read_only applies to actions only"),
    "API-F001": ("D", "snake_case fields, parameters and enum values"),
    "API-E002": ("D", "leaf error codes are <package>.<snake>"),
    "API-G001": ("D", "only list is paginated; 1 <= default <= max <= 200"),
    "API-J001": ("D", "an async operation's Job schema carries id and state"),
    "API-H002": ("D", "rate class from the closed set"),
    "API-K001": ("D", "compute cost and exposure ceiling from the closed sets"),
    "API-K004": ("C", "public_eligible examples stay within their limits profile"),
    "API-T001": ("D", "MCP tool name derived and unique"),
    "API-T002": ("C", "MCP tools and operations map 1:1"),
    "API-O001": ("C", "OpenAPI generated and operationIds derived"),
    "API-O002": ("C", "the OpenAPI document validates"),
    "API-A002": ("C", "a missing or invalid bearer is a 401 problem"),
    "API-A003": ("C", "scope derived and enforced (403 without it)"),
    "API-E001": ("C", "errors are application/problem+json"),
    "API-I001": ("C", "writes require Idempotency-Key"),
    "API-V005": ("C", "wrong method is a 405 problem"),
    "API-C001": ("C", "additive-only changes within v1"),
}

#: Contract majors this SDK can build and serve.
CONTRACT_MAJOR = DEFAULT_CONTRACT
SUPPORTED_CONTRACTS = frozenset({CONTRACT_MAJOR})
#: Top-level ``/api/v1/`` names that are not packages (API-R006).
RESERVED_PACKAGES = frozenset({"operations", "openapi", "mcp", "health"})
COMPUTE_COSTS = ("light", "standard", "heavy")
RATE_CLASSES = ("anonymous", "standard", "search", "bulk", "interactive")
MAX_PAGE_LIMIT = 200
JOB_REQUIRED_FIELDS = ("id", "state")

# ------------------------------------------------------------ URL grammar
#: The one URL grammar every host and leaf serves (API-R001).
URL_GRAMMAR = "/api/v1/<package>/<resource>[/{<resource>_id}][/<action>]"
#: Rules reported as warnings only (layer ``W``): a host lists them in CI, and
#: an operation that trips one is still served, so tightening the grammar
#: never unmounts a live operation before its rename-with-alias lands.
WARNING_RULES = tuple(rule for rule, (layer, _) in RULES.items() if layer == "W")
#: Short product names a URL's ``<package>`` segment uses (API-R008): what a
#: person calls the product, never the distribution's internal name.
KNOWN_PACKAGES = frozenset(
    {
        "clew",
        "compute",
        "dataset",
        "figrecipe",
        "hub",
        "live-paper",
        "scholar",
        "stats",
        "writer",
    }
)
#: Abbreviated words in a segment (API-R009), with the whole word to use.
ABBREVIATIONS = {
    "args": "arguments",
    "attrs": "attributes",
    "cfg": "configs",
    "ci": "confidence-interval",
    "cis": "confidence-intervals",
    "conf": "configs",
    "dbs": "databases",
    "deps": "dependencies",
    "dirs": "directories",
    "envs": "environments",
    "imgs": "images",
    "info": "a whole word (details, metadata)",
    "infos": "a whole word (details, metadata)",
    "misc": "a whole word",
    "msgs": "messages",
    "params": "parameters",
    "perms": "permissions",
    "pkgs": "packages",
    "prefs": "preferences",
    "refs": "references",
    "reqs": "requests",
    "stats": "statistics",
    "tmp": "a whole word",
    "utils": "a whole word",
}
#: Words that end in ``s`` but are singular or uncountable (API-R009).
NOT_PLURAL = frozenset({"news", "series", "species"})
#: Plurals that end in ``-us``/``-is`` and are fine (API-R009).
PLURALS_ENDING_US_IS = frozenset(
    {"emus", "gurus", "kiwis", "menus", "skis", "taxis", "wikis"}
)
#: The shared name of a common field, keyed by the names it must not wear
#: (API-F006). ``project`` is the owner/slug of a project, ``q`` free-text
#: search, ``limit``/``cursor`` the page of a list (API-G001).
FIELD_SYNONYMS = {
    "uuid": "id",
    "pk": "id",
    "identifier": "id",
    "created": "created_at",
    "created_on": "created_at",
    "created_time": "created_at",
    "creation_date": "created_at",
    "creation_time": "created_at",
    "date_created": "created_at",
    "updated": "updated_at",
    "updated_on": "updated_at",
    "update_time": "updated_at",
    "last_updated": "updated_at",
    "modified": "updated_at",
    "modified_at": "updated_at",
    "modified_on": "updated_at",
    "last_modified": "updated_at",
    "project_id": "project",
    "project_name": "project",
    "project_slug": "project",
    "query": "q",
    "search": "q",
    "search_query": "q",
    "keyword": "q",
    "keywords": "q",
    "offset": "cursor",
    "page_token": "cursor",
    "page_size": "limit",
    "per_page": "limit",
}
#: What each shared field means, for the catalogue's grammar section.
SHARED_FIELDS = {
    "id": "the object's id (a string, one path segment)",
    "created_at": "creation time, RFC 3339 UTC with Z",
    "updated_at": "last change time, RFC 3339 UTC with Z",
    "project": "a project as owner/slug",
    "q": "free-text search of a list",
    "limit": "page size of a list",
    "cursor": "opaque cursor from the previous page's next_cursor",
}
_TIMESTAMP_SUFFIXES = ("_time", "_timestamp", "_datetime")

SNAKE_RE = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")
_ENUM_RE = re.compile(r"^[a-z0-9]+(_[a-z0-9]+)*$")
_HANDLER_RE = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*:"
    r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$"
)


class ApiContractViolation(ApiPluginContractError):
    """A declaration violates rule ``rule`` of the API contract."""

    def __init__(self, rule: str, message: str, operation_id: str | None = None):
        self.rule = rule
        self.operation_id = operation_id
        self.detail = message
        where = f"{operation_id}: " if operation_id else ""
        super().__init__(f"[{rule}] {where}{message}")


def violation(rule: str, message: str, operation_id: str | None = None):
    """The exception for ``rule`` (raise it)."""
    if rule not in RULES:  # pragma: no cover - a typo in the SDK itself
        raise KeyError(f"unknown API rule id {rule!r}")
    return ApiContractViolation(rule, message, operation_id)


def check_contract(plugin) -> None:
    """Refuse a plugin whose declared contract major this SDK cannot serve.

    A host calls this at load time on the declaration it is about to dock,
    including one read back from an installed inert descriptor, so a leaf
    built for another major is refused by rule id (API-D003) rather than
    served with a shape no client was promised.
    """
    contract = getattr(plugin, "contract", CONTRACT_MAJOR)
    if contract not in SUPPORTED_CONTRACTS:
        raise violation(
            "API-D003",
            f"{plugin.id} contract {contract} not supported (host supports "
            f"{', '.join(sorted(SUPPORTED_CONTRACTS))})",
        )


def _field_violations(fields, where: str):
    for item in fields:
        is_sort = item.name == "sort"
        if not SNAKE_RE.match(item.name):
            yield "API-F001", f"{where} field {item.name!r} must be snake_case"
        for value in item.enum or ():
            text = str(value)
            if is_sort and text.startswith("-"):
                text = text[1:]
            if not _ENUM_RE.match(text):
                yield (
                    "API-F001",
                    (
                        f"{where} field {item.name!r} enum value {value!r} must be "
                        "lowercase snake_case"
                    ),
                )


def _exposure_violations(op):
    """API-K001: the exposure ceiling is from the closed set and consistent."""
    exposure = getattr(op, "exposure", "member")
    if exposure not in EXPOSURES:
        yield "API-K001", f"exposure {exposure!r} must be one of {EXPOSURES}"
        return
    if op.public and exposure != "public_eligible":
        yield (
            "API-K001",
            f"a public operation is public_eligible, not {exposure!r}",
        )
    if exposure == "public_eligible" and op.project_scoped:
        yield (
            "API-K001",
            "a project-scoped operation reaches project data; its ceiling is "
            "'member', never 'public_eligible'",
        )


def operation_violations(op) -> list:
    """Every contract violation of one operation, as ``(rule, message)``.

    Called by ``ApiOperation.__post_init__`` (which raises the first) and by the
    contract test (which reports all of them).
    """
    out = []
    if not _HANDLER_RE.match(op.handler or ""):
        out.append(("API-D006", f"handler {op.handler!r} must be 'module:function'"))
    if op.package in RESERVED_PACKAGES:
        out.append(("API-R006", f"package {op.package!r} is a reserved /api/v1 name"))
    if op.package == "scitex" or op.package.startswith("scitex-"):
        out.append(
            (
                "API-R007",
                f"package {op.package!r} must be the product name without the "
                f"scitex prefix ({op.package.removeprefix('scitex-')!r})",
            )
        )
    if op.resource.endswith("ss"):
        out.append(
            ("API-R003", f"resource {op.resource!r} is singular; use its plural")
        )
    if op.compute_cost not in COMPUTE_COSTS:
        out.append(
            (
                "API-K001",
                f"compute_cost {op.compute_cost!r} must be one of {COMPUTE_COSTS}",
            )
        )
    out.extend(_exposure_violations(op))
    if op.rate_class not in RATE_CLASSES:
        out.append(
            ("API-H002", f"rate_class {op.rate_class!r} must be one of {RATE_CLASSES}")
        )
    if op.paginated and not 1 <= op.default_limit <= op.max_limit <= MAX_PAGE_LIMIT:
        out.append(
            (
                "API-G001",
                f"page limits must satisfy 1 <= default ({op.default_limit}) <= "
                f"max ({op.max_limit}) <= {MAX_PAGE_LIMIT}",
            )
        )
    out.extend(_field_violations(op.params, "request"))
    if op.response is not None:
        out.extend(_field_violations(op.response.fields, "response"))
        if op.is_async:
            names = {f.name for f in op.response.fields}
            missing = [n for n in JOB_REQUIRED_FIELDS if n not in names]
            if missing:
                out.append(("API-J001", f"the Job schema lacks field(s) {missing}"))
    prefix = f"{op.package}."
    for error in op.errors:
        tail = error.code[len(prefix) :] if error.code.startswith(prefix) else ""
        if not SNAKE_RE.match(tail):
            out.append(
                (
                    "API-E002",
                    f"error code {error.code!r} must be '{prefix}<snake_case>'",
                )
            )
    return out


# ------------------------------------------------------------ warnings (W)
def _word_warnings(segment: str, what: str):
    for word in segment.split("-"):
        if word in ABBREVIATIONS:
            yield (
                "API-R009",
                f"{what} {segment!r} abbreviates {word!r}; write {ABBREVIATIONS[word]}",
            )


def _plural_warnings(resource: str):
    last = resource.rsplit("-", 1)[-1]
    if last in ABBREVIATIONS:
        return  # already named by _word_warnings, with the whole word
    singular = last in NOT_PLURAL or (
        last.endswith(("us", "is")) and last not in PLURALS_ENDING_US_IS
    )
    if singular:
        yield (
            "API-R009",
            f"resource {resource!r} ends in {last!r}, which is not a plural; "
            "use a plural noun",
        )


def _field_name_warnings(fields, where: str):
    for item in fields:
        name = item.name
        canonical, hint = FIELD_SYNONYMS.get(name), ""
        if canonical is None and name.endswith(_TIMESTAMP_SUFFIXES):
            # API-F002: a point in time is *_at; a length of time *_seconds.
            canonical = name.rsplit("_", 1)[0] + "_at"
            hint = " (a duration is '*_seconds')"
        if canonical is not None:
            yield (
                "API-F006",
                f"{where} field {name!r} is spelled {canonical!r} everywhere{hint}",
            )


def _action_warnings(op):
    from .api_ops import CRUD_VERBS
    from .api_verbs import CANONICAL_ACTION_VERBS

    if op.verb in CRUD_VERBS or op.verb in CANONICAL_ACTION_VERBS:
        return
    yield (
        "API-V006",
        f"action {op.verb!r} is not one verb of the canonical action catalogue "
        "(scitex_sdk.app.api_verbs.CANONICAL_ACTION_VERBS)",
    )


def operation_warnings(op) -> list:
    """The grammar warnings (layer ``W``) of one operation, as ``(rule, message)``."""
    out = []
    if op.package not in KNOWN_PACKAGES:
        out.append(
            (
                "API-R008",
                f"package {op.package!r} is not a known product name "
                f"({', '.join(sorted(KNOWN_PACKAGES))})",
            )
        )
        out.extend(_word_warnings(op.package, "package"))
    out.extend(_word_warnings(op.resource, "resource"))
    out.extend(_plural_warnings(op.resource))
    out.extend(_action_warnings(op))
    out.extend(_field_name_warnings(op.params, "request"))
    if op.response is not None:
        out.extend(_field_name_warnings(op.response.fields, "response"))
    return out


def grammar_warnings(ops) -> list:
    """``(rule, operation_id, message)`` for every grammar warning of ``ops``.

    A host runs this over every operation it admits and lists the result in
    CI. Nothing here refuses a declaration or a mount: a warning becomes an
    error only after every live operation that trips it has been renamed with
    a deprecated alias.
    """
    return [
        (rule, op.operation_id, message)
        for op in ops
        for rule, message in operation_warnings(op)
    ]


__all__ = [
    "ABBREVIATIONS",
    "COMPUTE_COSTS",
    "CONTRACT_MAJOR",
    "FIELD_SYNONYMS",
    "JOB_REQUIRED_FIELDS",
    "KNOWN_PACKAGES",
    "MAX_PAGE_LIMIT",
    "RATE_CLASSES",
    "RESERVED_PACKAGES",
    "RULES",
    "RULES_DOC",
    "SHARED_FIELDS",
    "SUPPORTED_CONTRACTS",
    "URL_GRAMMAR",
    "WARNING_RULES",
    "ApiContractViolation",
    "check_contract",
    "grammar_warnings",
    "operation_violations",
    "operation_warnings",
    "violation",
]
