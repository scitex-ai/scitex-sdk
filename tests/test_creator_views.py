#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for the creator wizard HTTP surface (Django test Client).

One assert per test. No mocks: api/create scaffolds into a real tmp
dir through the real engine; api/validate-app runs the real validator.
"""

from __future__ import annotations

import json
from pathlib import Path

import django
import pytest
from django.conf import settings

if not settings.configured:
    _apps = [
        "django.contrib.staticfiles",
        "scitex_sdk.app",
        "scitex_sdk.creator",
    ]
    try:
        from scitex_sdk import ui as scitex_ui  # noqa: F401

        _apps.append("scitex_sdk.ui")
    except ImportError:
        pass
    settings.configure(
        SECRET_KEY="scitex-sdk-creator-tests",
        ALLOWED_HOSTS=["*"],
        ROOT_URLCONF="scitex_sdk.creator.urls",
        INSTALLED_APPS=_apps,
        TEMPLATES=[
            {
                "BACKEND": "django.template.backends.django.DjangoTemplates",
                "APP_DIRS": True,
            }
        ],
        DATABASES={},
        STATIC_URL="/static/",
    )
    django.setup()

from django.test import Client, override_settings  # noqa: E402


@pytest.fixture
def client():
    """The wizard on a developer's own machine, as the launcher runs it."""
    # Arrange
    with override_settings(SCITEX_APP_MODE="standalone"):
        yield Client()


def test_index_renders_wizard(client):
    # Arrange
    # Act
    response = client.get("/")
    # Assert
    assert response.status_code == 200


def test_index_leaves_no_room_for_panes_it_does_not_use(client):
    # Arrange
    panes = ("ws-worktree-pane ws-pane-unused", "ws-viewer-pane ws-pane-unused")
    # Act
    html = client.get("/").content.decode()
    # Assert
    assert [pane in html for pane in panes] == [True, True]


def test_index_lists_starter_cards(client):
    # Arrange
    # Act
    html = client.get("/").content.decode()
    # Assert
    assert "Data entry form" in html


def test_index_mounts_shared_app_header(client):
    """The SDK App GUI uses the shared AppHeader primitive, like every leaf.

    No leaf-local <h1>: title/version flow through data-stx-app-header.
    """
    # Arrange
    # Act
    html = client.get("/").content.decode()
    # Assert
    assert "data-stx-app-header" in html


def test_index_mounts_shared_app_header_script(client):
    # Arrange
    # Act
    html = client.get("/").content.decode()
    # Assert
    assert "scitex_sdk/ui/js/app/app-header.js" in html


def test_index_mounts_shared_app_header_without_leaf_title(client):
    # Arrange
    # Act
    html = client.get("/").content.decode()
    # Assert
    assert "<h1>Create a SciTeX app</h1>" not in html


def test_project_picker_helper_requires_library_and_provider():
    # Arrange — the tag degrades gracefully without a provider, so the
    # view flag still requires both keys to mount the picker include;
    # this env has the library but no provider.
    from scitex_sdk.creator.views import _project_picker_available

    # Act
    available = _project_picker_available()
    # Assert
    assert available is False


def test_project_picker_helper_detects_registered_provider():
    # Arrange — stub at the source module: the view imports
    # host_project_provider_url fresh on every call.
    from scitex_sdk.creator import views as creator_views
    from scitex_sdk.ui import project_scope

    prior = project_scope.host_project_provider_url
    project_scope.host_project_provider_url = lambda: "/host/projects/"
    try:
        # Act
        available = creator_views._project_picker_available()
    finally:
        project_scope.host_project_provider_url = prior
    # Assert
    assert available is True


def test_anonymous_index_renders_no_picker_markup(client):
    """Fail-soft: unsigned requests get plain wizard markup, no picker."""
    # Arrange
    # Act
    html = client.get("/").content.decode()
    # Assert
    assert '<div class="stx-app-project-selector"' not in html


def test_healthz_reports_ok(client):
    # Arrange
    # Act
    payload = json.loads(client.get("/healthz").content)
    # Assert
    assert payload == {
        "ok": True,
        "app": "scitex-sdk-creator",
    }


def test_starters_lists_four_cards(client):
    # Arrange
    # Act
    payload = json.loads(client.get("/api/starters").content)
    # Assert
    assert len(payload["starters"]) == 4


def test_validate_input_accepts_good_input(client):
    # Arrange
    # Act
    resp = client.post(
        "/api/validate-input",
        {"label": "My App", "description": "x", "starter": "blank"},
        content_type="application/json",
    )
    # Assert
    assert json.loads(resp.content)["ok"] is True


def test_validate_input_rejects_empty_label(client):
    # Arrange
    # Act
    resp = client.post(
        "/api/validate-input",
        {"label": "  ", "description": "x", "starter": "blank"},
        content_type="application/json",
    )
    # Assert
    assert resp.status_code == 400


def test_validate_input_rejects_unknown_starter(client):
    # Arrange
    # Act
    resp = client.post(
        "/api/validate-input",
        {"label": "My App", "description": "x", "starter": "nope"},
        content_type="application/json",
    )
    # Assert
    assert json.loads(resp.content)["errors"] != []


def test_create_scaffolds_app(client, tmp_path):
    # Arrange
    # Act
    resp = client.post(
        "/api/create",
        {
            "label": "Wizard Test",
            "description": "from the wizard",
            "starter": "blank",
            "target_dir": str(tmp_path / "wizard-test"),
        },
        content_type="application/json",
    )
    # Assert
    assert json.loads(resp.content)["success"] is True


