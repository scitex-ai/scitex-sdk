# SciTeX SDK (<code>scitex-sdk</code>)

<p align="center">
  <a href="https://scitex.ai">
    <img src="https://raw.githubusercontent.com/scitex-ai/.github/7dcc33cc93d44983710e5e3b19a73853766c2483/profile/assets/scitex-icon.png" alt="SciTeX" width="80">
  </a>
</p>

<p align="center"><b>One SDK for SciTeX app contracts, shared UI components and host capabilities.</b></p>

<p align="center">
  <a href="src/scitex_sdk/_docs/APP_DEVELOPER_GUIDE.md">Full Documentation</a> · <code>uv pip install "scitex-sdk[all]"</code>
</p>

<!-- scitex-badges:start -->
<p align="center">
  <a href="https://pypi.org/project/scitex-sdk/"><img src="https://img.shields.io/pypi/v/scitex-sdk?label=pypi" alt="pypi"></a>
  <a href="https://pypi.org/project/scitex-sdk/"><img src="https://img.shields.io/pypi/pyversions/scitex-sdk?label=python" alt="python"></a>
</p>
<p align="center">
  <a href="https://github.com/scitex-ai/scitex-sdk/actions/workflows/python-package.yml"><img src="https://img.shields.io/github/actions/workflow/status/scitex-ai/scitex-sdk/python-package.yml?branch=develop&label=tests" alt="tests"></a>
  <a href="https://github.com/scitex-ai/scitex-sdk/actions/workflows/frontend.yml"><img src="https://img.shields.io/github/actions/workflow/status/scitex-ai/scitex-sdk/frontend.yml?branch=develop&label=quality" alt="quality"></a>
</p>
<!-- scitex-badges:end -->

---

## Problem and Solution

| # | Problem | Solution |
|---|---------|----------|
| 1 | **Every app rebuilds the shell** — headers, project pickers, file trees and PDF viewers drift apart from app to app. | **Shared UI** — `scitex_sdk.ui` and the packaged `@scitex/sdk` frontend give every app the same components, templates and assets. |
| 2 | **Apps tied to one host** — an app written for the hub cannot run on a laptop, and the reverse. | **Write-once app contract** — `scitex_sdk.app` lets a leaf app run standalone or mounted as a plugin, with the host supplying authorized capabilities. |
| 3 | **Unchecked contracts** — Web API descriptors and UI conventions go stale when nothing gates them. | **Contract checks** — the SDK ships the UI lint rules, the `PS-SDK-WEB` project auditor and hooks that scitex-dev runs. |

## Quick Start

```bash
scitex-sdk app init my_app --name my_app --yes   # scaffold an app tree into ./my_app
scitex-sdk app validate my_app/my_app            # list what is still missing before submission
scitex-sdk gui open                              # open the SDK wizard in the browser
scitex-sdk mobile create ./phone --app-dir src/my_app   # iPhone and Android projects around its web address
```

```python
from scitex_sdk.app import get_files
from scitex_sdk.app.embed import run_standalone

files = get_files()              # local filesystem, or the host's backend when one is configured
run_standalone("my_app")         # serve a leaf app on its own, without a hub
```

## Installation

```bash
uv pip install "scitex-sdk[all]"
```

Requires Python >= 3.10. Contributors install from a checkout with
`pip install -e . --group dev`.

## Architecture

```mermaid
flowchart LR
    Leaf["Leaf app<br/>src/&lt;pkg&gt;/_django"] -->|imports| SDK["scitex_sdk.app<br/>scitex_sdk.ui"]
    SDK -->|standalone launcher| Local["Laptop"]
    SDK -->|plugin mount + host capabilities| Host["Host (scitex-hub)"]
```

<p align="center"><sub><b>Figure 1.</b> A leaf app owns its domain GUI and imports the SDK. The same app runs standalone or is mounted by a host, which grants project, storage and write capabilities.</sub></p>

