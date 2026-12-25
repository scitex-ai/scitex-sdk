---
description: |
  [TOPIC] scitex-sdk ui Python API
  [DETAILS] Python API for scitex-sdk ui — component registry, static path resolution, Django integration. Use when introspecting components or configuring Django..
tags: [scitex-ui-python-api]
---

# scitex-sdk ui Python API

## Installation

```python
# Add to Django INSTALLED_APPS for static asset discovery
INSTALLED_APPS = [
    ...
    "scitex_sdk.ui",
]
```

## Public API (`from scitex_sdk.ui import ...`)

### `list_components() -> list[str]`

Returns sorted list of all registered component names.

```python
from scitex_sdk.ui import list_components
list_components()
# ['app-shell', 'confirm-modal', 'data-table', 'dropdown',
#  'file-browser', 'file-tabs', 'media-viewer', 'monaco-editor',
#  'package-docs-sidebar', 'resizer', 'status-bar',
#  'theme-provider', 'tooltip']
```

### `get_component(name: str) -> type | None`

Returns component class with metadata attributes, or `None` if not found.

```python
from scitex_sdk.ui import get_component
c = get_component("data-table")
c.name         # "data-table"
c.version      # "0.1.0"
c.description  # "Full spreadsheet component with selection, editing, virtual scroll, CSV import"
c.ts_entry     # "scitex_sdk/ui/ts/app/data-table/index"
c.css_file     # "scitex_sdk/ui/css/app/data-table.css"
```

### `get_static_dir() -> pathlib.Path`

Absolute path to the `static/scitex_sdk/ui/` directory (contains `css/`, `ts/`).
Used by build tools (Vite, Webpack) that need to resolve source files at build time.

```python
from scitex_sdk.ui import get_static_dir
static = get_static_dir()
# e.g. /usr/lib/.../scitex_sdk/ui/static/scitex_ui
```

### `get_docs_path() -> pathlib.Path`

Absolute path to the bundled Sphinx HTML docs directory (`_sphinx_html/`).

```python
from scitex_sdk.ui import get_docs_path
docs = get_docs_path()
```

### `register_component(name: str, metadata: Any) -> None`

Register a custom component. Used internally by `_components/`; available for custom component authors.

```python
from scitex_sdk.ui import register_component

class MyComponent:
    name = "my-component"
    version = "1.0.0"
    description = "Custom widget"
    ts_entry = "my_app/ts/my-component/index"
    css_file = "my_app/css/my-component.css"

register_component(MyComponent.name, MyComponent)
```

## Registered Components

| Name | Description | Category |
|------|-------------|----------|
| `app-shell` | Workspace layout shell with collapsible sidebar | shell |
| `resizer` | Draggable panel divider with collapse, snap, persistence | shell |
| `status-bar` | Bottom status bar with left/center/right sections | shell |
| `theme-provider` | Light/dark theme manager with semantic color tokens | shell |
| `confirm-modal` | Modern confirmation dialog replacing `window.confirm()` | app |
| `data-table` | Spreadsheet with selection, editing, virtual scroll, CSV import | app |
| `dropdown` | Context menu dropdown attached to a trigger element | app |
| `file-browser` | Tree view for navigating file hierarchies | app |
| `file-saving` | Saves the file in an editor without overwriting others' changes | app |
| `file-tabs` | Tab bar with drag-reorder and rename | app |
| `media-viewer` | Display images, PDFs, diagrams with zoom/pan | app |
| `monaco-editor` | Monaco code editor with diff support, themes, language detection | app |
| `package-docs-sidebar` | Navigable sidebar for Python package documentation | app |
| `tooltip` | Auto-positioned tooltip system using `data-tooltip` attributes | app |

## Django Static Files

Django's `AppDirectoriesFinder` auto-discovers `static/scitex_sdk/ui/` when `scitex_sdk.ui` is in `INSTALLED_APPS`. No manual `STATICFILES_DIRS` needed.

```python
# settings.py
INSTALLED_APPS = ["scitex_sdk.ui", ...]
# Run: python manage.py collectstatic
```

## Quick Template

```html
{% extends "scitex_sdk/ui/standalone_shell.html" %}
{% block app_content %}
    <div id="root"></div>
{% endblock %}
```

## Project picker (host service)

A project-scope app places the picker itself; the host only provides the
project list (`scitex_sdk.ui.project_scope.ProjectProvider`: `list_projects`,
`last_visited`, `remember`, optional `project_id(project)`).

Evaluation order — check THESE in order when the slot is empty (measured
2026-10-22: Cards debugged provider-first for a scope problem):

1. **Scope gate fires first.** Without `allow_user_scope=True`, a
   user-scoped (or undeclared-scope) app renders `""` before any provider
   is consulted — even with a registered provider. A USER-scoped leaf that
   wants the canonical picker must pass `allow_user_scope=True`
   (Cards `e6e5ee06`); a project-scoped leaf needs nothing extra.
2. **Signed-in gate.** Anonymous renders `""` by design.
3. **Provider gate (graceful by default).** Past scope + signed-in, a
   missing provider renders `""` — shared primitives must not crash
   provider-less hosts (cross-app adoption rule, amended 2026-10-24
   after the SAC v0.34/v0.35 pipeline breakage). Hosts that want the
   missing wiring to surface at render time pass `strict=True`, which
   restores the loud `ImproperlyConfigured` naming the missing host
   wiring. Hosts that want optionality may also guard the include (the
   two-key precedent: library AND provider) rather than relying on an
   empty tag.

```python
# host settings.py
SCITEX_PROJECT_PROVIDER = "myhost.projects.HostProjectProvider"
SCITEX_PROJECT_PROVIDER_URL = "api_project_scope"  # URL name or path serving the HTTP contract
```

```html
{# host <head>: advertises the provider to client-side pickers #}
{% load scitex_project_picker %}{% scitex_project_provider_meta %}

{# leaf template: a pick reloads with ?project=<id> #}
{% scitex_project_picker scope="project" current=current_project %}
```

```ts
// leaf JS/React
import { mountProjectSelectorByScope, hostProjectProvider } from "@scitex/sdk/ui/.../ts/shell";
if (hostProjectProvider()) {
  mountProjectSelectorByScope({ container, scope: "project", navigate: "?project={id}" });
}
```
