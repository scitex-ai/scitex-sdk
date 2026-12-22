"""A field's label: its short name for people, wherever the field is described."""

import dataclasses

import pytest

from scitex_sdk.app.api_mcp import _property
from scitex_sdk.app.api_mount import dump_inert_descriptor, parse_inert_descriptor
from scitex_sdk.app.api_plugin import ApiField, ApiPluginContractError, ApiSchema
from scitex_sdk.app.api_plugin._openapi import _schema_fragment
from tests._api_ops_leaf import PLUGIN

ISSUE = ApiField("issue", "string", True, "The issue, as 2027-01", label=" 号 ")
PLAIN = ApiField("issue", "string", True, "The issue, as 2027-01")


@pytest.mark.parametrize("field, title", [(ISSUE, "号"), (PLAIN, None)])
def test_an_mcp_tool_names_it_as_the_title(field, title):
    # Arrange
    declared = field
    # Act
    prop = _property(declared)
    # Assert
    assert prop.get("title") == title


@pytest.mark.parametrize("field, title", [(ISSUE, "号"), (PLAIN, None)])
def test_openapi_names_it_as_the_title(field, title):
    # Arrange
    schema = ApiSchema("Publish", (field,))
    # Act
    prop = _schema_fragment(schema)["properties"]["issue"]
    # Assert
    assert prop.get("title") == title


def test_a_label_is_text():
    # Arrange
    wrong = 5
    # Act
    # Assert
    with pytest.raises(ApiPluginContractError):
        ApiField("issue", label=wrong)


def test_a_plugin_without_labels_is_written_as_before():
    # Arrange
    plugin = PLUGIN
    # Act
    text = dump_inert_descriptor(plugin)
    # Assert: an older SDK refuses keys it does not know.
    assert '"label"' not in text


def test_a_label_is_read_back():
    # Arrange
    route = next(r for r in PLUGIN.routes if r.request is not None)
    schema = dataclasses.replace(route.request, fields=(ISSUE,))
    routes = [
        dataclasses.replace(r, request=schema) if r is route else r
        for r in PLUGIN.routes
    ]
    # Act
    reread = parse_inert_descriptor(
        dump_inert_descriptor(dataclasses.replace(PLUGIN, routes=tuple(routes)))
    )
    # Assert
    labels = {
        f.label for r in reread.routes if r.request for f in r.request.fields
    }
    assert "号" in labels
