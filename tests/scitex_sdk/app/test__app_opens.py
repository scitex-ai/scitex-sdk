"""Tests for scitex_sdk/app/_app_opens.py (the manifest ``opens`` declaration)."""

from __future__ import annotations

import pytest

from scitex_sdk.app._app_opens import Opens, normalize_opens


def test_absent_declaration_opens_nothing():
    # Arrange
    # Act
    opens = normalize_opens(None)
    # Assert
    assert opens is None


def test_declaration_is_normalized():
    # Arrange
    raw = {
        "projects_with": ["./claims.json", "data/bundle/claims.json"],
        "file_extensions": [".pdf"],
        "file_param": "file",
    }
    # Act
    opens = normalize_opens(raw)
    # Assert
    assert opens == Opens(("claims.json", "data/bundle/claims.json"), (".pdf",), "file")


@pytest.mark.parametrize(
    "raw",
    [
        ["claims.json"],
        {"projects_with": ["claims.json"], "colour": "red"},
        {"projects_with": "claims.json"},
        {"projects_with": ["/etc/passwd"]},
        {"projects_with": ["../other/claims.json"]},
        {"projects_with": [""]},
        {"file_extensions": ["PDF"], "file_param": "file"},
        {"file_extensions": [".pdf"]},
        {"file_extensions": [".pdf"], "file_param": "File-Path"},
    ],
)
def test_malformed_declaration_fails_loud(raw):
    # Arrange
    # Act
    # Assert
    with pytest.raises(ValueError):
        normalize_opens(raw)


def test_project_with_a_marker_file_is_opened(tmp_path):
    # Arrange
    (tmp_path / "data" / "bundle").mkdir(parents=True)
    (tmp_path / "data" / "bundle" / "claims.json").write_text("{}")
    opens = normalize_opens(
        {"projects_with": ["claims.json", "data/bundle/claims.json"]}
    )
    # Act
    found = opens.opens_project(tmp_path)
    # Assert
    assert found is True


def test_project_without_a_marker_file_is_not_opened(tmp_path):
    # Arrange
    (tmp_path / "claims.json").mkdir()
    opens = normalize_opens({"projects_with": ["claims.json"]})
    # Act
    found = opens.opens_project(tmp_path)
    # Assert
    assert found is False


def test_marker_reached_through_a_link_does_not_count(tmp_path):
    # Arrange
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "claims.json").write_text("{}")
    project = tmp_path / "project"
    project.mkdir()
    (project / "data").symlink_to(elsewhere)
    opens = normalize_opens({"projects_with": ["data/claims.json"]})
    # Act
    found = opens.opens_project(project)
    # Assert
    assert found is False


def test_file_is_opened_by_its_extension_in_any_case():
    # Arrange
    opens = normalize_opens({"file_extensions": [".pdf"], "file_param": "file"})
    # Act
    found = [opens.opens_file("paper/Main.PDF"), opens.opens_file("notes.txt")]
    # Assert
    assert found == [True, False]
