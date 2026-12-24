"""The page a Hub shows for a private app: values only, nothing to run there."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from scitex_sdk.app.appmaker import init_app

NAME = "probe_app"


@pytest.fixture(params=["html", "react"])
def app(tmp_path: Path, request) -> Path:
    init_app(
        tmp_path,
        NAME,
        label="Probe <b>",
        description='Says "hello" & \'bye\'',
        frontend_type=request.param,
    )
    return tmp_path / NAME


@pytest.fixture
def page(app: Path) -> str:
    return (app / "templates" / NAME / "frame.html").read_text(encoding="utf-8")


def _values(app: Path) -> dict:
    """What the context builder returns in a Python that has no Django."""
    code = (
        "import importlib.util as u, json, sys\n"
        "sys.modules['django'] = None\n"
        "s = u.spec_from_file_location('v', sys.argv[1])\n"
        "m = u.module_from_spec(s); s.loader.exec_module(m)\n"
        f"print(json.dumps(m.build_{NAME}_context(None)))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code, str(app / "views.py")],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def test_the_page_has_no_template_tags(page: str) -> None:
    # Arrange
    tag = "{%"
    # Act
    found = tag in page
    # Assert
    assert not found


def test_the_page_loads_nothing_from_elsewhere(page: str) -> None:
    # Arrange
    pattern = r"""(?:src|href)\s*=|url\(|@import|fetch\("""
    # Act
    found = re.findall(pattern, page)
    # Assert
    assert found == []


def test_the_label_is_text_in_the_page(page: str) -> None:
    # Arrange
    raw = "Probe <b>"
    # Act
    title = re.search(r"<title>(.*?)</title>", page)[1]
    # Assert
    assert (raw in page, title) == (False, "Probe &lt;b&gt;")


def test_the_program_gives_every_value_of_the_page_without_django(
    app: Path, page: str
) -> None:
    # Arrange
    names = set(re.findall(r"\{\{ (\w+) \}\}", page))
    # Act
    values = _values(app)
    # Assert
    assert names and names <= set(values)


def test_a_description_with_quotation_marks_arrives_unchanged(app: Path) -> None:
    # Arrange
    said = 'Says "hello" & \'bye\''
    # Act
    values = _values(app)
    # Assert
    assert values["app_description"] == said


def test_the_agent_is_told_which_page_the_hub_shows(app: Path) -> None:
    # Arrange
    guide = (app.parent / "AGENTS.md").read_text(encoding="utf-8")
    # Act
    told = f"templates/{NAME}/frame.html" in guide and "{{ name }}" in guide
    # Assert
    assert told
