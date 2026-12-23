"""What people type about an app comes back unchanged from every generated file."""

import ast
import json
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.template import Context, Template

from scitex_sdk.app.appmaker import init_app
from scitex_sdk.app.appmaker._scaffold import app_files

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

ESBUILD = Path(__file__).parents[4] / "node_modules/.bin/esbuild"
NAME = "typed_app"
TEXTS = {
    "quotes": "It's a \"plot\" 'tool'",
    "triple quotes": 'a """ b \'\'\' c"""',
    "ends with a quote": 'say "hi"',
    "backslash": "C:\\new\\table \\",
    "lines": "first\nsecond\r\nthird\ttab",
    "braces": "{name} {{ settings.SECRET_KEY }} {0}",
    "template tags": "{% load nothing %}{# note #}{% endblock %}",
    "markup": "<b title='x'>R&D</b> */ <!-- --> {`x`}",
    "controls": "bell\x07 delete\x7f line\u2028end",
    "Japanese": "解析アプリ №1",
    "digits first": "3D viewer",
}
every_text = pytest.mark.parametrize("text", TEXTS.values(), ids=TEXTS)


@pytest.fixture(params=["html", "react"])
def files(request, text):
    return app_files(
        NAME,
        label=text,
        icon=text,
        description=text,
        license_id="AGPL-3.0",
        frontend_type=request.param,
    )


def strings(source: str) -> set:
    return {
        node.value
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }


@every_text
def test_every_python_file_parses(files, text):
    # Arrange
    sources = {name: body for name, body in files.items() if name.endswith(".py")}
    # Act
    parsed = [compile(body, name, "exec") for name, body in sources.items()]
    # Assert
    assert len(parsed) == 7


@every_text
@pytest.mark.parametrize("name", ["apps.py", "views.py", "tests.py", "skill.py"])
def test_python_keeps_the_text(files, text, name):
    # Arrange
    source = files[f"{NAME}/{name}"]
    # Act
    found = strings(source)
    # Assert
    assert text in found


@every_text
def test_python_holds_nothing_but_the_text(files, text):
    """The same statements as for a plain label: the text added none."""
    # Arrange
    plain = app_files(NAME, label="Plain", description="Plain")

    def shape(source):
        return [type(node).__name__ for node in ast.walk(ast.parse(source))]

    # Act
    same = [
        name
        for name, body in plain.items()
        if name.endswith(".py")
        and not name.endswith("skill.py")
        and shape(body) == shape(files[name])
    ]
    # Assert
    assert len(same) == 6


@every_text
def test_the_project_file_keeps_the_text_on_one_line(files, text):
    # Arrange
    source = files["pyproject.toml"]
    # Act
    project = tomllib.loads(source)["project"]
    # Assert
    assert project["description"] == " ".join(text.split())


@every_text
def test_the_entry_point_names_the_generated_class(files, text):
    # Arrange
    project = tomllib.loads(files["pyproject.toml"])["project"]
    tree = ast.parse(files[f"{NAME}/apps.py"])
    # Act
    classes = [node.name for node in tree.body if isinstance(node, ast.ClassDef)]
    # Assert
    assert project["entry-points"]["scitex.apps"][NAME] == f"{NAME}.apps:{classes[0]}"


@every_text
def test_the_manifest_keeps_the_text(files, text):
    # Arrange
    source = files[f"{NAME}/manifest.json"]
    # Act
    manifest = json.loads(source)
    # Assert
    assert (manifest["label"], manifest["description"]) == (text, text)


class Elements(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.found = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        self.found.append((tag, dict(attrs)))


def rendered(files):
    source = files[f"{NAME}/templates/{NAME}/index_partial.html"]
    page = Template(source).render(Context({"current_project": None}))
    return Elements(page).found


@every_text
def test_the_page_shows_the_text(files, text):
    # Arrange
    elements = rendered(files)
    # Act
    titles = [
        attrs["data-app-title"] for _, attrs in elements if "data-app-title" in attrs
    ]
    # Assert
    assert titles == [text]


@every_text
def test_the_page_has_only_its_own_elements(files, text):
    # Arrange
    react = f"{NAME}/frontend/package.json" in files
    plain = app_files(NAME, label="Plain", frontend_type="react" if react else "html")
    # Act
    pairs = [
        [(tag, sorted(attrs)) for tag, attrs in rendered(one)] for one in (files, plain)
    ]
    # Assert
    assert pairs[0] == pairs[1]


@every_text
def test_a_comment_ends_where_it_should(files, text):
    # Arrange
    css = files[f"{NAME}/static/{NAME}/css/{NAME}.css"]
    # Act
    first, rest = css.split("*/", 1)
    # Assert
    assert ("Styles for" in first, rest.lstrip().startswith(f".{NAME}-container")) == (
        True,
        True,
    )


@pytest.mark.parametrize(
    "name", ["../x_app", "a/b_app", 'a"_app', "a b_app", "", "-x_app", "解析_app"]
)
def test_a_name_that_is_no_file_name_is_refused(tmp_path, name):
    # Arrange
    target = tmp_path / "new"
    # Act
    refusal = pytest.raises(ValueError)
    # Assert
    with refusal:
        init_app(target, name)


def test_half_a_character_does_not_stop_the_builder(tmp_path):
    # Arrange
    label = "half \ud800 character"
    # Act
    created = init_app(tmp_path, NAME, label=label, description=label)
    # Assert
    assert f"{NAME}/views.py" in created


@pytest.mark.skipif(not ESBUILD.exists(), reason="needs npm ci")
@every_text
def test_the_react_page_parses(text, tmp_path):
    # Arrange
    files = app_files(NAME, label=text, icon=text, frontend_type="react")
    source = tmp_path / "App.tsx"
    source.write_text(files[f"{NAME}/frontend/src/App.tsx"], encoding="utf-8")
    # Act
    done = subprocess.run([ESBUILD, source], capture_output=True, text=True, timeout=60)
    # Assert
    assert (done.returncode, done.stderr) == (0, "")
