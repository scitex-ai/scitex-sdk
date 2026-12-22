"""An app's page waits for no other server, and its icons are in the package."""

import re
from pathlib import Path

import scitex_sdk.ui

UI = Path(scitex_sdk.ui.__file__).parent
ICONS = UI / "static/scitex_sdk/ui/vendor/font-awesome/css/all.min.css"
_OUTSIDE = re.compile(
    r"<(?:link|script)\b[^>]*(?:href|src)=[\"'](?:https?:)?//[^>]*>", re.S
)
_COMMENTS = re.compile(
    r"<!--.*?-->|\{#.*?#\}|\{% comment %\}.*?\{% endcomment %\}", re.S
)


def test_no_shell_template_loads_from_another_server():
    # Arrange
    templates = sorted((UI / "templates").rglob("*.html"))
    # Act
    outside = {
        page.name: found
        for page in templates
        if (found := _OUTSIDE.findall(_COMMENTS.sub("", page.read_text("utf-8"))))
    }
    # Assert
    assert (bool(templates), outside) == (True, {})


def test_every_icon_font_the_stylesheet_names_is_in_the_package():
    # Arrange
    named = set(re.findall(r"url\(([^)]+)\)", ICONS.read_text("utf-8")))
    # Act
    missing = sorted(n for n in named if not (ICONS.parent / n).is_file())
    # Assert
    assert (bool(named), missing) == (True, [])
