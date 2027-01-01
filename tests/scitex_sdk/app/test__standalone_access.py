"""Exercise the network launcher with real Django routing and cookies."""

import os
import subprocess
import sys
from ast import literal_eval
from pathlib import Path

import pytest

_PROGRAM = r"""
import sys
from pathlib import Path
from types import ModuleType

import django
from django.conf import settings
from django.http import HttpResponse
from django.test import Client
from django.urls import path

from scitex_sdk.app._standalone import _configure_django

root = Path.cwd()
project = root / "assay"
project.mkdir()
static = root / "assets"
static.mkdir()
(static / "example.txt").write_text("static")
host = sys.argv[1]
_configure_django("django.contrib.contenttypes", extra_staticfiles_dirs=[str(static)],
                  host=host, project_root=root)
django.setup()

leaf = ModuleType("standalone_access_test_urls")
leaf.urlpatterns = [path("", lambda request: HttpResponse("private")),
                    path("save/", lambda request: HttpResponse("saved"))]
sys.modules[leaf.__name__] = leaf
settings.SCITEX_STANDALONE_APP_URLCONF = leaf.__name__

client = Client(enforce_csrf_checks=True, HTTP_HOST="localhost")
projects = "/_scitex/projects/"
login = "/_scitex/access/"
results = {
    "debug": settings.DEBUG,
    "app_before": client.get("/").status_code,
    "projects_before": client.get(projects).status_code,
    "static_before": client.get("/static/example.txt").status_code,
}

code = getattr(settings, "SCITEX_STANDALONE_ACCESS_TOKEN", "")
if code:
    client.get(login)
    csrf = client.cookies[settings.CSRF_COOKIE_NAME].value
    results["invalid"] = client.post(login, {"code": "incorrect", "csrfmiddlewaretoken": csrf}).status_code
    results["no_csrf"] = client.post(login, {"code": code}).status_code
    response = client.post(login, {"code": code, "csrfmiddlewaretoken": csrf})
    results["login"] = response.status_code
    results["session_flags"] = [
        [cookie["httponly"], cookie["samesite"]]
        for name, cookie in response.cookies.items()
        if name.startswith("scitex_access_")
    ]
    results["projects_after"] = client.get(projects).json()["projects"][0]["id"]
    results["static_after"] = client.get("/static/example.txt").status_code
    results["cross_origin_save"] = client.post("/save/", HTTP_ORIGIN="http://other.test").status_code
    results["same_origin_save"] = client.post("/save/", HTTP_ORIGIN="http://localhost").status_code

print(repr(results))
"""


@pytest.fixture
def standalone_access(tmp_path, host):
    source_root = Path(__file__).resolve().parents[3] / "src"
    environment = dict(os.environ)
    environment.pop("DJANGO_SETTINGS_MODULE", None)
    environment.pop("SCITEX_STANDALONE_ACCESS_TOKEN", None)
    environment.update(PYTHONPATH=str(source_root), DJANGO_DEBUG="true")
    completed = subprocess.run(
        [sys.executable, "-c", _PROGRAM, host],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=20,
    )
    return literal_eval(completed.stdout.splitlines()[-1])


@pytest.mark.parametrize(
    ("host", "key", "expected"),
    [
        ("0.0.0.0", "app_before", 401),
        ("0.0.0.0", "debug", False),
        ("0.0.0.0", "projects_before", 401),
        ("0.0.0.0", "static_before", 401),
        ("0.0.0.0", "invalid", 401),
        ("0.0.0.0", "no_csrf", 403),
        ("0.0.0.0", "login", 303),
        ("0.0.0.0", "session_flags", [[True, "Strict"]]),
        ("0.0.0.0", "projects_after", "assay"),
        ("0.0.0.0", "static_after", 200),
        ("0.0.0.0", "cross_origin_save", 403),
        ("0.0.0.0", "same_origin_save", 200),
        ("127.0.0.1", "app_before", 200),
        ("127.0.0.1", "projects_before", 200),
    ],
)
def test_standalone_binding_controls_project_access(
    standalone_access, host, key, expected
):
    # Arrange
    observations = standalone_access
    # Act
    result = observations.get(key)
    # Assert
    assert result == expected
