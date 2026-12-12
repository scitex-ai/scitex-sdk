"""Every app page mounts the shared AppHeader with a project picker at its top.

The SDK owns the in-app header row: title, version and the project picker
(`docs/ui/app-header-contract.md`, scitex-ui skill 40). The header-ownership
audit (`PS-SDK-HEADER`) already refuses a FORKED header, but nothing required
the header to be THERE. An app whose pages extend the shell and render their
own `<h1>` could pass every gate with no header and no project picker at all.

This rule closes that gap. For each page template of an app it composes the
app's own template chain (app-local `{% extends %}` and `{% include %}`) and
requires:

  1. a shared header mount (`data-stx-app-header`), and
  2. the shared project picker (`{% scitex_project_picker %}` or its
     `data-stx-project-picker` mount), and
  3. no visible content ABOVE the header inside the page's content region,
     so the header and its picker are the top row like in every other app.

A page is an app template that is not a `_`-prefixed fragment and that either
extends an SDK shell (directly, through an app-local base, or as the fallback of
a dynamic `extends`), or is an `index.html` / `*_partial.html` entry. Pages that
extend the Hub frame (`global_base.html`) count only as entries, because host
documentation pages extend it too. React apps that render the header from
their bundle satisfy the rule through their source: an import of the SDK
`app-header` module plus a `projectSelector` binding.

Measured before arming (2026-12-12, develop branches): figrecipe, scholar,
stats, storage, dataset, live-paper, clew, affairs, agent-container,
agentic-journal and the SDK creator pass; scitex-cards (4 pages) and
scitex-writer (`viewer.html`) do not.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "HOST_FRAME_TEMPLATES",
    "SHELL_TEMPLATES",
    "AppHeaderFinding",
    "find_app_dirs",
    "scan_app_header",
    "validate_app_header",
]

# SDK shells: every template that renders inside one of them is an app page.
SHELL_TEMPLATES = (
    "scitex_sdk/ui/standalone_shell.html",
    "scitex_sdk/app/app_shell.html",
)
# The Hub frame. Documentation and other host pages extend it too, so only an
# app's entry templates (index.html, *_partial.html) that extend it are pages.
HOST_FRAME_TEMPLATES = ("global_base.html",)
# Blocks of the shell that render inside the app content pane. Anything a page
# puts in other blocks (extra_css, extra_js, ...) renders in <head> or after it.
_CONTENT_BLOCKS = ("app_content", "scitex_app_content", "content")

_SKIP_DIRS = {"node_modules", "dist", "build", ".vite", ".git", "__pycache__"}
_SOURCE_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mjs"}

_HEADER = re.compile(r"<[a-zA-Z][^<>]*\sdata-stx-app-header(?=[\s=/>])")
_PICKER = re.compile(
    r"\{%\s*scitex_project_picker\b"
    r"|\sdata-stx-project-picker(?=[\s=/>])"
    # A picker partial owned by another package (a host including a leaf's
    # picker template, or the SDK's own partial) cannot be resolved here.
    r"|\{%\s*include\s+['\"][^'\"]*project[_-]picker[^'\"]*\.html['\"]"
)
# `{% extends "x" %}` or a dynamic `{% extends var|default:"x" %}`.
_EXTENDS = re.compile(r"\{%\s*extends\s+([^%]*?)\s*%\}")
_QUOTED = re.compile(r"['\"]([^'\"]+)['\"]")
_DYNAMIC = "<dynamic>"
_INCLUDE = re.compile(r"\{%\s*include\s+['\"]([^'\"]+)['\"][^%]*%\}")
_BLOCK_TOKEN = re.compile(r"\{%\s*(block\s+([\w-]+)|endblock(?:\s+[\w-]+)?)\s*%\}")
_COMMENTS = re.compile(
    r"<!--.*?-->|\{#.*?#\}|\{%\s*comment\b[^%]*%\}.*?\{%\s*endcomment\s*%\}",
    re.DOTALL,
)
_INVISIBLE = re.compile(
    r"<(script|style|template|noscript|title)\b[^>]*>.*?</\1\s*>",
    re.DOTALL | re.IGNORECASE,
)
# Elements that are visible even without text inside them.
_VISIBLE_TAG = re.compile(
    r"<(?:h[1-6]|img|input|button|select|textarea|video|audio|canvas|svg|iframe|table|form)\b",
    re.IGNORECASE,
)
_REACT_HEADER = re.compile(r"""from\s+['"][^'"]*/app/app-header(?:/[^'"]*)?['"]""")
_REACT_PICKER = re.compile(r"\bprojectSelector\s*[=:]")

_MAX_DEPTH = 12


@dataclass(frozen=True)
class AppHeaderFinding:
    """One page that does not render the shared header row at its top."""

    path: str
    detail: str

    def __str__(self) -> str:
        return f"{self.path}: {self.detail}"


# ---------------------------------------------------------------------------
# Template composition (only the app's own templates are resolved)
# ---------------------------------------------------------------------------


def _strip_comments(text: str) -> str:
    return _COMMENTS.sub(" ", text)


def _blocks(text: str) -> dict[str, str]:
    """Every block (nested ones too) of one template, name -> inner text."""
    out: dict[str, str] = {}
    stack: list[tuple[str, int]] = []
    for match in _BLOCK_TOKEN.finditer(text):
        if match[2]:
            stack.append((match[2], match.end()))
        elif stack:
            name, start = stack.pop()
            out.setdefault(name, text[start : match.start()])
    return out


def _fill(text: str, overrides: dict[str, str], depth: int = 0) -> str:
    """Replace each block region of a base with the child's override."""
    if depth > _MAX_DEPTH:
        return text
    out: list[str] = []
    stack: list[tuple[str, int, int]] = []  # name, token start, inner start
    cursor = 0
    for match in _BLOCK_TOKEN.finditer(text):
        if match[2]:
            if not stack:
                out.append(text[cursor : match.start()])
            stack.append((match[2], match.start(), match.end()))
        elif stack:
            name, _, inner_start = stack.pop()
            if not stack:
                inner = text[inner_start : match.start()]
                body = overrides.get(name, inner).replace("{{ block.super }}", inner)
                out.append(
                    f"{{% block {name} %}}"
                    + _fill(body, overrides, depth + 1)
                    + "{% endblock %}"
                )
                cursor = match.end()
    out.append(text[cursor:])
    return "".join(out)


def _sdk_template_roots() -> tuple[Path, ...]:
    """The SDK's own Django template folders (`scitex_sdk/{ui,app}/templates`)."""
    package = Path(__file__).resolve().parents[3]
    return tuple(
        root
        for root in (package / "ui" / "templates", package / "app" / "templates")
        if root.is_dir()
    )


class _Composer:
    def __init__(self, templates_dir: Path, include_roots: tuple[Path, ...] = ()):
        self.templates_dir = templates_dir
        # Extra folders searched for INCLUDES only: an app may place the
        # header through an SDK partial. Shells are never resolved this way,
        # so a page extending the SDK shell keeps that shell as its root.
        self.include_roots = include_roots

    def local(self, name: str, *, include: bool = False) -> Path | None:
        roots = (self.templates_dir, *self.include_roots) if include else (
            self.templates_dir,
        )
        for root in roots:
            path = root / name
            if path.is_file():
                return path
        return None

    def read(self, path: Path) -> str:
        return _strip_comments(path.read_text(encoding="utf-8", errors="replace"))

    def inline(self, text: str, depth: int = 0) -> str:
        """Inline app-local includes in place; external includes stay as tags."""
        if depth > _MAX_DEPTH:
            return text

        def substitute(match: re.Match) -> str:
            path = self.local(match[1], include=True)
            if path is None:
                return match[0]
            # An included template that extends renders its whole chain.
            included, root = self.compose(path, depth + 1)
            if root is not None:
                return _content_region(included, root)
            return included

        return _INCLUDE.sub(substitute, text)

    def compose(self, path: Path, depth: int = 0) -> tuple[str, str | None]:
        """Return (composed text, external root template or None)."""
        text = self.inline(self.read(path), depth)
        parent = _EXTENDS.search(text)
        if parent is None or depth > _MAX_DEPTH:
            return text, None
        literal = _QUOTED.search(parent[1])
        if literal is None:
            return text, _DYNAMIC
        # A dynamic parent (`var|default:"x"`) is judged by its fallback.
        base_path = self.local(literal[1])
        if base_path is None:
            return text, literal[1]
        base, root = self.compose(base_path, depth + 1)
        return _fill(base, _blocks(text)), root


# ---------------------------------------------------------------------------
# App discovery
# ---------------------------------------------------------------------------


def _walk(root: Path, skip: set[str]):
    """Files under root, never descending into skipped directory names."""
    for directory, dirs, files in os.walk(root):
        dirs[:] = sorted(name for name in dirs if name not in skip)
        for name in sorted(files):
            yield Path(directory) / name


def _manifest(app_dir: Path) -> dict:
    try:
        data = json.loads((app_dir / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _templates_dir(app_dir: Path) -> Path | None:
    path = app_dir / "templates"
    return path if path.is_dir() else None


def _pages(templates_dir: Path, composer: _Composer):
    for path in _walk(templates_dir, _SKIP_DIRS):
        if path.suffix != ".html" or path.name.startswith("_"):
            continue
        text, root = composer.compose(path)
        is_entry = path.name == "index.html" or path.name.endswith("_partial.html")
        if root in SHELL_TEMPLATES or is_entry:
            yield path, text, root


def _react_header(app_dir: Path) -> bool:
    """True when the app's own frontend source renders the SDK AppHeader."""
    header = picker = False
    for path in _walk(app_dir, _SKIP_DIRS | {"tests", "test", "__tests__"}):
        if path.suffix not in _SOURCE_SUFFIXES or path.name.endswith(".min.js"):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        header = header or bool(_REACT_HEADER.search(text))
        picker = picker or bool(_REACT_PICKER.search(text))
        if header and picker:
            return True
    return False


def _content_region(text: str, root: str | None) -> str:
    """The part of a composed page that renders in the app content pane."""
    if root is None:
        return text
    blocks = _blocks(text)
    for name in _CONTENT_BLOCKS:
        if name in blocks:
            return blocks[name]
    return ""


def _visible_before_header(region: str) -> str | None:
    """Return the first visible content that precedes the header mount."""
    match = _HEADER.search(region)
    if match is None:
        return None
    before = _INVISIBLE.sub(" ", region[: match.start()])
    before = re.sub(r"\{%.*?%\}", " ", before, flags=re.DOTALL)
    tag = _VISIBLE_TAG.search(before)
    if tag:
        return tag[0] + ">"
    text = re.sub(r"<[^>]*>", " ", before)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:60] or None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def scan_app_header(
    app_dir: str | Path, *, include_roots: tuple[Path, ...] | None = None
) -> list[AppHeaderFinding]:
    """Check every page of one app directory (the folder with manifest.json).

    `include_roots` are extra template folders for includes; by default the
    SDK's own, so `{% include "scitex_sdk/ui/..." %}` header partials count.
    """
    app_dir = Path(app_dir)
    templates_dir = _templates_dir(app_dir)
    if templates_dir is None:
        return []
    roots = _sdk_template_roots() if include_roots is None else tuple(include_roots)
    composer = _Composer(templates_dir, roots)
    is_react = _manifest(app_dir).get("frontend_type") == "react"
    react_ok = None
    findings: list[AppHeaderFinding] = []
    for path, text, root in _pages(templates_dir, composer):
        rel = path.relative_to(app_dir).as_posix()
        region = _content_region(text, root)
        has_header = bool(_HEADER.search(region))
        has_picker = bool(_PICKER.search(region))
        if is_react and not (has_header and has_picker):
            # A React bundle renders the header, or portals its picker into a
            # server-rendered header row; its source is the evidence.
            if react_ok is None:
                react_ok = _react_header(app_dir)
            if react_ok:
                continue
        if not has_header:
            findings.append(
                AppHeaderFinding(
                    rel,
                    "page does not mount the shared AppHeader "
                    '(<div data-stx-app-header data-app-title="..."> with '
                    "{% scitex_project_picker %} inside, as `scitex-sdk app init` "
                    "generates)",
                )
            )
            continue
        if not has_picker:
            findings.append(
                AppHeaderFinding(
                    rel,
                    "the shared AppHeader has no project picker; put "
                    "{% scitex_project_picker %} inside the data-stx-app-header mount",
                )
            )
        visible = _visible_before_header(region)
        if visible:
            findings.append(
                AppHeaderFinding(
                    rel,
                    "content renders above the shared AppHeader "
                    f"({visible!r}); the header and project picker must be the "
                    "page's top row",
                )
            )
    return findings


def validate_app_header(app_dir: str | Path) -> list[str]:
    """Validator-tier wrapper: findings as error strings.

    Given a repository root rather than the app folder (the Hub validates a
    submitted project's root; leaf packages keep the app in `src/<pkg>/_django`),
    every app folder below it is checked, so the rule cannot pass by not finding
    the templates.
    """
    app_dir = Path(app_dir)
    if _templates_dir(app_dir) is not None:
        return [str(finding) for finding in scan_app_header(app_dir)]
    errors = []
    for nested in find_app_dirs(app_dir, include_builtin=True):
        prefix = nested.relative_to(app_dir).as_posix()
        errors.extend(f"{prefix}/{finding}" for finding in scan_app_header(nested))
    return errors


def find_app_dirs(root: str | Path, *, include_builtin: bool = False) -> list[Path]:
    """App directories in a repository: a manifest.json beside templates/.

    Host-native modules (`"builtin": true`, the Hub's own pages) render inside
    the host's frame and are the host's responsibility; they are skipped
    unless `include_builtin` is set. `validate()` still checks any directory
    it is given explicitly.
    """
    root = Path(root)
    found = []
    skip = _SKIP_DIRS | {"tests", "examples", "docs", ".worktrees", ".venv", "static"}
    for manifest in _walk(root, skip):
        if manifest.name != "manifest.json":
            continue
        app_dir = manifest.parent
        if _templates_dir(app_dir) is None:
            continue
        data = _manifest(app_dir)
        if data.get("builtin") is True and not include_builtin:
            continue
        if "name" in data or "slug" in data:
            found.append(app_dir)
    return found


# EOF
