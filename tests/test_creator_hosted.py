"""The app builder in a host writes and reads inside the user's project."""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest
from django.test import Client, override_settings

from scitex_sdk.app.appmaker import validate_with_warnings
from scitex_sdk.host import StorageRefused, is_hosted
from scitex_sdk.ui.project_scope import ProjectEntry

GOOD = {"label": "My App", "description": "x", "starter": "blank"}
ACTIONS = ("create", "validate-app", "publish", "dev-install")


class Projects:
    selected = "mine"

    def list_projects(self, request):
        return [ProjectEntry("mine", "Mine"), ProjectEntry("shared", "Shared")]

    def last_visited(self, request):
        return self.selected

    def remember(self, request, project_id):
        raise AssertionError("a resource request must not change the selection")


class Storage:
    def __init__(self, folder):
        self.folder = folder

    def project_path(self, project_id, request):
        return self.folder / project_id

    def can_write(self, project_id, request):
        return project_id == "mine"


class Gate:
    def __init__(self, left):
        self.left = left

    def require_storage_write(self, project_id, request, *, incoming_sizes):
        if sum(incoming_sizes) > self.left:
            raise StorageRefused("No space left in your account.", 413)


def signed_in(request):
    if request.headers.get("Authorization") == "Bearer me":
        return SimpleNamespace(is_authenticated=True, pk=1)
    return None


@pytest.fixture
def folder(tmp_path):
    for name in ("mine", "shared", "elsewhere"):
        (tmp_path / name).mkdir()
    (tmp_path / "elsewhere/manifest.json").write_text('{"name": "elsewhere_app"}')
    settings = {
        "SCITEX_PROJECT_PROVIDER": f"{__name__}.Projects",
        "SCITEX_PROJECT_STORAGE": Storage(tmp_path),
        "SCITEX_STORAGE_GATE": Gate(10**9),
        "SCITEX_API_AUTHENTICATOR": signed_in,
    }
    with override_settings(**settings):
        yield tmp_path


def post(action, data, **headers):
    return Client(headers={"Authorization": "Bearer me", **headers}).post(
        f"/api/{action}", data, content_type="application/json"
    )


def everything(folder):
    return sorted(str(path.relative_to(folder)) for path in folder.rglob("*"))


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ({}, True),
        ({"SCITEX_APP_MODE": "hub"}, True),
        ({"SCITEX_APP_MODE": "Standalone"}, True),
        ({"SCITEX_APP_MODE": None}, True),
        ({"SCITEX_APP_MODE": "standalone"}, False),
    ],
)
def test_only_the_standalone_mode_is_local(mode, expected):
    # Arrange
    with override_settings(**mode):
        # Act
        hosted = is_hosted()
    # Assert
    assert hosted is expected


def test_a_new_app_is_a_new_folder_of_the_project(folder):
    # Arrange
    # Act
    answer = post("create", GOOD).json()
    # Assert
    assert (
        answer["project_dir"],
        answer["app_dir"],
        (folder / "mine/my-app/my_app/manifest.json").is_file(),
        "What the user asked for" in (folder / "mine/my-app/AGENTS.md").read_text(),
    ) == ("my-app", "my-app/my_app", True, True)


def test_an_answer_does_not_say_where_the_project_lies(folder):
    # Arrange
    # Act
    body = post("create", GOOD).content.decode()
    # Assert
    assert str(folder) not in body


@pytest.mark.parametrize(
    "extra",
    [
        {"target_dir": "/tmp/x"},
        {"target_dir": "../elsewhere"},
        {"target_dir": "app"},
        {"overwrite": True},
    ],
)
def test_a_place_is_not_taken_from_the_request(folder, extra):
    # Arrange
    before = everything(folder)
    # Act
    status = post("create", {**GOOD, **extra}).status_code
    # Assert
    assert (status, everything(folder)) == (400, before)


@pytest.mark.parametrize("label", ["../../elsewhere", "/etc/x", "..", ".git", "a/b"])
def test_a_name_never_leads_out_of_the_project(folder, label):
    # Arrange
    before = everything(folder / "elsewhere")
    # Act
    answer = post("create", {**GOOD, "label": label}).json()
    # Assert
    assert (
        (folder / "mine" / answer["project_dir"]).parent == folder / "mine",
        everything(folder / "elsewhere"),
        answer["project_dir"].startswith("."),
    ) == (True, before, False)


@pytest.mark.parametrize("taken", ["folder", "file", "link"])
def test_nothing_is_replaced(folder, taken):
    # Arrange
    place = folder / "mine/my-app"
    if taken == "folder":
        place.mkdir()
    elif taken == "file":
        place.write_text("mine")
    else:
        place.symlink_to(folder / "elsewhere", target_is_directory=True)
    before = everything(folder)
    # Act
    status = post("create", GOOD).status_code
    # Assert
    assert (status, everything(folder)) == (409, before)