def test_create_writes_manifest(client, tmp_path):
    # Arrange
    target = tmp_path / "wizard-manifest-check"
    # Act
    client.post(
        "/api/create",
        {
            "label": "Wizard Manifest",
            "description": "from the wizard",
            "starter": "dashboard",
            "target_dir": str(target),
        },
        content_type="application/json",
    )
    # Assert
    assert (target / "wizard_manifest_app" / "manifest.json").is_file()


def test_create_reports_nested_app_dir(client, tmp_path):
    # Arrange
    target = tmp_path / "app-dir-check"
    # Act
    resp = client.post(
        "/api/create",
        {
            "label": "App Dir Check",
            "description": "x",
            "starter": "blank",
            "target_dir": str(target),
        },
        content_type="application/json",
    )
    # Assert
    assert json.loads(resp.content)["app_dir"].endswith("app_dir_check_app")


def test_create_refuses_nonempty_dir(client, tmp_path):
    # Arrange
    (tmp_path / "occupied.txt").write_text("mine")
    # Act
    resp = client.post(
        "/api/create",
        {
            "label": "Whatever",
            "description": "x",
            "starter": "blank",
            "target_dir": str(tmp_path),
        },
        content_type="application/json",
    )
    # Assert
    assert resp.status_code == 400


def test_validate_app_reports_scaffold_errors(client, tmp_path):
    # Arrange
    # Act
    resp = client.post(
        "/api/validate-app",
        {"app_dir": str(tmp_path)},
        content_type="application/json",
    )
    # Assert
    assert json.loads(resp.content)["errors"] != []


def test_validate_app_requires_app_dir(client):
    # Arrange
    # Act
    resp = client.post(
        "/api/validate-app", {}, content_type="application/json"
    )
    # Assert
    assert resp.status_code == 400


def test_create_keeps_the_name_as_typed(client, tmp_path):
    # Arrange
    label = 'Tom\'s "3D" {{ viewer }}'
    # Act
    created = client.post(
        "/api/create",
        {
            "label": label,
            "description": "x",
            "starter": "blank",
            "target_dir": str(tmp_path / "typed"),
        },
        content_type="application/json",
    ).json()
    skill = (Path(created["app_dir"]) / "skill.py").read_text("utf-8")
    values: dict = {}
    exec(skill, values)
    # Assert
    assert values["SKILL"]["display_name"] == label


@pytest.mark.parametrize("path", ["create", "validate-app", "publish", "dev-install"])
def test_a_body_that_does_not_say_json_is_not_read(client, tmp_path, path):
    # Arrange
    body = json.dumps({"label": "A", "starter": "blank", "target_dir": str(tmp_path / "a")})
    # Act
    resp = client.post(f"/api/{path}", body, content_type="text/plain")
    # Assert
    assert (resp.status_code, list(tmp_path.iterdir())) == (415, [])


def test_the_local_page_asks_for_a_directory_and_a_server(client):
    # Arrange
    # Act
    html = client.get("/").content.decode()
    # Assert
    assert 'name="target_dir"' in html and 'name="server_url"' in html


def test_publish_requires_server_token_fields(client, tmp_path):
    # Arrange
    # Act
    resp = client.post(
        "/api/publish",
        {"app_dir": str(tmp_path)},
        content_type="application/json",
    )
    # Assert
    assert resp.status_code == 400


@pytest.mark.parametrize(
    "wrong",
    [
        {"label": 5},
        {"description": ["a"]},
        {"starter": ["blank"]},
        {"target_dir": 5},
        {"overwrite": "false"},
        {"overwrite": 1},
    ],
)
def test_api_create_refuses_a_field_of_the_wrong_type(client, tmp_path, wrong):
    # Arrange
    fields = {
        "label": "Typed",
        "description": "x",
        "starter": "blank",
        "target_dir": str(tmp_path / "typed"),
    }
    # Act
    resp = client.post(
        "/api/create", {**fields, **wrong}, content_type="application/json"
    )
    # Assert
    assert resp.status_code == 400


def test_api_create_keeps_files_when_overwrite_is_the_text_false(client, tmp_path):
    # Arrange
    fields = {"label": "Kept", "starter": "blank", "target_dir": str(tmp_path)}
    client.post("/api/create", fields, content_type="application/json")
    mine = tmp_path / "kept_app" / "views.py"
    mine.write_text("# my work\n")
    # Act
    client.post(
        "/api/create", {**fields, "overwrite": "false"}, content_type="application/json"
    )
    # Assert
    assert mine.read_text() == "# my work\n"


def test_api_create_says_when_the_target_is_a_file(client, tmp_path):
    # Arrange
    target = tmp_path / "notes.txt"
    target.write_text("x")
    # Act
    resp = client.post(
        "/api/create",
        {"label": "Onto File", "starter": "blank", "target_dir": str(target)},
        content_type="application/json",
    )
    # Assert
    assert "not a directory" in json.loads(resp.content)["errors"][0]


def test_api_validate_input_refuses_a_name_that_is_no_text(client):
    # Arrange
    fields = {"label": 5, "starter": "blank"}
    # Act
    resp = client.post("/api/validate-input", fields, content_type="application/json")
    # Assert
    assert resp.status_code == 400


# EOF
