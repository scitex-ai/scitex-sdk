---
description: |
  [TOPIC] scitex_sdk.app — AI Agent Developer Guide
  [DETAILS] Backend SDK reference — FilesBackend protocol, Django integration, manifest schema, app validation, path resolution.
tags: [scitex-app-backend-sdk]
---

# scitex_sdk.app — AI Agent Developer Guide

---

## 1. Quick Start

```python
from scitex_sdk.app.sdk import get_files

# Local: pass a directory path
files = get_files("./my_project")
files.write("output/result.json", '{"ok": true}')

# Cloud: auto-detected when SCITEX_API_TOKEN is set
import os
os.environ["SCITEX_API_TOKEN"] = "your-token"
os.environ["SCITEX_API_URL"] = "https://scitex.ai"
files = get_files()
```

Auto-detect: explicit `backend=` > `SCITEX_API_TOKEN` env (cloud) > local `FileSystemBackend`.

---

## 2. FilesBackend Protocol

`FilesBackend` is a `typing.Protocol` — no inheritance needed, just implement these 7 methods.

```python
from scitex_sdk.app.sdk import FilesBackend
from typing import List, Optional, Union

class MyBackend:                                        # no inheritance required
    def read(self, path: str, *, binary: bool = False) -> Union[str, bytes]: ...
    def write(self, path: str, content: Union[str, bytes]) -> None: ...
    def list(self, directory: str = "", *, extensions: Optional[List[str]] = None) -> List[str]: ...
    def exists(self, path: str) -> bool: ...
    def delete(self, path: str) -> None: ...            # raises FileNotFoundError
    def rename(self, old_path: str, new_path: str) -> None: ...  # raises FileNotFoundError / FileExistsError
    def copy(self, src_path: str, dest_path: str) -> None: ...   # raises FileNotFoundError
```

Registering a custom backend:

```python
from scitex_sdk.app.sdk import register_backend

def my_s3_factory(root, **kwargs) -> MyBackend:
    return MyBackend(root, **kwargs)

register_backend("s3", my_s3_factory)
files = get_files(backend="s3", bucket="my-bucket")
```

---

## 3. Django Integration

### Application shell

Django-template apps extend the adapter and fill its content block:

```django
{% extends "scitex_sdk/app/app_shell.html" %}
{% block scitex_app_content %}<main id="my-app">...</main>{% endblock %}
```

**Block contract** (inherited from `scitex_sdk/ui/standalone_shell.html`; the
adapter re-opens `app_content` as `scitex_app_content`):
- `scitex_app_content` — the leaf's main content (required override).
- `extra_css` / `extra_js` — leaf-app assets, emitted in the shell head/tail.
- `chat_config` / `console_jobs` / `worktree_title_full` / `worktree_actions`
  / `worktree_preseed` / `repo_monitor_data_attrs` — optional shell chrome.

The adapter is a DELEGATE, not a shell — it has no content of its own; the
workspace shell (sidebar, three-col layout, file tree, AI panel) is supplied
by **scitex_sdk.ui**. A host may shadow `scitex_sdk/app/app_shell.html` with its own
project-dir template (project DIRS win) that maps `scitex_app_content` into
its own chrome; app templates must not name `global_base.html` or extend the
standalone shell directly. `run_standalone()` uses the SDK-owned UI and
requires Django. Install the web capability with `pip install 'scitex-sdk[gui]'`.

### AppConfig

```python
# myapp/_django/apps.py
from scitex_sdk.app.embed import ScitexAppConfig

class MyAppConfig(ScitexAppConfig):
    name = "myapp._django"
    label = "myapp"
    verbose_name = "My App"

# Properties after loading manifest.json (see the sections below for the
# version + scope contracts in full):
# config.manifest -> dict (raw)    config.app_slug -> manifest["slug"]
# config.app_icon -> manifest["icon"]
# config.is_standalone -> bool (default False)
# config.frontend_type -> str (default "django")
# config.app_version -> INSTALLED version of pip_package (importlib.metadata,
#   NEVER a hand-written manifest "version" — see "Version display" below)
# config.app_scope -> "user"|"project" (manifest "scope", default "user" —
#   see "Application shell"; "project" opts in to a per-app selector, never the
#   global header)
# config.validate_manifest() -> List[str] (empty = valid)
```

