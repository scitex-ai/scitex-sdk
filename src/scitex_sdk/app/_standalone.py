"""Shared standalone launcher for SciTeX apps.

Provides a minimal Django server with the full workspace shell
(sidebar, three-column layout, file tree, AI panel) from scitex_sdk.ui.

Any app can use this to run locally with the same UX as scitex-hub:

    from scitex_sdk.app.embed import run_standalone
    run_standalone(app_module="figrecipe._django")
"""

from __future__ import annotations

import os
import secrets
import threading
import webbrowser
from pathlib import Path

import scitex_logging as slogging

from scitex_sdk._web._address import host_port

from ._standalone_hosts import _LOOPBACK, _allowed_hosts, hosts_to_allow

__all__ = ["ScitexUiRequiredError", "hosts_to_allow", "run_standalone"]

log = slogging.getLogger(__name__)


class ScitexUiRequiredError(RuntimeError):
    """The installed SDK is missing its owned UI shell implementation."""


_SCITEX_UI_REQUIRED = (
    "run_standalone() requires the SDK-owned scitex_sdk.ui shell. "
    "This installation is incomplete. Reinstall the SDK with GUI dependencies:\n"
    "  pip install --force-reinstall 'scitex-sdk[gui]'\n"
)


def _scitex_ui_present() -> bool:
    """Is the SDK-owned UI module present in this installation?"""
    import importlib.util

    return importlib.util.find_spec("scitex_sdk.ui") is not None


def run_standalone(
    app_module: str,
    port: int = 8050,
    host: str = "127.0.0.1",
    open_browser: bool = True,
    hot_reload: bool = False,
    working_dir: str | None = None,
    desktop: bool = False,
    extra_installed_apps: list[str] | None = None,
    extra_staticfiles_dirs: list[str] | None = None,
    extra_env: dict[str, str] | None = None,
    project_root: str | Path | None = None,
) -> None:
    """Launch a standalone workspace with the full shell.

    Parameters
    ----------
    app_module : str
        Dotted path to the app's Django module (e.g. "figrecipe._django").
    port : int
        Server port (default: 8050).
    host : str
        Host to bind (default: "127.0.0.1"). A non-loopback bind requires the
        access code printed at startup before any app or file can be opened.
    open_browser : bool
        Whether to open browser automatically.
    hot_reload : bool
        Enable Django auto-reload.
    working_dir : str, optional
        Working directory for the file tree.
    desktop : bool
        Launch as native desktop window via pywebview.
    extra_installed_apps : list[str], optional
        Additional Django apps to include.
    extra_staticfiles_dirs : list[str], optional
        Additional static file directories.
    extra_env : dict[str, str], optional
        Additional environment variables.
    project_root : str or Path, optional
        Directory containing local projects. Defaults to the working directory.

    Raises
    ------
    ScitexUiRequiredError
        If the SDK-owned UI shell module is not importable.
        See its docstring for why
        scitex-sdk app alone cannot render one.
    """
    # Fail loud at startup, not at render time. A missing shell is the one
    # failure a bare install cannot recover from, so name it before Django
    # configures anything and the user is left chasing a template path.
    if not _scitex_ui_present():
        raise ScitexUiRequiredError(_SCITEX_UI_REQUIRED)

    # Set env vars before Django setup
    if working_dir:
        os.environ["SCITEX_WORKING_DIR"] = str(Path(working_dir).resolve())
    elif "SCITEX_WORKING_DIR" not in os.environ:
        os.environ["SCITEX_WORKING_DIR"] = str(Path.cwd())

    if extra_env:
        os.environ.update(extra_env)

    # Configure and start Django
    _configure_django(
        app_module,
        extra_installed_apps,
        extra_staticfiles_dirs,
        host=host,
        project_root=project_root,
    )
    _warn_about_uncompiled_languages(app_module, extra_installed_apps)

    try:
        import django
        from django.conf import settings
        from django.utils.autoreload import DJANGO_AUTORELOAD_ENV
    except ImportError as exc:
        raise ImportError(
            "run_standalone() needs django: pip install scitex-sdk[all]"
        ) from exc

    django.setup()
    _mount_standalone_assistant()

    url = f"http://{host_port(host, port)}/"

    access_code = getattr(settings, "SCITEX_STANDALONE_ACCESS_TOKEN", "")
    if access_code and os.environ.get(DJANGO_AUTORELOAD_ENV) != "true":
        slogging.getPlainConsole(__name__).emit(
            f"Standalone access code: {access_code}"
        )

    if open_browser and not desktop:
        threading.Timer(1.5, webbrowser.open, args=[url]).start()

    if desktop:
        try:
            import webview
        except ImportError:
            log.warning(
                "pywebview not installed. Falling back to browser. "
                "Install with: pip install pywebview"
            )
            if open_browser:
                threading.Timer(1.5, webbrowser.open, args=[url]).start()
        else:
            # Guard narrowed to the optional import only: a failure inside
            # webview.create_window/start must propagate, not be mistaken
            # for "pywebview not installed" and silently downgrade to a
            # shell-less server (scitex-writer _server.run(), fixed 2.30.0).
            threading.Thread(
                target=_run_server, args=(host, port, hot_reload), daemon=True
            ).start()

            import time

            time.sleep(1.0)
            webview.create_window("SciTeX App", url, width=1400, height=900)
            webview.start()
            return

    _run_server(host, port, hot_reload)


