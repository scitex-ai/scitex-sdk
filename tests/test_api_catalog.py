"""The API catalogue: entries, examples and the page association rule."""

from __future__ import annotations

import json
import shlex

import pytest

from scitex_sdk.app.api_catalog import (
    CATALOG_SCHEMA,
    INTERFACES,
    build_catalog,
    declared_operations,
    entries_by_id,
    normalize_actions,
    page_operations,
)
from scitex_sdk.app.api_ops import operations

from ._api_ops_leaf import PLUGIN


@pytest.fixture()
def catalog():
    return build_catalog([("scitex-notes", PLUGIN)], base_url="https://example.org")


@pytest.fixture()
def index(catalog):
    return entries_by_id(catalog)


def test_catalog_names_its_schema_major(catalog):
    # Arrange
    expected = CATALOG_SCHEMA
    # Act
    schema = catalog["schema"]
    # Assert
    assert schema == expected


def test_catalog_lists_every_operation_once_in_declaration_order(catalog):
    # Arrange
    expected = [op.operation_id for op in operations(PLUGIN)]
    # Act
    ids = [e["operation_id"] for e in catalog["packages"][0]["operations"]]
    # Assert
    assert ids == expected


def test_catalog_package_carries_its_distribution(catalog):
    # Arrange
    package = catalog["packages"][0]
    # Act
    pair = (package["package"], package["distribution"])
    # Assert
    assert pair == ("notes", "scitex-notes")


def test_entry_method_path_tool_and_scope_are_read_from_the_operation(index):
    # Arrange
    ops = operations(PLUGIN)
    # Act
    pairs = [
        (
            (e["method"], e["path"], e["mcp_tool"], e["auth"]["scope"]),
            (op.method, op.url, op.mcp_name, op.scope),
        )
        for op in ops
        for e in [index[op.operation_id]]
    ]
    # Assert
    assert all(got == want for got, want in pairs)


def test_entry_examples_cover_every_interface(index):
    # Arrange
    expected = set(INTERFACES)
    # Act
    found = [set(e["examples"]) for e in index.values()]
    # Assert
    assert all(keys == expected for keys in found)


def test_entry_params_add_project_before_declared_body_fields(index):
    # Arrange
    entry = index["notes.notes.create"]
    # Act
    rows = [(p["name"], p["in"]) for p in entry["params"]]
    # Assert
    assert rows == [("project", "body"), ("title", "body")]


def test_entry_params_start_with_the_path_id_of_an_item_operation(index):
    # Arrange
    entry = index["notes.notes.get"]
    # Act
    first = entry["params"][0]
    # Assert
    assert first == {
        "name": "note_id",
        "in": "path",
        "type": "string",
        "required": True,
        "description": "Id of the note",
    }


def test_write_curl_example_sends_an_idempotency_key(index):
    # Arrange
    curl = index["notes.notes.create"]["examples"]["curl"]
    # Act
    has_key = "Idempotency-Key: $(uuidgen)" in curl
    # Assert
    assert has_key


def test_read_curl_example_sends_no_idempotency_key(index):
    # Arrange
    curl = index["notes.notes.list"]["examples"]["curl"]
    # Act
    has_key = "Idempotency-Key" in curl
    # Assert
    assert not has_key


def test_write_curl_example_posts_required_inputs_as_json(index):
    # Arrange
    curl = index["notes.notes.create"]["examples"]["curl"]
    # Act
    body = json.loads(curl.split("-d '", 1)[1].rstrip("'"))
    # Assert
    assert body == {"project": "owner/slug", "title": "<title>"}


def test_item_action_curl_example_fills_the_path_id(index):
    # Arrange
    curl = index["notes.notes.archive"]["examples"]["curl"]
    # Act
    found = "/api/v1/notes/notes/<note_id>/archive" in curl
    # Assert
    assert found


def test_python_example_calls_the_operation_by_id(index):
    # Arrange
    python = index["notes.notes.create"]["examples"]["python"]
    # Act
    found = "api.call('notes.notes.create', project='owner/slug', title='<title>')"
    # Assert
    assert found in python


def test_mcp_example_names_the_derived_tool_and_arguments(index):
    # Arrange
    mcp = index["notes.notes.create"]["examples"]["mcp"]
    # Act
    call = json.loads(mcp)
    # Assert
    assert call == {
        "name": "notes_notes_create",
        "arguments": {"project": "owner/slug", "title": "<title>"},
    }


def test_cli_example_is_a_valid_shell_command_for_the_sdk_cli(index):
    # Arrange
    cli = index["notes.notes.create"]["examples"]["cli"]
    # Act
    words = shlex.split(cli)
    # Assert
    assert words[:4] == ["scitex-sdk", "api", "call", "notes.notes.create"]


def test_cli_example_names_a_non_default_host(index):
    # Arrange
    cli = index["notes.notes.list"]["examples"]["cli"]
    # Act
    words = shlex.split(cli)
    # Assert
    assert words[-2:] == ["--base-url", "https://example.org"]


