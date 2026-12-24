# Coming from `scitex-app` or `scitex-ui`

Both predecessors are **public archives** (read-only) and receive no
updates:

- [scitex-ai/scitex-app](https://github.com/scitex-ai/scitex-app) — app
  code now lives in `scitex_sdk.app`.
- [scitex-ai/scitex-ui](https://github.com/scitex-ai/scitex-ui) — UI code
  now lives in `scitex_sdk.ui`.

Active development continues here, in `scitex-sdk`.

## Install

```bash
pip install 'scitex-sdk[gui]>=0.3.0'
```

Add the `chat`, `mcp`, `cli` or `project` extras for those capabilities,
or install `scitex-sdk[all]`. The `cli` and `project` extras, `all`, and contributor tooling require
`scitex-dev>=0.62.6`, as declared in `pyproject.toml`.

## What moved where

| Before | Now |
| --- | --- |
| `scitex-app` package | `scitex_sdk.app` |
| `scitex-ui` package | `scitex_sdk.ui` |
| `scitex_app`, `scitex_ui` in `INSTALLED_APPS` | `scitex_sdk.app`, `scitex_sdk.ui` |
| `scitex_ui.context_processors...` in `TEMPLATES` | `scitex_sdk.ui.context_processors...`; `scitex_sdk.ui` adds its own at start |
| app template/static paths | `scitex_sdk/app/...` |
| ui template/static paths | `scitex_sdk/ui/...` |

## What stayed the same

- Chat models keep the `scitex_app` database label.
- The SDK UI ships under the `scitex_sdk_ui` label and carries no models,
  so the rename is migration-free (PR #44).
- The `scitex_app_content` template block and template tag library
  filenames.
- Existing `SCITEX_APP_*` / `SCITEX_UI_*` settings and configuration
  locations.

## Next steps

- App/UI contract and leaf integration:
  [src/scitex_sdk/_docs/APP_DEVELOPER_GUIDE.md](../src/scitex_sdk/_docs/APP_DEVELOPER_GUIDE.md).
- Release sequence and dependency-retirement gates:
  [docs/RELEASE_BOOTSTRAP.md](RELEASE_BOOTSTRAP.md).