# ── Internationalisation ─────────────────────────────────────────────────────
# Catalog DISCOVERY is free: Django auto-discovers `<app>/locale/<lang>/
# LC_MESSAGES/django.mo` for anything in INSTALLED_APPS, with no LOCALE_PATHS
# entry and no cooperation from the host. Measured 2026-08-23.
#
# ACTIVATION is what was missing, and it is the whole defect. Without
# LocaleMiddleware nothing ever calls activate(), so a standalone app shipped a
# working Japanese catalog, loaded it, and rendered English forever. Note the
# symmetry with scitex-hub, who found the mirror image in their own stack:
#
#     hub          activation wired, catalog EMPTY
#     standalone   catalog works, activation ABSENT
#
# Both fall back SILENTLY to the source string, so both read as "nobody has
# translated it yet" rather than "the mechanism is broken". That is why
# _languages_missing_catalogs exists below: declaring a language you cannot
# render should say so, not degrade quietly.


def _declared_languages(spec: str) -> list[tuple[str, str]]:
    """Parse SCITEX_LANGUAGES ("en,ja") into Django's LANGUAGES shape.

    Returns [] when unset, which leaves Django's own LANGUAGES (every language
    Django ships) in place. Restricting the list is opt-in because an app that
    names no languages should not thereby lose the ones Django already supports.
    """
    codes = [c.strip() for c in spec.split(",") if c.strip()]
    return [(c, c) for c in codes]


def _languages_missing_catalogs(codes: list[str], app_modules: list[str]) -> list[str]:
    """Declared languages with no compiled catalog in any of `app_modules`.

    This is the anti-silent-fallback check. gettext falls back to the source
    string when a catalog is absent, which is indistinguishable from "not
    translated yet" — so a language named in LANGUAGES with no `.mo` anywhere is
    reported at startup rather than discovered by a reader who wonders why the
    page is in English.

    Looks for the COMPILED artifact only. A `.po` without its `.mo` is exactly
    the shape that ships green: the translation exists in the repo and does not
    exist in the running process.

    Takes both lists as arguments so it is pure and needs no Django app registry
    — it runs before django.setup().
    """
    import importlib.util

    missing = []
    for code in codes:
        found = False
        for module in app_modules:
            try:
                spec = importlib.util.find_spec(module)
            except (ImportError, ValueError):
                continue
            if spec is None or not spec.origin:
                continue
            mo = (
                Path(spec.origin).parent / "locale" / code / "LC_MESSAGES" / "django.mo"
            )
            if mo.is_file():
                found = True
                break
        if not found:
            missing.append(code)
    return missing


def _language_settings(spec: str) -> dict:
    """`{"LANGUAGES": [...]}` when SCITEX_LANGUAGES is set, `{}` otherwise.

    Returned as a dict to splat rather than a value, because passing
    `LANGUAGES=[]` would mean "this app supports no languages" — the opposite of
    "the app did not say". Omitting the key leaves Django's default intact.
    """
    declared = _declared_languages(spec)
    return {"LANGUAGES": declared} if declared else {}


