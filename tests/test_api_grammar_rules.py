"""The URL grammar checks a person can read a URL by (API-R007/R008/R009, V006, F006).

Errors refuse the declaration (and so mounting); warnings are reported by
``grammar_warnings`` over a host's whole operation list and never refuse.
"""

import pytest

from scitex_sdk.app.api_catalog import build_catalog
from scitex_sdk.app.api_ops import ApiOperation, build_plugin
from scitex_sdk.app.api_plugin import ApiField, ApiSchema
from scitex_sdk.app.api_rules import (
    KNOWN_PACKAGES,
    RULES,
    WARNING_RULES,
    ApiContractViolation,
    grammar_warnings,
)

H = "tests._api_ops_leaf:get_note"


def _op(**kwargs):
    base = dict(package="writer", resource="notes", verb="get", handler=H)
    base.update(kwargs)
    return ApiOperation(**base)


def _refusal(**kwargs):
    try:
        _op(**kwargs)
    except ApiContractViolation as exc:
        return exc.rule
    return None


def _warned(*ops):
    return sorted({(rule, oid) for rule, oid, _message in grammar_warnings(ops)})


@pytest.mark.parametrize(
    "kwargs, rule",
    [
        (dict(package="scitex-writer"), "API-R007"),
        (dict(package="scitex"), "API-R007"),
        (dict(resource="accesses"), None),
        (dict(resource="access"), "API-R003"),
        (dict(resource="progress"), "API-R003"),
    ],
)
def test_grammar_errors_refuse_the_declaration(kwargs, rule):
    # Arrange
    declaration = dict(kwargs)
    # Act
    refused = _refusal(**declaration)
    # Assert
    assert refused == rule


def test_every_error_and_warning_rule_is_registered():
    # Arrange
    ids = {"API-R007", "API-R008", "API-R009", "API-V006", "API-F006"}
    # Act
    missing = ids - set(RULES)
    # Assert
    assert (missing, set(WARNING_RULES) <= set(RULES)) == (set(), True)


def test_a_known_short_product_name_is_not_warned():
    # Arrange
    ops = [_op(package=name) for name in sorted(KNOWN_PACKAGES)]
    # Act
    found = _warned(*ops)
    # Assert
    assert found == []


def test_an_unknown_package_name_is_a_warning():
    # Arrange
    op = _op(package="sdk")
    # Act
    found = _warned(op)
    # Assert
    assert found == [("API-R008", "sdk.notes.get")]


@pytest.mark.parametrize(
    "resource",
    ["statuses", "bootstrap-cis", "info-pages", "news", "corpus-entries-status"],
)
def test_a_resource_that_does_not_read_as_a_plural_word_is_warned(resource):
    # Arrange
    op = _op(resource=resource)
    # Act
    rules = {rule for rule, _oid in _warned(op)}
    # Assert
    assert rules == ({"API-R009"} if resource != "statuses" else set())


def test_an_abbreviation_warning_names_the_whole_word():
    # Arrange
    op = _op(resource="bootstrap-cis", verb="list", paginated=True)
    # Act
    messages = [m for _r, _o, m in grammar_warnings([op])]
    # Assert
    assert any("confidence-intervals" in m for m in messages)


@pytest.mark.parametrize(
    "verb, warned",
    [
        ("validate", False),
        ("export", False),
        ("verify", True),
        ("rotate", True),
        ("read-metadata", True),
    ],
)
def test_an_action_is_one_catalogue_verb(verb, warned):
    # Arrange
    op = _op(verb=verb, item=True)
    # Act
    rules = {rule for rule, _oid in _warned(op)}
    # Assert
    assert ("API-V006" in rules) == warned


@pytest.mark.parametrize(
    "name, canonical",
    [
        ("project_id", "project"),
        ("uuid", "id"),
        ("created", "created_at"),
        ("modified_at", "updated_at"),
        ("offset", "cursor"),
        ("page_size", "limit"),
        ("query", "q"),
        ("finished_time", "finished_at"),
    ],
)
def test_a_common_field_under_another_name_is_warned(name, canonical):
    # Arrange
    op = _op(verb="list", paginated=True, params=(ApiField(name, "string", False),))
    # Act
    messages = [m for r, _o, m in grammar_warnings([op]) if r == "API-F006"]
    # Assert
    assert (len(messages), f"'{canonical}'" in messages[0]) == (1, True)


def test_declared_response_fields_are_checked_too():
    # Arrange
    schema = ApiSchema("Note", (ApiField("id"), ApiField("created_on")))
    op = _op(response=schema)
    # Act
    found = _warned(op)
    # Assert
    assert found == [("API-F006", "writer.notes.get")]


def test_shared_field_names_are_not_warned():
    # Arrange
    schema = ApiSchema(
        "Note",
        (ApiField("id"), ApiField("created_at"), ApiField("updated_at")),
    )
    op = _op(verb="list", paginated=True, project_scoped=True, response=schema)
    # Act
    found = _warned(op)
    # Assert
    assert found == []


def test_the_catalogue_states_the_grammar():
    # Arrange
    plugin = build_plugin(
        "writer",
        "Writer",
        "1",
        [_op(), _op(verb="export", item=True)],
    )
    # Act
    grammar = build_catalog([("scitex-writer", plugin)])["grammar"]
    # Assert
    assert (
        grammar["url"],
        "writer" in grammar["packages"],
        grammar["actions_in_use"],
        grammar["fields"]["created_at"] != "",
    ) == (
        "/api/v1/<package>/<resource>[/{<resource>_id}][/<action>]",
        True,
        ["export"],
        True,
    )
