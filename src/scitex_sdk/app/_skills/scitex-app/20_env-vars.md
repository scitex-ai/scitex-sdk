---
description: |
  [TOPIC] Environment Variables
  [DETAILS] All environment variables used by scitex-sdk app — storage, cloud API, standalone Django, and LLM configuration..
tags: [scitex-app-env-vars]
---

# Environment Variables

## Storage and Path Resolution

| Variable | Purpose | Used by |
|----------|---------|---------|
| `SCITEX_DIR` | Relocate the user-scope `.scitex/` tree | `scitex_sdk.app._cli._skills._scitex_dir()` |
| `SCITEX_BASE_DIR` | Base directory for app path resolution | `scitex_sdk.app.paths.get_base_dir()` |
| `SCITEX_WORKING_DIR` | Working directory for standalone file tree | `run_standalone()` |

```bash
export SCITEX_BASE_DIR=/data/scitex
export SCITEX_WORKING_DIR=/home/user/projects
```

## Cloud API

| Variable | Purpose | Default |
|----------|---------|---------|
| `SCITEX_API_TOKEN` | JWT token for cloud API authentication | — |
| `SCITEX_API_URL` | Cloud API base URL | `http://127.0.0.1:8000` |
| `SCITEX_SERVER_URL` | Server URL for `app install-dev` and `app submit` | `http://127.0.0.1:8000` |
| `SCITEX_ALLOW_INSECURE_HTTP` | `1` lets a token go over plain `http://` to a non-loopback host (private networks without TLS only) | unset |

A token is sent only over `https://`, or over `http://` to localhost. Any other `http://` URL is refused before the request unless `SCITEX_ALLOW_INSECURE_HTTP=1`.

`SCITEX_API_TOKEN` is the trigger for automatic cloud backend selection in `get_files()`. When set, `get_files()` routes to the cloud backend instead of the local filesystem, also when it is given a directory. `get_files(path, backend="local")` stays on this machine. The MCP file tools are local unless called with `backend="cloud"`.

```bash
export SCITEX_API_TOKEN="eyJhbGci..."
export SCITEX_API_URL="https://scitex.ai"
export SCITEX_SERVER_URL="https://scitex.example.com"
```

## Standalone Django

| Variable | Purpose | Default |
|----------|---------|---------|
| `DJANGO_SECRET_KEY` | Django secret key for standalone mode | `"scitex-standalone-dev-key"` |
| `DJANGO_DEBUG` | Django debug mode, on only for the word `true` | `"true"` |
| `SCITEX_ALLOWED_HOSTS` | More host names to answer to, comma-separated | empty |

```bash
export DJANGO_SECRET_KEY="your-production-secret-key"
export DJANGO_DEBUG="false"
```

## LLM / Chat

| Variable | Purpose | Default |
|----------|---------|---------|
| `SCITEX_APP_LLM_PROVIDER` | Name of the service receiving the conversation | Required |
| `SCITEX_APP_LLM_MODEL` | Model ID served at that endpoint | Required |
| `SCITEX_APP_LLM_API_BASE` | Chat-completions API base URL, including its version path | Required |
| `SCITEX_APP_LLM_API_KEY` | Token for the configured endpoint if it requires one | Unset |
| `SCITEX_APP_LLM_PLANNED_DESTINATION` | Public label shown when the assistant has no usable destination configuration | Unset |
| `SCITEX_APP_LLM_HEALTH_CHECK` | Set to `vllm` to check the configured server with `GET /health` and `GET /v1/models` from the app server | Unset |

```bash
export SCITEX_APP_LLM_PROVIDER="TSUBAME"
export SCITEX_APP_LLM_MODEL="qwen4-35b-a3b-fp8"
export SCITEX_APP_LLM_API_BASE="http://127.0.0.1:18000/v1"
```

The example assumes a private relay to the selected model on port 18000.
The standalone shell shows the provider, model and endpoint before sending.
The SDK requires the current destination ID on each browser chat request. The planned destination label is for display only and cannot authorize routing.
The deprecated `LLM_MODEL` alias still works when the provider and endpoint
are configured. Other applications' provider keys do not configure chat.

## Usage Examples

### Local development (default)

No environment variables needed. `get_files("./project")` uses the local filesystem while `SCITEX_API_TOKEN` is not set.

### Cloud-connected development

```bash
export SCITEX_API_TOKEN="your-jwt-token"
export SCITEX_API_URL="https://scitex.ai"
```

Then `get_files("my_app", project="my-project")` routes through the cloud REST API.

### Remote local server

```bash
export SCITEX_API_TOKEN="your-jwt-token"
export SCITEX_API_URL="http://192.168.1.100:8000"
```

### Standalone app without debug pages

The launcher starts Django's development server, with or without debug. For
production, mount the app in a host.

```bash
export DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(50))')"
export DJANGO_DEBUG="false"
export SCITEX_WORKING_DIR="/data/user_projects"
```