def _warn_about_uncompiled_languages(
    app_module: str, extra_installed_apps: list[str] | None = None
) -> None:
    """Say so when a declared language has no compiled catalog.

    Printed rather than raised: a missing translation must not stop a server
    from starting, and refusing to serve English because Japanese is missing
    would be worse than the bug. But it must not be SILENT either — that is the
    whole failure mode, and it is why this exists at all.
    """
    codes = [c for c, _ in _declared_languages(os.environ.get("SCITEX_LANGUAGES", ""))]
    if not codes:
        return
    modules = [app_module, "scitex_sdk.ui", *(extra_installed_apps or [])]
    missing = _languages_missing_catalogs(codes, modules)
    if not missing:
        return
    log.warning(
        f"SCITEX_LANGUAGES declares {', '.join(missing)} but no compiled "
        f"catalog (locale/<lang>/LC_MESSAGES/django.mo) was found for "
        f"{'it' if len(missing) == 1 else 'them'} in {', '.join(modules)}. "
        f"Those languages will render the source strings, which looks like "
        f"'not translated yet' rather than 'the catalog was never compiled'. "
        f"Note `django-admin compilemessages` needs the gettext `msgfmt` binary, "
        f"which is absent from several SciTeX images — compile at build time and "
        f"ship the .mo inside the distribution."
    )


def _configure_django(
    app_module: str,
    extra_installed_apps: list[str] | None = None,
    extra_staticfiles_dirs: list[str] | None = None,
    host: str = "127.0.0.1",
    project_root: str | Path | None = None,
) -> None:
    """Configure Django settings for standalone mode."""
    try:
        import django.conf
        from django.utils.autoreload import DJANGO_AUTORELOAD_ENV
    except ImportError as exc:
        raise ImportError(
            "run_standalone() needs django: pip install scitex-sdk[all]"
        ) from exc

    access_code = _network_access_code(
        host, reload_child=os.environ.get(DJANGO_AUTORELOAD_ENV) == "true"
    )
    settings = django.conf.settings
    if settings.configured:
        if access_code:
            if getattr(settings, "SCITEX_APP_MODE", "standalone") != "standalone":
                raise ValueError(
                    "Use standalone settings for a network-bound launcher."
                )
            settings.DEBUG = False
            settings.SCITEX_STANDALONE_ACCESS_TOKEN = access_code
            settings.MIDDLEWARE = [
                _ACCESS_MIDDLEWARE,
                *(item for item in settings.MIDDLEWARE if item != _ACCESS_MIDDLEWARE),
            ]
        return

    installed_apps = [
        "django.contrib.staticfiles",
        "scitex_sdk.app",
        app_module,
    ]

    # Register SDK UI for shared workspace shell components
    scitex_ui_present = False
    try:
        from scitex_sdk import ui as scitex_ui  # noqa: F401

        installed_apps.append("scitex_sdk.ui")
        scitex_ui_present = True
    except ImportError:
        pass

    if extra_installed_apps:
        installed_apps.extend(extra_installed_apps)

    # Resolve static file directories
    staticfiles_dirs: list[str] = []

    # App's own static dir
    app_static = _resolve_module_static(app_module)
    if app_static:
        staticfiles_dirs.append(app_static)

    # scitex-app's standalone shell template static
    shell_static = str(Path(__file__).parent / "_standalone_static")
    if Path(shell_static).is_dir():
        staticfiles_dirs.append(shell_static)

    if extra_staticfiles_dirs:
        staticfiles_dirs.extend(extra_staticfiles_dirs)

    from .project_context import STANDALONE_PROVIDER_PATH

    project_settings = {}
    if scitex_ui_present:
        root = project_root
        if root is None:
            root = os.environ.get("SCITEX_WORKING_DIR") or Path.cwd()
        project_settings = {
            "SCITEX_LOCAL_PROJECT_ROOT": Path(root).resolve(),
            "SCITEX_PROJECT_PROVIDER": STANDALONE_PROVIDER_PATH,
            "SCITEX_PROJECT_STORAGE": "scitex_sdk.local.LocalProjectStorage",
            "SCITEX_PROJECT_PROVIDER_URL": "scitex_standalone_projects",
        }

    settings.configure(
        SECRET_KEY=os.environ.get("DJANGO_SECRET_KEY") or secrets.token_urlsafe(32),
        DEBUG=not access_code
        and os.environ.get("DJANGO_DEBUG", "true").lower() == "true",
        SCITEX_APP_MODE="standalone",
        ALLOWED_HOSTS=_allowed_hosts(host, os.environ.get("SCITEX_ALLOWED_HOSTS", "")),
        INSTALLED_APPS=installed_apps,
        MIDDLEWARE=[
            *([_ACCESS_MIDDLEWARE] if access_code else []),
            "django.middleware.security.SecurityMiddleware",
            # BEFORE CommonMiddleware, per Django's own ordering requirement.
            # Without this nothing activates a language and every catalog is
            # inert no matter how complete it is.
            "django.middleware.locale.LocaleMiddleware",
            "django.middleware.common.CommonMiddleware",
        ],
        USE_I18N=True,
        LANGUAGE_CODE=os.environ.get("SCITEX_LANGUAGE_CODE", "en-us"),
        **_language_settings(os.environ.get("SCITEX_LANGUAGES", "")),
        ROOT_URLCONF="scitex_sdk.app._standalone_urls",
        SCITEX_STANDALONE_APP_URLCONF=f"{app_module}.urls",
        TEMPLATES=[
            {
                "BACKEND": "django.template.backends.django.DjangoTemplates",
                "DIRS": [],
                "APP_DIRS": True,
                "OPTIONS": {
                    "context_processors": [
                        "django.template.context_processors.request",
                        # The mount handoff: every leaf template of a mounted
                        # app receives `active_project` / `project_state` /
                        # `project_command` without its view passing anything,
                        # so one selection reaches every app in the shell.
                        "scitex_sdk.app.project_context.project_context",
                    ],
                },
            },
        ],
        DATABASES={},
        STATIC_URL="/static/",
        STATICFILES_DIRS=staticfiles_dirs,
        SCITEX_STANDALONE_ACCESS_TOKEN=access_code,
        **project_settings,
    )


