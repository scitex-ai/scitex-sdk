---
description: |
  [TOPIC] Registering an app's API (provider and dispatcher)
  [DETAILS] How a package publishes its operations, how a host aggregates and links them, the docs URL shape, and the checks that enforce it.
tags: [scitex-app-api-registration]
---

# Registering an app's API

**Provider and dispatcher.** Each package is the single source of truth for
its own operations; a host only aggregates and displays them. No host,
template or doc restates a method, path, scope or example.

## Rules

| id | rule | enforced by |
|---|---|---|
| API-P001 | A package with a Web API **provides** it: declare `ApiOperation`s, build them with `build_plugin(<package>, ...)` and publish the plugin under the `scitex.apis` entry point (`<package> = "<module>:PLUGIN"`). The package slug is the app's name when the package has an app (`/apps/live-paper/` ↔ `/api/v1/live-paper/`). | `assert_contract(PLUGIN, target=...)` in the package's tests; host admission |
| API-P002 | An app's page lists exactly `page_operations(index, app=<app>, declared=<manifest actions[].operation>)`: declared operations first, then the operations of the package named like the app. A manifest may only name operations the host serves (`unserved_operations(actions, index) == []`). | manifest validator (`actions` shape); host test over every app |
| API-P003 | A host shows an API control (its header list, or the SDK `AppHeader` action via `data-stx-api-docs-url`) **only** on a page with at least one operation, and every link lands on a non-empty docs entry. A page without operations shows nothing (the host stamps an empty `data-stx-api-docs-url`). | host test over every app page |
| API-P004 | Docs URLs have the skills shape, keyed by the providing distribution: `api_docs_path(dist[, operation_id])` → `/docs/api/<dist>/[<operation_id>/]`, beside `skill_docs_path(dist[, ns, name])` → `/docs/skills/<dist>/[<ns>/<name>/]`. Older addresses redirect permanently. | host route + redirect tests |
| API-P005 | The catalogue is machine-readable: `build_catalog(...)` (schema `scitex.api-catalog/1`, additive within the major) is what the host serves as JSON and renders as HTML. Examples use the host's canonical public base URL, not the request's host. | host tests |

## Provider checklist (a package)

1. `src/<pkg>/_rest/__init__.py`: `OPERATIONS = (ApiOperation(...), ...)` and
   `PLUGIN = build_plugin("<package>", "<Title> API", "1", OPERATIONS)`.
2. Handlers `def handler(call)`; project-scoped ones read through
   `call.project` (`ProjectAccess`) and refuse anything outside it.
3. `pyproject.toml`: `[project.entry-points."scitex.apis"] <package> = "<pkg>._rest:PLUGIN"`.
4. Test: `assert_contract(PLUGIN, target="<pkg>._rest:PLUGIN")` plus the
   handlers on real data.
5. Optional: `actions[].operation` in the app manifest for operations of
   another package that the page uses (e.g. `hub.projects.create`).

## What the app makes in a project

Declare it beside the operations, so that a host can offer "start over, keep my
sources" (`scitex_sdk.made`):

```python
from scitex_sdk.made import Made

PLUGIN = build_plugin("lab", "Lab API", "1", OPERATIONS, made=[
    Made(".scitex/lab/articles", "Articles", edited=True),
    Made(".scitex/lab/runs/*", "Runs", keep=only_copy_of_a_form),
    Made(".scitex/lab/published", "Published articles", published=True),
])
```

- Only what is declared goes. Never declare what a person brought in.
- `*` is exactly one name. Refused: `**`, `..`, absolute paths, `.git`, all of `.scitex`.
- `edited=True`: people correct things there by hand; the host says that these go too.
- `published=True`: the host leaves it unless the user picks it.
- `keep(project_root, path)` returns why this one has to stay, or `None`. If it raises, it stays.
- `label` is a text for people; put its translation into the app's own catalogue.

## Dispatcher checklist (a host)

1. Build the catalogue from every admitted plugin:
   `build_catalog([(ref.distribution, plugin), ...], base_url=<canonical>)`.
2. Per page: `page_operations(...)`; no operations, no control.
3. Serve `/docs/api/` (all sections), `/docs/api/<dist>/` (one section),
   `/docs/api/<dist>/<operation_id>/` (one entry) and their `.json`
   catalogue, with the provider's skills at `/docs/skills/<dist>/...`.
