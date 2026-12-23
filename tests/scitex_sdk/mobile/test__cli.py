"""Tests for `scitex-sdk mobile create`, through the real command tree."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("click")
from click.testing import CliRunner

from scitex_sdk.cli import main

FLAGS = [
    "--name",
    "Demo",
    "--url",
    "https://example.org/",
    "--app-id",
    "org.example.demo",
]


@pytest.fixture
def create(tmp_path):
    def run(*args, before=()):
        return CliRunner().invoke(
            main, [*before, "mobile", "create", str(tmp_path / "phone"), *args]
        )

    return run


def test_create_succeeds_with_flags_alone(create):
    # Arrange
    # Act
    result = create(*FLAGS)
    # Assert
    assert result.exit_code == 0


def test_second_run_into_the_same_folder_fails(create):
    # Arrange
    create(*FLAGS)
    # Act
    result = create(*FLAGS)
    # Assert
    assert "not an empty folder" in result.output


def test_missing_address_fails_with_its_name(create):
    # Arrange
    # Act
    result = create("--name", "Demo", "--app-id", "org.example.demo")
    # Assert
    assert (result.exit_code, "url must be" in result.output) == (1, True)


def test_json_names_the_address(create):
    # Arrange
    # Act
    result = create(*FLAGS, "--json")
    # Assert
    assert json.loads(result.output)["url"] == "https://example.org/"


def test_root_json_flag_is_honoured(create):
    # Arrange
    # Act
    result = create(*FLAGS, before=["--json"])
    # Assert
    assert json.loads(result.output)["written"] is True


def test_dry_run_writes_nothing(create, tmp_path):
    # Arrange
    # Act
    create(*FLAGS, "--dry-run")
    # Assert
    assert list(tmp_path.iterdir()) == []


def test_permission_flag_carries_its_reason(create, tmp_path):
    # Arrange
    # Act
    create(*FLAGS, "--permission", "camera=To scan a label.")
    # Assert
    assert "To scan a label." in (tmp_path / "phone/ios/Info.plist").read_text()


def test_permission_without_reason_fails(create):
    # Arrange
    # Act
    result = create(*FLAGS, "--permission", "camera")
    # Assert
    assert "needs a reason" in result.output


@pytest.mark.parametrize("flag", ["-y", "--yes"])
def test_create_takes_yes(create, flag):
    # Arrange
    # Act
    result = create(*FLAGS, flag)
    # Assert
    assert result.exit_code == 0


def test_yes_does_not_write_into_a_folder_with_files(create):
    # Arrange
    create(*FLAGS)
    # Act
    result = create(*FLAGS, "--yes")
    # Assert
    assert result.exit_code != 0
