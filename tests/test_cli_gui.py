#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for `scitex-sdk gui` (Click CliRunner, no server started).

One assert per test. State isolation uses the documented env-var
channel (``state_path_env_var``), not mocks — the sanctioned path for
driving the real CLI without touching the developer's runtime state.
"""

from __future__ import annotations

import json
import os

import pytest

click = pytest.importorskip("click")
from click.testing import CliRunner

from scitex_sdk.app._gui_runtime import state_path_env_var, write_state
from scitex_sdk.cli import PACKAGE, main

STATE = state_path_env_var(PACKAGE)


@pytest.fixture
def runner():
    # Arrange
    return CliRunner()


@pytest.fixture
def isolated_state(tmp_path):
    # Arrange — real env-var swap (NM002-compliant), not monkeypatch.
    original = os.environ.get(STATE)
    os.environ[STATE] = str(tmp_path / "gui.json")
    try:
        yield tmp_path / "gui.json"
    finally:
        if original is None:
            os.environ.pop(STATE, None)
        else:
            os.environ[STATE] = original


def test_gui_help_exit_code_is_zero(runner):
    # Arrange
    # Act
    result = runner.invoke(main, ["gui", "--help"])
    # Assert
    assert result.exit_code == 0


def test_gui_help_lists_serve(runner):
    # Arrange
    # Act
    result = runner.invoke(main, ["gui", "--help"])
    # Assert
    assert "serve" in result.output


def test_gui_bare_requires_a_verb(runner):
    # Arrange
    # Act
    result = runner.invoke(main, ["gui"])
    # Assert
    assert result.exit_code == 2


def test_gui_serve_dry_run_names_the_port(runner):
    # Arrange
    # Act
    result = runner.invoke(main, ["gui", "serve", "--dry-run"])
    # Assert
    assert "31301" in result.output


def test_gui_serve_dry_run_json_shape(runner):
    # Arrange
    # Act
    result = runner.invoke(main, ["gui", "serve", "--dry-run", "--json"])
    # Assert
    assert json.loads(result.output)["would_serve"] is True


def test_gui_status_reports_not_running(runner, isolated_state):
    # Arrange
    isolated_state
    # Act
    result = runner.invoke(main, ["gui", "status"])
    # Assert
    assert "not running" in result.output


def test_gui_status_json_carries_running_flag(runner, isolated_state):
    # Arrange
    isolated_state
    # Act
    result = runner.invoke(main, ["gui", "status", "--json"])
    # Assert
    assert "running" in json.loads(result.output)


def test_gui_stop_reports_not_running(runner, isolated_state):
    # Arrange
    isolated_state
    # Act
    result = runner.invoke(main, ["gui", "stop"])
    # Assert
    assert "not running" in result.output


def test_gui_stop_dry_run_reports_not_running(runner, isolated_state):
    # Arrange
    isolated_state
    # Act
    result = runner.invoke(main, ["gui", "stop", "--dry-run"])
    # Assert
    assert "not running" in result.output


def test_gui_refuses_remote_bind(runner):
    # Arrange
    # Act
    result = runner.invoke(main, ["gui", "serve", "--host", "0.0.0.0"])
    # Assert
    assert result.exit_code != 0

# EOF


def test_gui_status_reads_the_isolated_state(runner, isolated_state):
    # Arrange
    write_state(os.getpid(), 31399, "::1", "/tmp", isolated_state)
    # Act
    result = runner.invoke(main, ["gui", "status", "--json"])
    # Assert
    assert json.loads(result.output)["url"] == "http://[::1]:31399"


@pytest.mark.parametrize("verb", ["serve", "open"])
def test_gui_dry_run_writes_an_ipv6_address_in_brackets(runner, verb):
    # Arrange
    command = ["gui", verb, "--host", "::1", "--dry-run"]
    # Act
    result = runner.invoke(main, command)
    # Assert
    assert "http://[::1]:31301" in result.output