_ACCESS_MIDDLEWARE = "scitex_sdk.app._standalone_access.StandaloneAccessMiddleware"


def _network_access_code(host: str, *, reload_child: bool) -> str:
    """Only loopback binds omit login. A reload keeps its parent's code."""
    if host in (*_LOOPBACK, "::1", "[::1]"):
        return ""
    name = "SCITEX_STANDALONE_ACCESS_TOKEN"
    if reload_child and os.environ.get(name):
        return os.environ[name]
    code = secrets.token_urlsafe(32)
    os.environ[name] = code
    return code


def _mount_standalone_assistant() -> None:
    """Mount the SDK routes for standalone apps with their own URL configuration."""
    try:
        from django.conf import settings
        from django.urls import clear_url_caches
    except ImportError as exc:
        raise ImportError("Standalone routes require scitex-sdk[gui]") from exc

    if getattr(settings, "SCITEX_APP_MODE", "standalone") != "standalone":
        return
    root = "scitex_sdk.app._standalone_urls"
    if settings.ROOT_URLCONF != root:
        settings.SCITEX_STANDALONE_APP_URLCONF = settings.ROOT_URLCONF
        settings.ROOT_URLCONF = root
        clear_url_caches()


def _resolve_module_static(module_path: str) -> str | None:
    """Find the static/ dir inside a module."""
    try:
        import importlib

        mod = importlib.import_module(module_path)
        mod_dir = Path(mod.__file__).parent
        static_dir = mod_dir / "static"
        if static_dir.is_dir():
            return str(static_dir)
    except (ImportError, AttributeError, TypeError):
        pass
    return None


def _run_server(host: str, port: int, hot_reload: bool) -> None:
    """Start Django development server."""
    try:
        from django.conf import settings
        from django.core.management import call_command
    except ImportError as exc:
        raise ImportError(
            "run_standalone() needs django: pip install scitex-sdk[all]"
        ) from exc

    noreload = [] if hot_reload else ["--noreload"]
    # This launcher is a development server, including when DEBUG is false.
    # Use Django's explicit staticfiles option rather than forcing debug mode.
    static_option = (
        "--nostatic"
        if getattr(settings, "SCITEX_STANDALONE_ACCESS_TOKEN", "")
        else "--insecure"
    )
    call_command("runserver", host_port(host, port), static_option, *noreload)


# EOF
