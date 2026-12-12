"""Tests for scitex_sdk/app/appmaker/_validate/_app_header.py.

Every app page must mount the shared AppHeader with the project picker as
its top row. Fixtures are real template trees on disk; nothing is mocked.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scitex_sdk.app.appmaker._scaffold import init_app
from scitex_sdk.app.appmaker._validate import (
    find_app_dirs,
    scan_app_header,
    validate,
    validate_app_header,
)

SHELL = '{% extends "scitex_sdk/ui/standalone_shell.html" %}'
HEADER = (
    '<div data-stx-app-header data-app-title="Demo">'
    '{% scitex_project_picker scope="project" current=project.id %}</div>'
)


def _app(root: Path, pages: dict[str, str], **manifest) -> Path:
    data = {"name": "demo-app", "slug": "demo-app", "label": "Demo", **manifest}
    root.mkdir(parents=True, exist_ok=True)
    (root / "manifest.json").write_text(json.dumps(data), encoding="utf-8")
    for name, text in pages.items():
        path = root / "templates" / "demo_app" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _page(body: str, extra: str = "") -> str:
    return f"{SHELL}{extra}{{% block app_content %}}{body}{{% endblock %}}"


# ---------------------------------------------------------------------------
# Passing pages
# ---------------------------------------------------------------------------


def test_header_with_picker_on_top_passes(tmp_path):
    # Arrange
    _app(tmp_path, {"index.html": _page(HEADER + "<h1>Body</h1>")})
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert findings == []


def test_header_from_app_local_include_passes(tmp_path):
    # Arrange
    _app(
        tmp_path,
        {
            "_app_header.html": HEADER,
            "index.html": _page('{% include "demo_app/_app_header.html" %}<p>x</p>'),
        },
    )
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert findings == []


def test_header_from_app_local_base_passes(tmp_path):
    # Arrange
    base = _page(HEADER + "{% block body %}{% endblock %}")
    child = (
        '{% extends "demo_app/base.html" %}{% block body %}<h1>Hi</h1>{% endblock %}'
    )
    _app(tmp_path, {"base.html": base, "result.html": child})
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert findings == []


def test_stylesheets_and_scripts_before_header_pass(tmp_path):
    # Arrange
    body = '<link rel="stylesheet" href="x.css"><script>var a = "text";</script>'
    _app(tmp_path, {"index.html": _page(body + HEADER)})
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert findings == []


def test_extra_css_block_is_not_content(tmp_path):
    # Arrange
    extra = "{% block extra_css %}<h1>not in the pane</h1>{% endblock %}"
    _app(tmp_path, {"index.html": _page(HEADER, extra)})
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert findings == []


def test_document_title_is_not_visible_app_content(tmp_path):
    title = "<title>{% translate 'Questionnaire processing' %} | SERI</title>"
    page = f"<!doctype html><html><head>{title}</head><body>{HEADER}</body></html>"
    _app(tmp_path, {"index.html": page})

    assert scan_app_header(tmp_path) == []


def test_fragment_templates_are_not_pages(tmp_path):
    # Arrange
    _app(tmp_path, {"index.html": _page(HEADER), "_card.html": "<h3>card</h3>"})
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert findings == []


def test_react_app_rendering_sdk_header_in_source_passes(tmp_path):
    # Arrange
    _app(
        tmp_path,
        {"index.html": _page('<div id="root"></div>')},
        frontend_type="react",
    )
    src = tmp_path / "frontend" / "src" / "Header.tsx"
    src.parent.mkdir(parents=True)
    src.write_text(
        'import { AppHeader } from "@scitex/sdk/ui/react/app/app-header";\n'
        "export const H = () => <AppHeader title='x' projectSelector={<P />} />;\n",
        encoding="utf-8",
    )
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert findings == []


def test_scaffolded_app_passes(tmp_path):
    # Arrange
    init_app(target_dir=tmp_path / "wrapper", name="demo_scaffold", label="Demo")
    apps = find_app_dirs(tmp_path / "wrapper")
    # Act
    findings = [f for app in apps for f in scan_app_header(app)]
    # Assert
    assert apps and findings == []


def test_picker_partial_owned_by_another_package_counts(tmp_path):
    # Arrange
    header = (
        '<div data-stx-app-header data-app-title="Demo"></div>'
        '{% include "leafpkg/_project_picker.html" %}'
    )
    _app(tmp_path, {"index.html": _page(header)})
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert findings == []


def test_header_partial_shipped_by_the_sdk_counts(tmp_path):
    # Arrange
    sdk = tmp_path / "sdk_templates"
    (sdk / "scitex_sdk" / "ui").mkdir(parents=True)
    (sdk / "scitex_sdk" / "ui" / "project_app_header.html").write_text(HEADER)
    page = _page('{% include "scitex_sdk/ui/project_app_header.html" %}<p>x</p>')
    _app(tmp_path / "app", {"index.html": page})
    # Act
    with_sdk = scan_app_header(tmp_path / "app", include_roots=(sdk,))
    without = scan_app_header(tmp_path / "app", include_roots=())
    # Assert
    assert (with_sdk, len(without)) == ([], 1)


def test_installed_sdk_project_header_partial_passes(tmp_path):
    # Arrange
    page = _page(
        '{% include "scitex_sdk/ui/project_app_header.html" '
        'with app_header_title="Demo" app_header_project=project.id %}<p>x</p>'
    )
    _app(tmp_path, {"index.html": page})
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert findings == []


def test_dynamic_extends_uses_content_blocks(tmp_path):
    # Arrange
    page = (
        '{% extends shell|default:"scitex_sdk/ui/standalone_shell.html" %}'
        "{% block worktree_title_full %}Project files{% endblock %}"
        "{% block app_content %}" + HEADER + "{% endblock %}"
    )
    _app(
        tmp_path,
        {
            "editor.html": page,
            "editor_partial.html": ('{% include "demo_app/editor.html" %}'),
        },
    )
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert findings == []


# ---------------------------------------------------------------------------
# Failing pages
# ---------------------------------------------------------------------------


def test_page_without_header_fails(tmp_path):
    # Arrange
    _app(tmp_path, {"index.html": _page("<section><h1>Own title</h1></section>")})
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert [f.path for f in findings] == ["templates/demo_app/index.html"]


def test_every_shell_page_is_checked_not_only_index(tmp_path):
    # Arrange
    _app(tmp_path, {"index.html": _page(HEADER), "review.html": _page("<p>x</p>")})
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert [f.path for f in findings] == ["templates/demo_app/review.html"]


def test_header_without_picker_fails(tmp_path):
    # Arrange
    header = '<div data-stx-app-header data-app-title="Demo"></div>'
    _app(tmp_path, {"index.html": _page(header)})
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert "no project picker" in findings[0].detail


def test_content_above_header_fails(tmp_path):
    # Arrange
    _app(tmp_path, {"index.html": _page("<h1>Title first</h1>" + HEADER)})
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert "above the shared AppHeader" in findings[0].detail


def test_text_above_header_fails(tmp_path):
    # Arrange
    _app(tmp_path, {"index.html": _page("<p>{{ project.name }}</p>" + HEADER)})
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert len(findings) == 1


@pytest.mark.parametrize(
    "commented",
    [
        "<!-- " + HEADER + " -->",
        "{% comment %}" + HEADER + "{% endcomment %}",
    ],
)
def test_header_only_in_a_comment_fails(tmp_path, commented):
    # Arrange
    _app(tmp_path, {"index.html": _page(commented + "<p>x</p>")})
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert len(findings) == 1


def test_react_app_without_sdk_header_fails(tmp_path):
    # Arrange
    _app(
        tmp_path,
        {"index.html": _page('<div id="root"></div>')},
        frontend_type="react",
    )
    src = tmp_path / "frontend" / "src" / "App.tsx"
    src.parent.mkdir(parents=True)
    src.write_text("export const App = () => <h1>Mine</h1>;\n", encoding="utf-8")
    # Act
    findings = scan_app_header(tmp_path)
    # Assert
    assert len(findings) == 1


def test_hyphenated_manifest_name_still_checks_templates(tmp_path):
    """Manifest name `demo-app` with templates under `demo_app/` is still scanned."""
    # Arrange
    _app(tmp_path, {"index.html": _page("<h1>x</h1>")})
    # Act
    errors = validate_app_header(tmp_path)
    # Assert
    assert len(errors) == 1


# ---------------------------------------------------------------------------
# Wiring
# ---------------------------------------------------------------------------


def test_validate_reports_missing_header_as_error(tmp_path):
    # Arrange
    _app(tmp_path, {"index.html": _page("<h1>x</h1>")}, embedded_package=True)
    # Act
    errors = validate(tmp_path)
    # Assert
    assert any("shared AppHeader" in error for error in errors)


def test_validate_from_repository_root_checks_nested_app(tmp_path):
    # Arrange
    _app(tmp_path / "src" / "pkg" / "_django", {"index.html": _page("<h1>x</h1>")})
    # Act
    errors = validate_app_header(tmp_path)
    # Assert
    assert errors[0].startswith("src/pkg/_django/templates/demo_app/index.html")


def test_validate_check_can_be_disabled_explicitly(tmp_path):
    # Arrange
    _app(tmp_path, {"index.html": _page("<h1>x</h1>")}, embedded_package=True)
    # Act
    errors = validate(tmp_path, check_app_header=False)
    # Assert
    assert not any("shared AppHeader" in error for error in errors)


def test_find_app_dirs_skips_tests_and_node_modules(tmp_path):
    # Arrange
    _app(tmp_path / "src" / "pkg" / "_django", {"index.html": _page(HEADER)})
    for skipped in ("tests", "node_modules"):
        _app(tmp_path / skipped, {"index.html": _page("<h1>x</h1>")})
    # Act
    apps = find_app_dirs(tmp_path)
    # Assert
    assert apps == [tmp_path / "src" / "pkg" / "_django"]


def test_find_app_dirs_skips_host_builtin_modules_by_default(tmp_path):
    # Arrange
    _app(
        tmp_path / "apps" / "files_app",
        {"index.html": _page("<h1>x</h1>")},
        builtin=True,
    )
    # Act
    default = find_app_dirs(tmp_path)
    explicit = find_app_dirs(tmp_path, include_builtin=True)
    # Assert
    assert (default, explicit) == ([], [tmp_path / "apps" / "files_app"])


def test_audit_plugin_reports_missing_header_at_error_severity(tmp_path):
    # Arrange
    from scitex_dev._cli.audit._project._plugins import load_plugins
    from scitex_dev._cli.audit._project._violation import Violation

    _app(tmp_path / "src" / "pkg" / "_django", {"index.html": _page("<h1>x</h1>")})
    findings = []
    # Act
    for check in load_plugins().checks:
        if check.__name__ == "check_app_header_mount":
            check(tmp_path, Violation, findings)
    # Assert
    assert [(f.rule, f.severity) for f in findings] == [("PS-SDK-APP-HEADER", "E")]


# EOF