def test_a_project_that_is_a_link_is_not_written(folder):
    # Arrange
    storage = Storage(folder)
    before = everything(folder / "elsewhere")
    project = folder / "mine"

    class Changing(Storage):
        """The owner turns the folder into a link after the host looked."""

        def can_write(self, project_id, request):
            return True

    class Late(Gate):
        def require_storage_write(self, project_id, request, *, incoming_sizes):
            project.rmdir()
            project.symlink_to(folder / "elsewhere", target_is_directory=True)

    # Act
    with override_settings(
        SCITEX_PROJECT_STORAGE=Changing(storage.folder), SCITEX_STORAGE_GATE=Late(0)
    ):
        status = post("create", GOOD).status_code
    # Assert
    assert (status, everything(folder / "elsewhere")) == (403, before)


@pytest.mark.parametrize(
    ("data", "status"),
    [
        ({"project": "shared"}, 403),
        ({"project": "theirs"}, 404),
        ({"project": ["mine"]}, 400),
    ],
)
def test_only_a_project_the_user_may_write_is_used(folder, data, status):
    # Arrange
    before = everything(folder)
    # Act
    answer = post("create", {**GOOD, **data})
    # Assert
    assert (answer.status_code, everything(folder)) == (status, before)


@pytest.mark.parametrize("action", ACTIONS)
def test_someone_who_is_not_signed_in_gets_nothing(folder, action):
    # Arrange
    data = {**GOOD, "app_dir": "my-app/my_app", "token": "t"}
    # Act
    with override_settings(SCITEX_HOST_URL="https://host.example"):
        status = post(action, data, Authorization="Bearer other").status_code
    # Assert
    assert (status, everything(folder / "mine")) == (401, [])


@pytest.mark.parametrize(
    "missing",
    ["SCITEX_PROJECT_PROVIDER", "SCITEX_PROJECT_STORAGE", "SCITEX_STORAGE_GATE"],
)
def test_a_host_without_project_access_refuses(folder, missing):
    # Arrange
    before = everything(folder)
    # Act
    with override_settings(**{missing: None}):
        answer = post("create", GOOD)
    # Assert
    assert (
        answer.status_code,
        "does not give the app builder access" in answer.json()["errors"][0],
        everything(folder),
    ) == (503, True, before)


def test_a_full_account_gets_no_files(folder):
    # Arrange
    # Act
    with override_settings(SCITEX_STORAGE_GATE=Gate(10)):
        answer = post("create", GOOD)
    # Assert
    assert (
        answer.status_code,
        answer.json()["errors"],
        everything(folder / "mine"),
    ) == (
        413,
        ["No space left in your account."],
        [],
    )


def test_a_folder_that_cannot_be_written_is_told_in_words(folder):
    # Arrange
    (folder / "mine").chmod(0o500)
    # Act
    answer = post("create", GOOD)
    (folder / "mine").chmod(0o700)
    # Assert
    assert (answer.status_code, answer.json()["errors"]) == (
        500,
        ["The folder could not be used: Permission denied."],
    )


def test_without_a_picked_project_the_page_says_so(folder):
    # Arrange
    before, Projects.selected = Projects.selected, None
    # Act
    try:
        answer = post("create", GOOD)
    finally:
        Projects.selected = before
    # Assert
    assert answer.json()["errors"] == ["Pick a project first."]


def test_an_app_is_checked_as_it_lies_in_the_project(folder):
    # Arrange
    app_dir = post("create", GOOD).json()["app_dir"]
    # Act
    answer = post("validate-app", {"app_dir": app_dir})
    # Assert
    errors, warnings = validate_with_warnings(folder / "mine" / app_dir)
    assert (answer.status_code, answer.json()) == (
        200,
        {"errors": errors, "warnings": warnings},
    )


def test_a_fresh_app_passes_the_check(folder):
    # Arrange
    app_dir = post("create", GOOD).json()["app_dir"]
    # Act
    answer = post("validate-app", {"app_dir": app_dir})
    # Assert
    assert answer.json()["errors"] == []


def test_a_linked_licence_beside_the_app_is_not_read(folder):
    # Arrange
    app_dir = post("create", GOOD).json()["app_dir"]
    licence = (folder / "mine" / app_dir).parent / "LICENSE"
    licence.unlink()
    licence.symlink_to(folder / "elsewhere/manifest.json")
    # Act
    answer = post("validate-app", {"app_dir": app_dir})
    # Assert
    assert answer.json()["errors"] == ["Missing required file: LICENSE"]


