#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Views for the SciTeX SDK (app-maker) wizard.

``index`` is the server-rendered wizard (starter cards + forms); every
mutation is a JSON API wired to the SDK-owned appmaker engine
(``scitex_sdk.app.appmaker`` — the implementation consolidates into the SDK
gradually, per the facade pattern):

- ``api/validate-input`` — wizard field validation, no filesystem touch.
- ``api/create`` — scaffold via ``init_app`` into a fresh directory.
- ``api/validate-app`` — ``validate_with_warnings`` on an app dir.
- ``api/publish`` / ``api/dev-install`` — the engine's cloud hooks.

Two ways to run (:func:`scitex_sdk.host.is_hosted` decides, never a request):
on a developer's own machine the wizard uses any directory and server the
developer names; in a host the app builder writes and reads inside a project
of the signed-in user (:mod:`._hosted`) and talks to that host only.

Error contract: bad input is 400 JSON ``{"errors": [...]}``; engine
results (including engine-level failure such as failed local
validation) are 200 JSON carrying the engine's own ``success`` flag —
a completed validation is not a malformed request. Unexpected
exceptions are 500 JSON, never an HTML traceback page.
"""

from __future__ import annotations

import json
import logging
import os
from functools import wraps
from pathlib import Path

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST

from scitex_sdk.host import AccessError, CapabilityUnavailable, is_hosted

from . import (
    DEFAULT_STARTER,
    STARTERS,
    STARTERS_BY_KEY,
    app_module_name,
    starter_brief_section,
    target_slug,
    validate_create_input,
)

log = logging.getLogger(__name__)


def _starter_payload():
    return [
        {
            "key": s.key,
            "label": s.label,
            "hint": s.hint,
            "icon": s.icon,
            "creates": s.creates,
            "builds_first": s.builds_first,
        }
        for s in STARTERS
    ]


def _sdk_version() -> str | None:
    """Installed SDK dist version for the AppHeader badge, or None.

    Same SSoT rule as leaf ``app_version``: importlib.metadata, never
    hand-written. Absent stays absent — no placeholder badge.
    """
    try:
        from importlib.metadata import version

        return version("scitex-sdk")
    except Exception:
        return None


def _project_picker_available() -> bool:
    """True when the picker tag can render: library AND host provider.

    Writer's precedent: `{% load %}` of a missing library is a hard
    TemplateSyntaxError, so the guard lives here, not in the template.
    The tag degrades gracefully without a provider (empty slot, never
    raises — cross-app adoption rule, amended 2026-10-24), so this guard
    is now a markup optimization rather than a crash shield: standalone
    (no provider) skips the include and renders unchanged markup. One
    flag, so the two conditions cannot drift apart in the template.
    """
    try:
        from django.template import engines
    except Exception:
        return False
    try:
        if "scitex_project_picker" not in engines["django"].engine.template_libraries:
            return False
    except Exception:
        return False
    try:
        from scitex_sdk.ui.project_scope import host_project_provider_url

        return bool(host_project_provider_url())
    except Exception:
        return False


def index(request):
    """The wizard page: starter cards, create form, validate/publish tools."""
    return render(
        request,
        "scitex_sdk_creator/wizard.html",
        {
            "starters": _starter_payload(),
            "default_starter": DEFAULT_STARTER,
            "sdk_version": _sdk_version(),
            # Standalone shell <title>: "SDK", like the leaf tiles.
            "app_label": "SDK",
            # The form is the whole page: no file tree, no viewer beside it.
            "panes": {"files": "unused", "viewer": "unused"},
            "project_picker_available": _project_picker_available(),
            "hosted": is_hosted(),
            "can_publish": not is_hosted() or bool(_own_address()),
        },
    )


@require_GET
def healthz(request):
    """Liveness probe for the launcher and the host's health checks."""
    return JsonResponse({"ok": True, "app": "scitex-sdk-creator"})


@require_GET
def api_starters(request):
    """Starter cards as JSON (mount clients that render their own UI)."""
    return JsonResponse({"starters": _starter_payload(), "default": DEFAULT_STARTER})


