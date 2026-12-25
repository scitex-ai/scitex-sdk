"""HTML template generators for the SciTeX app scaffold."""

from __future__ import annotations

import json

from ._text import class_prefix, comment, docstring, literal, markup, one_line

# ---------------------------------------------------------------------------
# Django / Python file generators
# ---------------------------------------------------------------------------


def _apps_py(name, label, class_name):
    return f'''{docstring(f"Django app configuration for {label}.")}

from scitex_sdk.app.embed import ScitexAppConfig


class {class_name}Config(ScitexAppConfig):
    default = True
    default_auto_field = "django.db.models.BigAutoField"
    name = "{name}"
    label = "{name}"
    verbose_name = {literal(label)}
'''


def _views_py(name, label, description):
    desc = description or f"A SciTeX Cloud app for {label}."
    slug = name.replace("_", "-")
    return f'''{docstring(f"Views for {label} workspace app.")}

from __future__ import annotations


def _leaf_version():
    """Installed dist version for the header badge, or None when unknown.

    Read from the installed ``pip_package`` dist (importlib.metadata,
    stdlib-only), never from the hand-written manifest ``version`` (the
    validator forbids it; it drifts). An unknown version stays ABSENT
    from the header — never a placeholder badge.
    """
    try:
        from importlib.metadata import version

        return version("{slug}")
    except Exception:
        return None


def build_{name}_context(request, current_project=None):
    """The values of the app's pages.

    A Hub also runs this alone, in the author's workspace, for ``frame.html``:
    keep imports of Django inside the views, and return plain values.
    """
    return {{
        "current_project": current_project,
        "app_name": {literal(label)},
        "app_description": {literal(desc)},
        "app_version": _leaf_version(),
        "features": [
            "Workspace app integration",
            "AJAX partial loading",
            "Scoped CSS with theme variables",
        ],
    }}


def index_view(request):
    {docstring(f"Full page view for {label}.")}
    from django.shortcuts import render

    from scitex_sdk.app.project_context import project_context
    from scitex_sdk.ui.mount import mount_context

    shared_context = project_context(request)
    context = build_{name}_context(
        request, current_project=shared_context.get("active_project")
    )
    context.update(shared_context)
    context.update(mount_context(request, view_path=""))
    context["app_label"] = {literal(label)}
    return render(request, "{name}/index.html", context)


# EOF
'''


def _urls_py(name):
    return f'''"""URL configuration for {name}."""

from django.urls import path

from . import views

app_name = "{name}"

urlpatterns = [
    path("", views.index_view, name="index"),
]
'''


def _tests_py(name, label):
    module_name = name.removesuffix("_app")
    class_label = class_prefix(label)
    return f'''{docstring(f"Tests for {label} workspace app.")}

from django.test import SimpleTestCase


class {class_label}ContextTest(SimpleTestCase):
    {docstring(f"Unit tests for {label} context builder.")}

    def test_context_has_required_keys(self):
        """Context builder returns all expected keys."""
        from django.test import RequestFactory
        from .views import build_{name}_context

        factory = RequestFactory()
        request = factory.get("/{name}/")

        ctx = build_{name}_context(request)
        self.assertIn("app_name", ctx)
        self.assertEqual(ctx["app_name"], {literal(label)})
        self.assertIn("app_description", ctx)
        self.assertIn("features", ctx)
        self.assertIsInstance(ctx["features"], list)


class {class_label}HeaderTest(SimpleTestCase):
    """SDK SSoT header contract: the header badge reads the leaf version."""

    def test_context_exposes_app_version_key(self):
        """Header badge source — build context carries `app_version`."""
        from django.test import RequestFactory
        from .views import build_{name}_context

        factory = RequestFactory()
        request = factory.get("/{name}/")

        ctx = build_{name}_context(request)
        self.assertIn("app_version", ctx)

    def test_app_version_is_str_or_none(self):
        """Unknown version stays absent — never a placeholder badge."""
        from django.test import RequestFactory
        from .views import build_{name}_context

        factory = RequestFactory()
        request = factory.get("/{name}/")

        ctx = build_{name}_context(request)
        self.assertTrue(ctx["app_version"] is None or isinstance(ctx["app_version"], str))


# EOF
'''