def _with_hub(index):
    rows = dict(index)
    rows["hub.projects.list"] = {"operation_id": "hub.projects.list", "package": "hub"}
    return rows


def test_page_operations_put_declared_operations_first(index):
    # Arrange
    rows = _with_hub(index)
    # Act
    found = page_operations(rows, app="notes", declared=["hub.projects.list"])
    # Assert
    assert found[0]["operation_id"] == "hub.projects.list"


def test_page_operations_add_the_package_named_like_the_app(index):
    # Arrange
    rows = _with_hub(index)
    # Act
    found = page_operations(rows, app="notes", declared=["hub.projects.list"])
    # Assert
    assert {r["operation_id"] for r in found[1:]} == set(index)


def test_page_operations_skip_a_declared_operation_the_host_does_not_serve(index):
    # Arrange
    rows = _with_hub(index)
    # Act
    found = page_operations(rows, app="other", declared=["missing.things.get"])
    # Assert
    assert found == []


def test_page_operations_never_list_an_operation_twice(index):
    # Arrange
    declared = ["notes.notes.get", "notes.notes.get"]
    # Act
    found = page_operations(index, app="notes", declared=declared)
    # Assert
    assert len(found) == len(index)


def test_declared_operations_read_only_actions_with_an_operation():
    # Arrange
    actions = [
        {"id": "a", "title": "A", "operation": "notes.notes.list"},
        {"id": "b", "title": "B"},
    ]
    # Act
    found = declared_operations(actions)
    # Assert
    assert found == ["notes.notes.list"]


@pytest.mark.parametrize(
    "actions, fragment",
    [
        ({}, "must be a list"),
        ([{"id": "Bad", "title": "x"}], "kebab-case"),
        ([{"id": "a", "title": "x"}, {"id": "a", "title": "y"}], "repeats"),
        ([{"id": "a"}], "title"),
        ([{"id": "a", "title": "x", "operation": "notes.list"}], "operation id"),
        ([{"id": "a", "title": "x", "extra": 1}], "unknown key"),
        ([{"id": "a", "title": "x", "next": "b"}], "'next'"),
    ],
)
def test_normalize_actions_refuses_a_malformed_list(actions, fragment):
    # Arrange
    value = actions
    # Act
    call = lambda: normalize_actions(value)
    # Assert
    with pytest.raises(ValueError, match=fragment):
        call()


def _manifest(tmp_path, operation):
    manifest = {
        "name": "notes_app",
        "slug": "notes",
        "label": "Notes",
        "pip_package": "scitex-notes",
        "icon": "fa-note",
        "license": "MIT",
        "actions": [{"id": "list", "title": "List", "operation": operation}],
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    return tmp_path


def test_manifest_validator_refuses_a_malformed_action_operation(tmp_path):
    # Arrange
    from scitex_sdk.app.appmaker._validate._manifest import validate_manifest

    app_dir = _manifest(tmp_path, "bad")
    # Act
    errors = validate_manifest(app_dir)
    # Assert
    assert any("operation id" in e for e in errors)


def test_manifest_validator_accepts_a_well_formed_action(tmp_path):
    # Arrange
    from scitex_sdk.app.appmaker._validate._manifest import validate_manifest

    app_dir = _manifest(tmp_path, "notes.notes.list")
    # Act
    errors = validate_manifest(app_dir)
    # Assert
    assert not any("actions" in e for e in errors)


def test_api_docs_path_has_the_skills_shape():
    # Arrange
    from scitex_sdk.app.api_catalog import api_docs_path

    # Act
    paths = (
        api_docs_path("scitex-notes"),
        api_docs_path("scitex-notes", "notes.notes.get"),
    )
    # Assert
    assert paths == (
        "/docs/api/scitex-notes/",
        "/docs/api/scitex-notes/notes.notes.get/",
    )


def test_skill_docs_path_names_namespace_and_leaf():
    # Arrange
    from scitex_sdk.app.api_catalog import skill_docs_path

    # Act
    path = skill_docs_path("scitex-notes", "scitex-notes", "01_install")
    # Assert
    assert path == "/docs/skills/scitex-notes/scitex-notes/01_install/"


def test_entry_carries_its_docs_path(index):
    # Arrange
    entry = index["notes.notes.get"]
    # Act
    path = entry["docs_path"]
    # Assert
    assert path == "/docs/api/scitex-notes/notes.notes.get/"


def test_catalog_names_the_language_of_each_example(catalog):
    # Arrange
    expected = {"curl": "bash", "python": "python", "cli": "bash", "mcp": "json"}
    # Act
    languages = catalog["example_languages"]
    # Assert
    assert languages == expected


def test_unserved_operations_names_declared_ids_the_host_lacks(index):
    # Arrange
    from scitex_sdk.app.api_catalog import unserved_operations

    actions = [
        {"id": "a", "title": "A", "operation": "notes.notes.list"},
        {"id": "b", "title": "B", "operation": "gone.things.list"},
    ]
    # Act
    missing = unserved_operations(actions, index)
    # Assert
    assert missing == ["gone.things.list"]