### Version display (shared contract)

Every leaf app shows its OWN installed version, continuously, never hardcoded
(`importlib.metadata` via the shared accessor; editable checkout / missing dist → labelled `"0.0.0+local"`). Do NOT add a `version` key to `manifest.json` (the validator rejects it — it drifts); `pip_package` is the whole story.

```python
# Continuous: add "scitex_sdk.app.context_processors.app_version" (the mounted leaf) or
# ".scitex_app_version" (the SDK) to TEMPLATES OPTIONS context_processors; render
# {{ app_version }} on any page with no view change. Python: package_version("<pip_package>").
```

Each leaf app displays the installed version of its own `pip_package`. The SDK version is available through `package_version()` without an argument. Use the SDK UI footer or badge slot for this display.

### View factories + URLs

```python
# views.py
from pathlib import Path
from scitex_sdk.app.embed import scitex_editor_page, scitex_api_dispatch

STATIC_DIR = Path(__file__).parent / "static" / "myapp"
editor_page = scitex_editor_page(static_dir=STATIC_DIR)  # 503 if build missing

def _get_editor(request): ...                            # your editor ctx or None

api_dispatch = scitex_api_dispatch(handlers={"load": ..., "save": ...},
    parameterized=[("file/", ...)], no_editor_endpoints={"health"},
    get_editor=_get_editor)  # -> JsonResponse per endpoint

# urls.py
from scitex_sdk.app.embed import scitex_urlpatterns
from . import views
urlpatterns = scitex_urlpatterns(views)  # "" -> editor, "<path:ep>" -> api
```

---

## 4. Manifest Schema

```json
{
  "name":    "My App",
  "slug":    "myapp",
  "label":   "myapp",
  "pip_package": "myapp",
  "icon":    "fas fa-flask",
  "license": "MIT",

  "standalone":    false,
  "frontend_type": "react",
  "scope":         "project",

  "privileges": [
    {"type": "filesystem", "scope": "project"},
    {"type": "network",    "scope": "none"},
    {"type": "api",        "scope": "scitex"}
  ],
  "dependencies": ["scitex>=1.0"],
  "bridge": {}
}
```

Required: `name`, `slug`, `label`, `pip_package`, `icon`, `license`. A
hand-written `version` key is FORBIDDEN (it drifts) — the version derives from
the installed `pip_package` at runtime.

Valid privilege combinations:

| type         | valid scopes                    |
|--------------|---------------------------------|
| `filesystem` | `project`, `readonly`, `none`   |
| `network`    | `none`, `allowlist`             |
| `api`        | `scitex`, `llm`, `none`         |

---

## Project files for invited guests

Use `scitex_sdk.host.may_open_project_file(access, relative)` when
listing files. Use `open_project_file(access, relative)` for the bytes you
serve, export, or pass to a tool. Both use the host's registered places.

Register `grades.Place(path, grade, members_only=True)` for members and
`members_only=False` for guest-readable files. A guest needs an explicit
grant and a member-only match overrides it. Each wildcard matches within
one path segment. A folder match covers its descendants.

Inside `.scitex`, a guest grant must name a file or folder below `.scitex`
without wildcards, for example `Place(".scitex/seri/published", "public",
members_only=False)`. Guests cannot open `.git` files.

Keep the audience when you move a file or publish its copy. Register the
copy's project-relative path. When streaming an archive or serving a signed
link, apply the check again as you open each file.

Run `scitex_sdk.testing.guest_files.assert_guest_file_refused` in the app's
HTTP tests with an authenticated guest and an accessible control file.

## See also

- [03_paths.md](31_paths.md) — Path resolution helpers
- [07_backend-validation.md](07_backend-validation.md) — App validation + checklist