@pytest.mark.parametrize(
    "app_dir", ["/etc", "../elsewhere", "a/../../elsewhere", ".", "way", "way/deep"]
)
@pytest.mark.parametrize("action", ACTIONS[1:])
def test_an_app_outside_the_project_is_not_read(folder, app_dir, action):
    # Arrange
    (folder / "elsewhere/deep").mkdir()
    (folder / "mine/way").symlink_to(folder / "elsewhere", target_is_directory=True)
    # Act
    with override_settings(SCITEX_HOST_URL="https://host.invalid"):
        answer = post(action, {"app_dir": app_dir, "token": "t"})
    # Assert
    assert (answer.status_code, "elsewhere_app" in answer.content.decode()) == (
        403,
        False,
    )


def test_a_linked_file_in_an_app_is_not_read(folder):
    # Arrange
    app = folder / "mine/app"
    app.mkdir()
    (app / "manifest.json").symlink_to(folder / "elsewhere/manifest.json")
    # Act
    answer = post("validate-app", {"app_dir": "app"})
    # Assert
    assert (answer.status_code, "elsewhere_app" in answer.content.decode()) == (
        403,
        False,
    )


def test_a_missing_app_is_said_to_be_missing(folder):
    # Arrange
    # Act
    answer = post("validate-app", {"app_dir": "no-such"})
    # Assert
    assert answer.status_code == 404


@pytest.mark.parametrize("action", ["publish", "dev-install"])
def test_another_server_is_refused(folder, action):
    # Arrange
    data = {"app_dir": "app", "token": "t", "server_url": "https://other.example"}
    # Act
    with override_settings(SCITEX_HOST_URL="https://host.example"):
        answer = post(action, data)
    # Assert
    assert answer.status_code == 400


@pytest.mark.parametrize("action", ["publish", "dev-install"])
def test_a_host_that_names_no_address_does_not_publish(folder, action):
    # Arrange
    data = {"app_dir": "app", "token": "t"}
    # Act
    answer = post(action, data)
    # Assert
    assert answer.status_code == 501


@pytest.mark.parametrize("action", ["publish", "dev-install"])
def test_the_servers_own_token_is_never_used(folder, action):
    # Arrange
    before = os.environ.get("SCITEX_API_TOKEN")
    os.environ["SCITEX_API_TOKEN"] = "the-servers-own"
    # Act
    try:
        with override_settings(SCITEX_HOST_URL="https://host.example"):
            answer = post(action, {"app_dir": "app"})
    finally:
        if before is None:
            del os.environ["SCITEX_API_TOKEN"]
        else:
            os.environ["SCITEX_API_TOKEN"] = before
    # Assert
    assert (answer.status_code, answer.json()["errors"]) == (
        400,
        ["Missing required field(s): token."],
    )


@pytest.fixture
def own_server():
    """A real HTTP server in the place of the host's own address."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            seen.append((self.path, self.headers["Authorization"]))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"success": True}).encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with override_settings(SCITEX_HOST_URL=f"http://127.0.0.1:{server.server_port}"):
        yield seen
    server.shutdown()
    server.server_close()


def test_an_app_is_published_to_the_host_with_the_users_token(folder, own_server):
    # Arrange
    app_dir = post("create", GOOD).json()["app_dir"]
    app = folder / "mine" / app_dir
    (app / "LICENSE").write_text("AGPL-3.0")
    (app / "README.md").write_text("# My App")
    (app / "templates/my_app/index.html").write_text(
        "{% extends 'global_base.html' %}{% block content %}"
        "{% include 'my_app/index_partial.html' %}{% endblock %}"
    )
    # Act
    answer = post("publish", {"app_dir": app_dir, "token": "the-users"})
    # Assert
    assert (answer.json(), own_server) == (
        {"success": True},
        [("/apps/store/api/my_app/submit/", "Bearer the-users")],
    )


def test_the_hosted_page_asks_for_no_directory_and_no_server(folder):
    # Arrange
    # Act
    html = Client().get("/").content.decode()
    # Assert
    assert [
        word in html
        for word in (
            'name="target_dir"',
            'name="server_url"',
            "SCITEX_API_TOKEN",
            'id="stx-publish"',
        )
    ] == [False, False, False, False]


def test_the_hosted_page_offers_publishing_when_the_host_has_an_address(folder):
    # Arrange
    # Act
    with override_settings(SCITEX_HOST_URL="https://host.example"):
        html = Client().get("/").content.decode()
    # Assert
    assert 'id="stx-publish"' in html