def _skill_py(name, label, description):
    desc = description or f"A SciTeX Cloud app for {label}."
    caps = _derive_capabilities(label, description)
    caps_str = ", ".join(literal(cap) for cap in caps)
    return f'''{docstring(f"Skill registration for {label}.")}

SKILL = {{
    "app_name": "{name}",
    "display_name": {literal(label)},
    "description": {literal(desc)},
    "capabilities": [{caps_str}],
}}
'''


def _derive_capabilities(label, description):
    """Derive 2-3 capabilities from description or use sensible defaults."""
    if not description:
        return [
            f"View {label} content",
            f"Interact with {label} workspace",
        ]
    words = description.lower()
    caps = [f"View {label} content"]
    if any(w in words for w in ("visual", "display", "plot", "chart", "graph")):
        caps.append(f"Visualize {label.lower()} data")
    if any(w in words for w in ("analy", "process", "comput", "calculat")):
        caps.append(f"Analyze {label.lower()} data")
    if any(w in words for w in ("edit", "creat", "write", "manag")):
        caps.append(f"Manage {label.lower()} resources")
    if len(caps) < 2:
        caps.append(f"Interact with {label} workspace")
    return caps[:3]


def _manifest_json(
    name, label, icon, description, extra_manifest, license_id, frontend_type="html"
):
    slug = name.replace("_", "-")
    desc = description or "A SciTeX Cloud app."
    manifest = {
        "$schema": "scitex-app-manifest",
        "$schema_version": "2.0.0",
        "name": name,
        "slug": slug,
        "label": label,
        "app_name": name,
        # SSoT: the app version derives at runtime from the installed
        # `pip_package` (the dist name) via importlib.metadata. A hand-written
        # `version` is forbidden by the validator — declare `pip_package`.
        "pip_package": slug,
        "icon": icon,
        "subtitle": desc[:80],
        "about": desc[:200],
        "description": desc,
        "author": "",
        "license": license_id,
        "keyboard_shortcut": "",
        "order": 50,
        "accent_color": "",
        "body_class": f"{slug}-page",
        "partial_template": f"{name}/index_partial.html",
        "context_builder": "",
        "ai_hint": desc,
        "capabilities": [],
        # The generated starter renders a user workspace with no project
        # resource operations. A leaf implementing those must opt in explicitly.
        "scope_capabilities": {"user": True, "project": False},
        "allowed_extensions": [],
        "hidden_patterns": ["__pycache__", "node_modules", ".git", ".venv"],
        "privileges": [],
        "wip": True,
        # Auth by default: hub gates mounts on this policy; a scaffolded
        # app without it would serve unauthenticated. Mirrors the SDK's own
        # creator manifest (scitex_sdk/creator/manifest.json).
        "mount_policy": {"login_required": True},
        "standalone": True,
        "standalone_command": f"{slug} gui",
        "standalone_port": 8050,
        "frontend_type": frontend_type,
        "dependencies": {
            "python": [],
            "system": [],
            "node": [],
            "r": [],
            "other": [],
        },
        "container": None,
    }
    if extra_manifest:
        manifest.update(extra_manifest)
    return json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------------------
# HTML template generators
# ---------------------------------------------------------------------------


def _index_html(name, label, *, include_js_bundle: bool = False):
    bundle_tag = ""
    if include_js_bundle:
        bundle_tag = f'\n    <script type="module" src="{{% static \'{name}/js/main.js\' %}}"></script>'
    return f"""{{% extends "scitex_sdk/app/app_shell.html" %}}
{{% load static %}}
{{% block extra_css %}}
    <link rel="stylesheet" href="{{% static '{name}/css/{name}.css' %}}">
{{% endblock %}}
{{% block extra_js %}}{bundle_tag}
{{% endblock %}}
{{% block scitex_app_content %}}
    {{% include "{name}/index_partial.html" %}}
{{% endblock %}}
"""