def _own_address() -> str:
    """The host's own public address (``SCITEX_HOST_URL``), or ``""``."""
    return str(getattr(settings, "SCITEX_HOST_URL", "") or "").strip()


def _json_body(request):
    """Parse the request body, sent as JSON, or (None, error_response)."""
    if request.content_type != "application/json":
        return None, JsonResponse(
            {"errors": ["Send the body as application/json."]}, status=415
        )
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return None, JsonResponse(
            {"errors": ["Request body must be JSON."]}, status=400
        )
    if not isinstance(data, dict):
        return None, JsonResponse(
            {"errors": ["Request body must be a JSON object."]}, status=400
        )
    return data, None


def _answer_refusals(view):
    """What the host refuses, as the JSON this page shows."""

    @wraps(view)
    def answered(request):
        try:
            return view(request)
        except AccessError as exc:
            return JsonResponse(
                {"success": False, "errors": [str(exc)]}, status=exc.status
            )
        except CapabilityUnavailable as exc:
            log.warning("The app builder has no access to projects here: %s", exc)
            return JsonResponse(
                {
                    "success": False,
                    "errors": [
                        "This server does not give the app builder access to "
                        "your projects, so nothing was done."
                    ],
                },
                status=503,
            )
        except OSError as exc:
            log.exception("The app builder could not use the project folder")
            return JsonResponse(
                {
                    "success": False,
                    "errors": [f"The folder could not be used: {exc.strerror}."],
                },
                status=500,
            )

    return answered


@require_POST
def api_validate_input(request):
    """Validate wizard fields without touching the filesystem."""
    data, err = _json_body(request)
    if err is not None:
        return err
    assert data is not None
    errors = validate_create_input(
        data.get("label", ""), data.get("description", ""), data.get("starter", "")
    )
    if errors:
        return JsonResponse({"ok": False, "errors": errors}, status=400)
    return JsonResponse({"ok": True, "errors": []})


@require_POST
@_answer_refusals
def api_create(request):
    """Scaffold a new app from a starter into a fresh directory."""
    data, err = _json_body(request)
    if err is not None:
        return err
    assert data is not None
    label = data.get("label") or ""
    description = data.get("description") or ""
    starter_key = data.get("starter", "")
    errors = validate_create_input(label, description, starter_key)
    if not isinstance(data.get("target_dir") or "", str):
        errors.append("target_dir must be a text.")
    # The text "false" is not empty, so it would count as a yes.
    if not isinstance(data.get("overwrite") or False, bool):
        errors.append("overwrite must be true or false.")
    if errors:
        return JsonResponse({"success": False, "errors": errors}, status=400)

    label, description = label.strip(), description.strip()
    starter = STARTERS_BY_KEY[starter_key]
    folder = target_slug(label)
    module = app_module_name(folder)
    app = {
        "name": module,
        "label": label,
        "icon": starter.icon,
        "description": description,
        "manifest": {
            "label": label,
            "starter": starter.key,
            "ai_hint": f"{starter.brief} {description}".strip(),
        },
    }
    create = _create_in_project if is_hosted() else _create_anywhere
    return create(request, data, folder, app, starter_brief_section(starter, description))


def _create_in_project(request, data, folder, app, brief):
    from scitex_sdk.app.appmaker._scaffold import app_files

    from . import _hosted

    files = app_files(**app)
    files["AGENTS.md"] += brief
    _hosted.create(request, data, folder, files)
    # Places below the project: where the project lies is the host's affair.
    return _created(folder, f"{folder}/{app['name']}", app, list(files))


def _create_anywhere(request, data, folder, app, brief):
    """On the developer's own machine: any directory, by default a new one here."""
    from scitex_sdk.app.appmaker import init_app

    target_path = Path(data.get("target_dir") or Path.cwd() / folder).expanduser()
    if target_path.exists() and not target_path.is_dir():
        return JsonResponse(
            {"success": False, "errors": [f"Target is not a directory: {target_path}."]},
            status=400,
        )
    if not data.get("overwrite") and target_path.exists() and any(
        target_path.iterdir()
    ):
        return JsonResponse(
            {
                "success": False,
                "errors": [
                    f"Target directory is not empty: {target_path}. "
                    "Pick an empty directory or set overwrite."
                ],
            },
            status=400,
        )
    created = init_app(
        target_dir=target_path, overwrite=bool(data.get("overwrite")), **app
    )
    agents_md = target_path / "AGENTS.md"
    if agents_md.is_file():
        with agents_md.open("a", encoding="utf-8") as fh:
            fh.write(brief)
    project_dir = target_path.resolve()
    return _created(str(project_dir), str(project_dir / app["name"]), app, created)