- **App contract** (`scitex_sdk.app`): manifests, scaffolding, validation, files backends, the standalone launcher and the Web API operation contract. See the [app developer guide](src/scitex_sdk/_docs/APP_DEVELOPER_GUIDE.md).
- **UI shell** (`scitex_sdk.ui`): Django templates, static assets, translations and the `@scitex/sdk` npm package (`scitex_sdk.get_frontend_package_dir()`). Contracts: [app header](docs/ui/app-header-contract.md), [filter fields](docs/ui/filter-field-contract.md).
- **Host admission** stays with the host. Publishing or discovering a Web API descriptor does not enable an endpoint; see the [Web API contract](src/scitex_sdk/app/_skills/scitex-app/24_web-api-contract.md).

The SDK replaces the archived [scitex-app](https://github.com/scitex-ai/scitex-app)
and [scitex-ui](https://github.com/scitex-ai/scitex-ui) packages. Coming from
either one, start at the [migration guide](docs/MIGRATION_FROM_APP_AND_UI.md).

## Five Interfaces

| Interface | Discover the SDK surface |
|---|---|
| Python API | `scitex_sdk.app`, `scitex_sdk.ui`, `scitex_sdk.project`; `scitex-sdk list-python-apis --json` |
| CLI | `scitex-sdk --help`, then `scitex-sdk app --help` or `scitex-sdk ui --help` |
| MCP | `scitex-sdk mcp list-tools` for the App/UI tool catalog |
| Web API | The `scitex.apis` entry point names an `ApiPlugin`; a host serves it only after admitting it |
| Skills | `scitex-sdk skills list --json`; `scitex_sdk.list_bundled_skills()` from Python |

<p align="center"><sub><b>Table 1.</b> SDK interface discovery. Host admission and live availability are checked separately.</sub></p>

## SciTeX Ecosystem

```mermaid
flowchart LR
    sdk["<b>scitex-sdk</b>"] -->|App contract, UI shell,<br/>standalone launcher| leaves["Leaf apps<br/>scitex-writer · figrecipe · scitex-scholar"]
    sdk -->|plugin mount contract,<br/>creator wizard, hosted MCP| hub["scitex-hub"]
    sdk -->|App/UI shell| lp["scitex-live-paper"]
    sdk -->|"@scitex/sdk PDF viewer"| rp["scitex-rich-pdf"]
    sdk -->|UI lint rules, audit + hook plugins| dev["scitex-dev"]
```

<p align="center"><sub><b>Figure 2.</b> scitex-sdk and the packages it is most often used with.</sub></p>

- **Leaf apps** (scitex-writer, figrecipe, scitex-scholar, scitex-stats) own their domain GUI and depend on the SDK for the app contract and shared UI.
- **scitex-hub** mounts leaf apps through the SDK plugin contract, serves the SDK creator wizard and hosted MCP endpoint, and supplies host capabilities. The SDK never imports the hub.
- **scitex-live-paper** builds its paper viewer on the SDK App/UI shell.
- **scitex-rich-pdf** renders pages through the `@scitex/sdk/ui/pdf-viewer` export and adds regions, comments and a feed on top.
- **scitex-dev** owns interface dispatch and the linter; the SDK registers its UI rules, `PS-SDK-WEB` auditor, hooks, docs and skills through scitex-dev entry points.

## Part of SciTeX

`scitex-sdk` is part of [**SciTeX**](https://scitex.ai).

>Four Freedoms for Research
>
>0. The freedom to **run** your research anywhere — your machine, your terms.
>1. The freedom to **study** how every step works — from raw data to final manuscript.
>2. The freedom to **redistribute** your workflows, not just your papers.
>3. The freedom to **modify** any module and share improvements with the community.
>
>License: AGPL-3.0-only.

---

<p align="center">
  <a href="https://scitex.ai" target="_blank"><img src="docs/scitex-icon-navy-inverted.png" alt="SciTeX" width="40"/></a>
</p>