def _index_partial_html(name, label, icon, *, react_mount: bool = False):
    mount_div = ""
    if react_mount:
        mount_div = f'\n    <div id="{name}-root"></div>\n'
    label, icon = markup(label), markup(icon)
    return f"""{{% load static scitex_static scitex_project_picker %}}
{{% comment %}}The SDK renders the header and picker children. The leaf supplies
label/version and inherits host-advertised scope availability; it does not
copy component markup or implement its own dropdown.{{% endcomment %}}
<link rel="stylesheet" href="{{% app_static 'scitex_sdk/ui/css/app/app-header.css' %}}">
<div class="{name}-container" data-pane-type="app"
     data-ai-hint="Main container for {label} app">
    <div data-stx-app-header data-app-title="{label}"
         {{% if app_version %}}data-app-version="{{{{ app_version }}}}"{{% endif %}}
         data-ai-hint="{label} app header">
        {{% scitex_project_picker current=current_project %}}
    </div>
    <script type="module" src="{{% app_static 'scitex_sdk/ui/js/app/app-header.js' %}}"></script>

    <div class="{name}-content" data-ai-hint="{label} content area">
        <div class="{name}-getting-started">
            <h3>Getting Started</h3>
            <ol class="{name}-steps">
                <li>
                    <strong>Build your UI</strong> &mdash;
                    Edit <code>templates/{name}/index_partial.html</code>
                </li>
                <li>
                    <strong>Add logic</strong> &mdash;
                    Update the context builder in <code>views.py</code>
                </li>
                <li>
                    <strong>Style it</strong> &mdash;
                    Customize <code>static/{name}/css/{name}.css</code>
                </li>
            </ol>
        </div>
{mount_div}
        <div class="{name}-placeholder">
            <i class="{icon}" style="font-size: 3rem; opacity: 0.3;"></i>
            <p>Your app content goes here.</p>
        </div>
    </div>
</div>
"""