def _created(project_dir, app_dir, app, files):
    return JsonResponse(
        {
            "success": True,
            "project_dir": project_dir,
            "app_dir": app_dir,
            "module": app["name"],
            "starter": app["manifest"]["starter"],
            "files": files,
        }
    )


@require_POST
@_answer_refusals
def api_validate_app(request):
    """Run ``validate_with_warnings`` on an existing app directory."""
    data, err = _json_body(request)
    if err is not None:
        return err
    assert data is not None
    app_dir = data.get("app_dir")
    if not isinstance(app_dir, str) or not app_dir.strip():
        return JsonResponse({"errors": ["app_dir is required."]}, status=400)
    if not is_hosted():
        return _validated(app_dir.strip())
    from . import _hosted

    with _hosted.app_copy(request, data, write=False) as copy:
        return _validated(copy)


def _validated(app_dir):
    from scitex_sdk.app.appmaker import validate_with_warnings

    try:
        errors, warnings = validate_with_warnings(app_dir)
    except Exception as exc:  # fail typed, never an HTML 500 page
        return JsonResponse({"errors": [f"Validation failed: {exc}"]}, status=500)
    return JsonResponse({"errors": errors, "warnings": warnings})


def _server_params(data):
    """Extract (app_dir, server_url, token) or an error response.

    In a host the server is the host itself and the token is the one the user
    typed: neither another address nor the server's own token is ever used.
    """
    app_dir = str(data.get("app_dir") or "").strip()
    server_url = str(data.get("server_url") or "").strip()
    token = str(data.get("token") or "").strip()
    if is_hosted():
        if server_url:
            raise AccessError("Apps go to this server. Leave out server_url.")
        server_url = _own_address()
        if not server_url:
            raise AccessError("Publishing from this page is not set up here.", 501)
    else:
        token = token or os.environ.get("SCITEX_API_TOKEN", "").strip()
    missing = [
        name
        for name, val in (
            ("app_dir", app_dir),
            ("server_url", server_url),
            ("token", token),
        )
        if not val
    ]
    if missing:
        return None, JsonResponse(
            {"errors": [f"Missing required field(s): {', '.join(missing)}."]},
            status=400,
        )
    return (app_dir, server_url, token), None


def _send(request, action, failure, options=()):
    """Run ``action`` (publish, dev-install) on the app the request names."""
    data, err = _json_body(request)
    if err is not None:
        return err
    assert data is not None
    params, perr = _server_params(data)
    if perr is not None:
        return perr
    assert params is not None
    app_dir, server_url, token = params
    extra = {name: data.get(name) for name in options}

    def sent(place):
        try:
            result = action(place, server_url=server_url, token=token, **extra)
        except Exception as exc:
            return JsonResponse({"errors": [f"{failure}: {exc}"]}, status=500)
        return JsonResponse(result if isinstance(result, dict) else {"result": result})

    if not is_hosted():
        return sent(app_dir)
    from . import _hosted

    with _hosted.app_copy(request, data, write=True) as copy:
        return sent(copy)


@require_POST
@_answer_refusals
def api_publish(request):
    """Submit an app for review via the engine's publish hook."""
    from scitex_sdk.app.appmaker._publish import publish

    return _send(request, publish, "Publish failed")


@require_POST
@_answer_refusals
def api_dev_install(request):
    """Dev-install an app on a server via the engine's dev-install hook."""
    from scitex_sdk.app.appmaker._dev_install import dev_install

    return _send(
        request, dev_install, "Dev install failed", options=("owner", "repo")
    )


__all__ = [
    "api_create",
    "api_dev_install",
    "api_publish",
    "api_starters",
    "api_validate_app",
    "api_validate_input",
    "healthz",
    "index",
]

# EOF
