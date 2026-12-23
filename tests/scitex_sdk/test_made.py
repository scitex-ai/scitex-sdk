"""What an app declares it made: the paths allowed, and the way to a host."""

from __future__ import annotations

import dataclasses
import json

import pytest

from scitex_sdk.app.api_enable import restrict
from scitex_sdk.app.api_mount import (
    AdmissionDenied,
    dump_inert_descriptor,
    parse_inert_descriptor,
)
from scitex_sdk.app.api_ops import ApiOperation, build_plugin
from scitex_sdk.app.api_plugin import ApiPluginContractError
from scitex_sdk.made import Made


def only_copy(project_root, path):
    """A run that holds the only copy of a form stays."""
    return (
        "It holds the only copy." if (project_root / path / "forms").is_dir() else None
    )


MADE = (
    Made(".scitex/lab/articles", "Articles", edited=True),
    Made(".scitex/lab/runs/*", "Runs", keep=only_copy),
    Made(".scitex/lab/published", "Published articles", published=True),
)


def _operation(verb="summary"):
    return ApiOperation(
        "lab", "forms", verb, "lab.ops:forms", summary="Count the forms.", item=False
    )


def _plugin(**kwargs):
    return build_plugin(
        "lab", "Lab", "1", [_operation(), _operation("count")], **kwargs
    )


@pytest.mark.parametrize(
    "path",
    [
        "", " ", "/", "/etc", ".", "..", "a/..", "../a", "a/./b", "./a", "a//b", "**", "a/**", "a/**/b", "a/run-*",
        "a/?", "a/[x]", "a\\b", "a\nb", ".git", ".git/hooks", ".GIT/x", "sub/.git", ".scitex", ".scitex/", ".Scitex",
        ".scitex/*", "*", None, 5,
    ],
)  # fmt: skip
def test_a_path_that_could_reach_too_far_is_refused(path):
    # Arrange
    make = Made
    # Act
    # Assert
    with pytest.raises(ValueError, match="made"):
        make(path, "Things")


@pytest.mark.parametrize(
    "path, kept",
    [
        ("out", "out"),
        ("out/", "out"),
        (".scitex/lab/runs/*", ".scitex/lab/runs/*"),
        ("*/out", "*/out"),
        ("報告/第1号", "報告/第1号"),
    ],
)
def test_a_path_inside_the_project_is_taken(path, kept):
    # Arrange
    make = Made
    # Act
    made = make(path, " Things ")
    # Assert
    assert (made.path, made.label, made.edited, made.published, made.keep) == (
        kept,
        "Things",
        False,
        False,
        None,
    )


@pytest.mark.parametrize(
    "wrong",
    [
        {"label": " "},
        {"label": 3},
        {"edited": "yes"},
        {"published": 1},
        {"keep": "not a name"},
        {"keep": 4},
    ],
)
def test_a_wrong_word_in_a_declaration_is_refused(wrong):
    # Arrange
    words = {"path": "out", "label": "Things", **wrong}
    # Act
    # Assert
    with pytest.raises(ValueError, match="out"):
        Made(**words)


def test_an_app_declares_what_it_made_beside_its_operations():
    # Arrange
    without = _plugin()
    # Act
    plugin = _plugin(made=list(MADE))
    # Assert
    assert (plugin.made, without.made) == (MADE, ())


def test_something_else_than_a_declaration_is_refused():
    # Arrange
    made = ["out"]
    # Act
    # Assert
    with pytest.raises(ApiPluginContractError, match="made of api plugin 'lab'"):
        _plugin(made=made)


def test_a_host_that_enables_one_operation_still_sees_everything_made():
    # Arrange
    plugin = _plugin(made=MADE)
    # Act
    served = restrict("lab", plugin, ("lab.forms.count",))
    # Assert
    assert (len(served.routes), served.made) == (1, MADE)


def test_the_installed_declaration_names_the_function_it_cannot_carry():
    # Arrange
    text = dump_inert_descriptor(_plugin(made=MADE))
    # Act
    read_back = parse_inert_descriptor(text)
    # Assert
    named = dataclasses.replace(MADE[1], keep=f"{__name__}:only_copy")
    assert (
        tuple(read_back.made) == (MADE[0], named, MADE[2])
        and dump_inert_descriptor(read_back) == text
    )


def test_an_app_without_it_has_the_same_installed_declaration_as_before():
    # Arrange
    plugin = _plugin()
    # Act
    data = json.loads(dump_inert_descriptor(plugin))
    # Assert
    assert sorted(data) == ["api_version", "contract", "id", "oauth", "routes", "title"]


def test_an_installed_declaration_with_a_bad_path_is_refused():
    # Arrange
    text = dump_inert_descriptor(_plugin(made=MADE)).replace(
        ".scitex/lab/articles", "../other"
    )
    # Act
    # Assert
    with pytest.raises(AdmissionDenied, match="Made"):
        parse_inert_descriptor(text)