def _frame_html(name, label):
    """The page a Hub shows for a private app: values only.

    A Hub shows a person's app in a sandboxed frame of its own origin. It puts
    each value the app's program returned in the place of ``{{ name }}`` and
    does nothing else: no template tags, no filters, no static files. Style and
    script are therefore written in the page. ``index_partial.html`` stays the
    template of the installed package.
    """
    title = markup(label)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  body {{ margin: 0; padding: 1.5rem; font: 16px/1.6 system-ui, sans-serif; color: #1a2a40; background: #fff; }}
  main {{ max-width: 48rem; margin: 0 auto; }}
  code {{ background: #f3f2f0; padding: 0.1rem 0.3rem; border-radius: 4px; }}
</style>
</head>
<body>
<main>
  <h1>{title}</h1>
  <p>{{{{ app_description }}}}</p>
  <ul id="features" data-items="{{{{ features }}}}"></ul>
  <h2>Next</h2>
  <ol>
    <li>Change this page: <code>{name}/templates/{name}/frame.html</code></li>
    <li>Return more values: <code>build_{name}_context</code> in <code>{name}/views.py</code></li>
  </ol>
</main>
<script>
  // A list or a dictionary arrives as JSON; textContent keeps it text.
  const list = document.getElementById("features");
  for (const text of JSON.parse(list.dataset.items || "[]")) {{
    const item = document.createElement("li");
    item.textContent = text;
    list.append(item);
  }}
</script>
</body>
</html>
"""


def _app_css(name, label):
    return f"""/* Styles for {comment(label)} workspace app */

.{name}-container {{
    max-width: 1200px;
    margin: 0 auto;
    padding: 1.5rem;
}}

/* NOTE: no `{name}-header` rules live here. The header row is the shared SDK
   SSoT row (`.stx-app-header`, scitex-sdk css/app/app-header.css — linked in
   index_partial.html). The leaf owns the VALUES, the SDK owns the chrome, so
   a restyle here would fork every app's header again. App-specific content
   starts BELOW the header row. */

.{name}-content {{
    background: var(--workspace-bg-secondary);
    border: 1px solid var(--workspace-border-default);
    border-radius: 6px;
    padding: 2rem;
}}

.{name}-getting-started {{
    margin-bottom: 2rem;
}}

.{name}-getting-started h3 {{
    font-size: 1.125rem;
    color: var(--workspace-text-primary);
    margin: 0 0 1rem;
}}

.{name}-steps {{
    padding-left: 1.25rem;
    color: var(--workspace-text-secondary);
    line-height: 1.8;
}}

.{name}-steps code {{
    background: var(--workspace-bg-tertiary);
    padding: 0.2rem 0.4rem;
    border-radius: 4px;
    font-size: 0.8125rem;
}}

.{name}-card {{
    background: var(--workspace-bg-tertiary);
    border: 1px solid var(--workspace-border-default);
    border-radius: 6px;
    padding: 1.25rem;
    margin-bottom: 1rem;
}}

.{name}-placeholder {{
    text-align: center;
    padding: 3rem 1rem;
    color: var(--workspace-text-secondary);
}}

.{name}-placeholder p {{
    margin: 0.5rem 0;
}}

@media (max-width: 768px) {{
    .{name}-container {{
        padding: 1rem;
    }}

    .{name}-content {{
        padding: 1rem;
    }}
}}
"""


def _agents_json(name, label):
    config = {
        "schemaVersion": 3,
        "instructions": {"path": "AGENTS.md"},
        "integrations": {
            "enabled": ["claude", "codex", "gemini", "cursor", "copilot_vscode"],
        },
        "syncMode": "source-only",
        "mcp": {
            "servers": {
                "scitex": {
                    "label": "SciTeX Platform",
                    "transport": "stdio",
                    "command": "/usr/local/bin/scitex",
                    "args": ["mcp", "start"],
                    "enabled": True,
                },
            }
        },
    }
    return json.dumps(config, indent=2) + "\n"


def _readme_md(name, label, description, license_id, *, frontend_type: str = "html"):
    label = one_line(label)
    desc = description or "A SciTeX Cloud App plugin."
    frontend_section = ""
    if frontend_type == "react":
        frontend_section = f"""
## Frontend (React)

The `frontend/` directory contains a React+Vite+Zustand setup.

```
frontend/
  package.json         # npm dependencies
  vite.config.ts       # Vite config (outputs to static/{name}/js/)
  tsconfig.json        # TypeScript config
  src/
    main.tsx           # Entry point — mounts <App /> to #{name}-root
    App.tsx            # Root component
    store/
      useAppStore.ts   # Zustand state store
```

### Development

```bash
cd frontend
npm install
npm run dev    # watch mode
npm run build  # production build
```
"""
    return f"""# {label}

{desc}

## Structure

```
{name}/
  __init__.py          # App init
  apps.py              # Django AppConfig
  views.py             # View functions and context builder
  urls.py              # URL routing
  tests.py             # Test suite
  skill.py             # Local agent metadata
  manifest.json        # App metadata
  templates/{name}/    # HTML templates
    index.html         # Full page (extends SDK shell)
    index_partial.html # AJAX-loadable partial
    frame.html         # Page a Hub shows for the private app (values only)
  static/{name}/css/   # Scoped stylesheets
  .agents/             # AI agent configuration
  LICENSE              # License file
  README.md            # This file
```
{frontend_section}
## Development

1. Edit `templates/{name}/index_partial.html` to build your UI
2. Add view logic in `views.py`
3. Add styles in `static/{name}/css/{name}.css`
4. Run tests: `python -m django test {name}`

## Standalone and hosted verification

Install this package with its `scitex` extra to obtain the SDK GUI runtime.
Run the app's GUI launcher locally and verify the same URL/view module under
a host plugin mount. The `scitex.apps` entry point names this app's config;
the host handles registration without importing app domain code directly.

Validate before publication: `scitex-sdk app validate {name}`.
Verify host deployment capabilities before claiming an installation is live.

## License

{label} is licensed under {license_id} — see `LICENSE` for details.
"""


# EOF
