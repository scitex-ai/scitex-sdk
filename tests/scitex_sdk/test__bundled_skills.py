"""Bundled-resource names agree with the real existing CLI and MCP surfaces."""

import json

import pytest
from click.testing import CliRunner

from scitex_sdk import list_bundled_skills


# A hang guard for a fresh child interpreter or shell, not a speed limit:
# starting one on a loaded shared runner can take well over 10 s.
CHILD_DEADLINE_SECONDS = 300


@pytest.mark.parametrize("component", ["app", "ui"])
def test_bundled_names_match_existing_cli_list(component):
    # Arrange
    from scitex_sdk.cli import main

    expected = list_bundled_skills()["scitex-" + component]
    # Act
    result = CliRunner().invoke(main, [component, "dev", "skills", "list", "--json"])
    observed = sorted(row["name"] for row in json.loads(result.output))
    # Assert
    assert (result.exit_code, observed) == (0, expected)


@pytest.mark.parametrize("component", ["app", "ui"])
def test_bundled_names_match_existing_mcp_list(component):
    # Arrange
    import importlib

    module = importlib.import_module("scitex_sdk." + component + "._mcp.server")
    tool = getattr(module, component + "_skills_list")
    expected = list_bundled_skills()["scitex-" + component]
    # Act
    result = json.loads(tool())
    # Assert
    assert (result["success"], result["skills"]) == (True, expected)


def test_public_helper_reads_no_user_state_or_optional_framework(tmp_path):
    # Arrange
    import os
    import subprocess
    import sys

    home = tmp_path / "user-state"
    home.mkdir()
    environment = dict(
        os.environ,
        HOME=str(home),
        SCITEX_DIR=str(home / ".scitex"),
        XDG_CACHE_HOME=str(home / ".cache"),
        PYTHONDONTWRITEBYTECODE="1",
    )
    program = (
        "import json,sys;from scitex_sdk import list_bundled_skills;"
        "import scitex_sdk._web._api,scitex_sdk._web._views;"
        'print(json.dumps({"namespaces":sorted(list_bundled_skills()),'
        '"optional_loaded":any(n.startswith(("django","fastmcp")) for n in sys.modules)}))'
    )
    # Act
    result = subprocess.run(
        [sys.executable, "-I", "-c", program],
        env=environment,
        text=True,
        capture_output=True,
        timeout=CHILD_DEADLINE_SECONDS,
        check=True,
    )
    observed = json.loads(result.stdout)
    # Assert
    assert (observed, list(home.rglob("*"))) == (
        {
            "namespaces": ["scitex-app", "scitex-sdk", "scitex-ui"],
            "optional_loaded": False,
        },
        [],
    )


def test_bundled_sdk_names_match_existing_root_cli_catalog():
    # Arrange
    from scitex_sdk.cli import main

    expected = list_bundled_skills()["scitex-sdk"]
    # Act
    result = CliRunner().invoke(main, ["skills", "list", "--json"])
    rows = json.loads(result.output)["scitex-sdk"]
    observed = sorted(
        row["rel_path"][:-3] for row in rows if row["rel_path"] != "SKILL.md"
    )
    # Assert
    assert (result.exit_code, observed) == (0, expected)


def _skill_tool(component):
    import importlib

    module = importlib.import_module("scitex_sdk." + component + "._mcp.server")
    return getattr(module, component + "_skills_get")


@pytest.mark.parametrize("component", ["app", "ui"])
def test_mcp_reads_every_listed_page(component):
    # Arrange
    tool = _skill_tool(component)
    names = list_bundled_skills()["scitex-" + component] + ["SKILL"]
    # Act
    failed = [name for name in names if not json.loads(tool(name))["success"]]
    # Assert
    assert failed == []


@pytest.mark.parametrize("component", ["app", "ui"])
@pytest.mark.parametrize("absolute", [True, False])
def test_mcp_reads_only_listed_pages(component, absolute, tmp_path):
    # Arrange
    page = tmp_path / "notes.md"
    page.write_text("not a skill page")
    name = str(page.with_suffix(""))
    if not absolute:
        name = "../" * 40 + name.lstrip("/")
    # Act
    answer = json.loads(_skill_tool(component)(name))
    # Assert
    assert answer["success"] is False
