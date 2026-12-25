"""An app fresh from the maker passes the check, whichever of its folders is given."""

from __future__ import annotations

import json
import shutil

import pytest

from scitex_sdk.app.appmaker import init_app, validate_with_warnings
from scitex_sdk.app.appmaker._validate import package_dir, project_dir
from scitex_sdk.app.appmaker._validate._frame import APP_SHELL
from scitex_sdk.app.validator import AppValidator

NAME = "fresh_app"


def _nested(tmp_path, frontend_type="html"):
    """As ``scitex-sdk app init`` writes it: the package lies in the project."""
    project = tmp_path / "fresh-app"
    init_app(project, NAME, frontend_type=frontend_type)
    return project


def _flat(tmp_path):
    """The older layout: one folder with everything."""
    project = _nested(tmp_path)
    flat = tmp_path / NAME
    shutil.copytree(project / NAME, flat)
    for name in ("LICENSE", "README.md", "pyproject.toml"):
        shutil.copy(project / name, flat / name)
    shutil.rmtree(project)
    return flat


@pytest.mark.parametrize("frontend_type", ["html", "react"])
@pytest.mark.parametrize("inside", ["", NAME])
def test_a_fresh_app_passes_the_check(tmp_path, frontend_type, inside):
    # Arrange
    folder = _nested(tmp_path, frontend_type) / inside
    # Act
    errors, _warnings = validate_with_warnings(folder)
    # Assert
    assert errors == []


def test_a_fresh_app_in_one_folder_passes_the_check(tmp_path):
    # Arrange
    folder = _flat(tmp_path)
    # Act
    errors, _warnings = validate_with_warnings(folder)
    # Assert
    assert errors == []


@pytest.mark.parametrize("inside", ["", NAME])
def test_a_fresh_app_passes_the_other_validator(tmp_path, inside):
    # Arrange
    folder = _nested(tmp_path) / inside
    # Act
    result = AppValidator(folder).validate()
    # Assert
    assert (result.errors, result.warnings) == ([], [])


@pytest.mark.parametrize(
    ("missing", "word"),
    [
        (f"{NAME}/views.py", "views.py"),
        (f"{NAME}/urls.py", "urls.py"),
        (f"{NAME}/apps.py", "apps.py"),
        ("LICENSE", "LICENSE"),
        ("README.md", "README.md"),
        (f"{NAME}/templates/{NAME}/index_partial.html", "index_partial.html"),
        (f"{NAME}/.agents/agents.json", ".agents/agents.json"),
        (f"{NAME}/manifest.json", "manifest.json"),
    ],
)
@pytest.mark.parametrize("inside", ["", NAME])
def test_a_missing_file_is_still_reported(tmp_path, missing, word, inside):
    # Arrange
    project = _nested(tmp_path)
    (project / missing).unlink()
    # Act
    errors, _warnings = validate_with_warnings(project / inside)
    # Assert
    assert any(word in error for error in errors)


def test_a_forbidden_call_beside_the_package_is_still_found(tmp_path):
    # Arrange
    project = _nested(tmp_path)
    (project / "setup.py").write_text("import os\nos.system('true')\n")
    # Act
    errors, _warnings = validate_with_warnings(project)
    # Assert
    assert any("setup.py" in error for error in errors)


def test_a_page_with_another_base_is_reported(tmp_path):
    # Arrange
    project = _nested(tmp_path)
    page = project / NAME / "templates" / NAME / "index.html"
    page.write_text(page.read_text().replace(APP_SHELL, "somebody/else.html"))
    # Act
    errors, _warnings = validate_with_warnings(project)
    # Assert
    assert any(APP_SHELL in error for error in errors)


def test_a_page_without_the_content_block_is_reported(tmp_path):
    # Arrange
    project = _nested(tmp_path)
    page = project / NAME / "templates" / NAME / "index.html"
    page.write_text(page.read_text().replace("scitex_app_content", "something"))
    # Act
    errors, _warnings = validate_with_warnings(project)
    # Assert
    assert any("block scitex_app_content" in error for error in errors)


def _two(tmp_path, *names):
    project = tmp_path / "my-app"
    for name in names:
        (project / name).mkdir(parents=True)
        (project / name / "manifest.json").write_text(json.dumps({"name": name}))
    return project


def test_of_two_packages_the_one_named_like_the_project_is_taken(tmp_path):
    # Arrange
    project = _two(tmp_path, "another", "my_app")
    # Act
    package = package_dir(project)
    # Assert
    assert package == project / "my_app"


def test_between_two_other_packages_nothing_is_guessed(tmp_path):
    # Arrange
    project = _two(tmp_path, "another", "third")
    # Act
    package = package_dir(project)
    # Assert
    assert package == project


def test_a_manifest_in_the_given_folder_comes_first(tmp_path):
    # Arrange
    project = _two(tmp_path, "my_app")
    (project / "manifest.json").write_text("{}")
    # Act
    package = package_dir(project)
    # Assert
    assert package == project


def test_a_folder_above_without_a_project_file_is_not_used(tmp_path):
    # Arrange
    package = _two(tmp_path, "my_app") / "my_app"
    # Act
    project = project_dir(package)
    # Assert
    assert project == package
