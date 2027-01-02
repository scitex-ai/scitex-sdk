"""Root routes supplied by the standalone SDK launcher."""

import re
from urllib.parse import urlsplit

try:
    from django.conf import settings
    from django.contrib.staticfiles.views import serve
    from django.urls import include, path, re_path
    from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
except ImportError as exc:
    raise ImportError("Standalone routes require scitex-sdk[gui]") from exc

from ._chat._django import chat_stream_urlpatterns

urlpatterns = [
    path("_scitex/assistant/", include((chat_stream_urlpatterns, "assistant"))),
]

if getattr(settings, "SCITEX_STANDALONE_ACCESS_TOKEN", ""):
    # Runserver's static wrapper bypasses Django middleware. Serve these
    # paths through Django so the access gate applies to the static files too.
    static_url = urlsplit(settings.STATIC_URL or "")
    if static_url.path and not static_url.netloc and not static_url.scheme:
        prefix = re.escape(static_url.path.lstrip("/"))
        urlpatterns.append(
            re_path(rf"^{prefix}(?P<path>.+)$", serve, {"insecure": True})
        )

if (
    getattr(settings, "SCITEX_APP_MODE", None) == "standalone"
    and getattr(settings, "SCITEX_PROJECT_PROVIDER_URL", None)
    == "scitex_standalone_projects"
):
    from scitex_sdk.ui.project_scope import (
        host_project_provider,
        scoped_project_listing_view,
    )

    urlpatterns.append(
        path(
            "_scitex/projects/",
            ensure_csrf_cookie(
                csrf_protect(
                    scoped_project_listing_view(lambda request: host_project_provider())
                )
            ),
            name="scitex_standalone_projects",
        )
    )

urlpatterns.append(path("", include(settings.SCITEX_STANDALONE_APP_URLCONF)))
