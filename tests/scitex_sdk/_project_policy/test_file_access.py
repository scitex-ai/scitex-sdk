"""The same project audience decision applies to names, links, and copies."""

from io import BytesIO
from os import link
from types import ModuleType
from zipfile import ZipFile

import pytest
from django.http import HttpResponse, StreamingHttpResponse
from django.test import Client, override_settings
from django.urls import path

from scitex_sdk import grades, host
from scitex_sdk.testing.guest_files import assert_guest_file_refused


@pytest.fixture
def project_files(tmp_path):
    folder = tmp_path / "research"
    for relative in (
        "paper.pdf",
        "forms/answers.pdf",
        "Public/overview.pdf",
        "Public/FORMS/hidden.pdf",
        "published/first/paper.pdf",
        "published/first/answers.pdf",
        "rate 5%.txt",
        "Public/deep/sub/overview.pdf",
    ):
        file = folder / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(relative, encoding="utf-8")
    (folder / "alias.pdf").symlink_to(folder / "forms/answers.pdf")
    (folder / "folder-alias").symlink_to(folder / "forms", target_is_directory=True)
    (folder / "broken.pdf").symlink_to(folder / "missing.pdf")
    (folder / "external.pdf").symlink_to(tmp_path / "private.pdf")
    (tmp_path / "private.pdf").write_text("outside", encoding="utf-8")
    return folder


def _project_places():
    place = grades.Place
    return (
        place("paper.pdf", "internal", members_only=False),
        place("forms", "internal", members_only=True),
        place("Public", "internal", members_only=False),
        place("public/forms", "internal", members_only=True),
        place("published/*/paper.pdf", "internal", members_only=False),
        place("published/*/answers.pdf", "internal", members_only=True),
        place("rate 5%.txt", "internal", members_only=False),
        place("alias.pdf", "internal", members_only=False),
        place("folder-alias", "internal", members_only=False),
    )


@pytest.mark.parametrize(
    ("guest", "relative", "expected"),
    [
        (True, "paper.pdf", True),
        (True, "forms/answers.pdf", False),
        (False, "forms/answers.pdf", True),
        (True, "published/first/paper.pdf", True),
        (True, "published/first/answers.pdf", False),
        (True, "Public/overview.pdf", True),
        (True, "Public/FORMS/hidden.pdf", False),
        (True, "Public/deep/sub/overview.pdf", True),
        (True, "rate 5%.txt", True),
        (True, "paper%2Epdf", False),
        (True, "forms%2Fanswers.pdf", False),
        (True, "Public/../forms/answers.pdf", False),
        (False, "/forms/answers.pdf", False),
        (True, "alias.pdf", False),
        (True, "folder-alias/answers.pdf", False),
        (False, "broken.pdf", False),
        (False, "external.pdf", False),
        (False, "missing.pdf", False),
        (False, "forms", False),
    ],
)
def test_project_file_audience_controls_access(
    project_files, guest, relative, expected
):
    # Arrange
    access = host.ProjectAccess("p", "Project", project_files, is_guest=guest)
    places = _project_places()
    # Act
    result = host.may_open_project_file(access, relative, places=places)
    # Assert
    assert result is expected


_PUBLISHED_ARTICLE = ".scitex/seri/published/a.pdf"
_PRIVATE_RUN = ".scitex/seri/runs/1/data/recognized.csv"


@pytest.fixture
def seri_project(tmp_path):
    for relative in (
        "published/a.pdf",
        _PUBLISHED_ARTICLE,
        _PRIVATE_RUN,
        ".git/config",
        ".scitex/seri/published/.scitex/a.pdf",
    ):
        file = tmp_path / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(relative)
    (tmp_path / "published/alias.pdf").symlink_to(tmp_path / _PUBLISHED_ARTICLE)
    (tmp_path / ".scitex/seri/published/alias.pdf").symlink_to(tmp_path / _PRIVATE_RUN)
    (tmp_path / "linked").symlink_to(
        tmp_path / ".scitex/seri/published", target_is_directory=True
    )
    return host.ProjectAccess("p", "Project", tmp_path, is_guest=True)


@pytest.mark.parametrize(
    ("relative", "grant", "restriction", "expected"),
    [
        ("published/a.pdf", "published", None, True),
        (_PUBLISHED_ARTICLE, ".scitex/seri/published", None, True),
        (_PUBLISHED_ARTICLE, _PUBLISHED_ARTICLE, None, True),
        (_PRIVATE_RUN, ".scitex/seri/published", None, False),
        (_PUBLISHED_ARTICLE, "*", None, False),
        (_PUBLISHED_ARTICLE, ".scitex", None, False),
        (_PUBLISHED_ARTICLE, ".scitex/seri/*", None, False),
        (_PUBLISHED_ARTICLE, ".scitex/seri/published/*.pdf", None, False),
        (_PUBLISHED_ARTICLE, ".scitex/seri/published", ".scitex/seri/*/a.pdf", False),
        (".git/config", ".git/config", None, False),
        ("published/../" + _PUBLISHED_ARTICLE, ".scitex/seri/published", None, False),
        ("published/alias.pdf", "published", None, False),
        (".scitex/seri/published/alias.pdf", ".scitex/seri/published", None, False),
        ("linked/a.pdf", "linked", None, False),
        (".scitex/seri/published/.scitex/a.pdf", ".scitex/seri/published", None, False),
    ],
)
def test_guest_needs_a_plain_grant_below_scitex(
    seri_project, relative, grant, restriction, expected
):
    # Arrange
    places = (grades.Place(grant, "public", members_only=False),) + tuple(
        grades.Place(path, "public", members_only=True)
        for path in filter(None, (restriction,))
    )
    # Act
    result = host.may_open_project_file(seri_project, relative, places=places)
    # Assert
    assert result is expected


def test_moving_member_file_to_an_unknown_path_keeps_guest_out(project_files):
    # Arrange
    access = host.ProjectAccess("p", "Project", project_files, is_guest=True)
    file = (project_files / "forms/answers.pdf").rename(project_files / "moved.pdf")
    # Act
    result = host.may_open_project_file(access, file.name, places=_project_places())
    # Assert
    assert result is False


def test_unavailable_host_policy_refuses_even_explicit_guest_path(project_files):
    # Arrange
    access = host.ProjectAccess("p", "Project", project_files, is_guest=True)
    grades.use_places(lambda: None)
    # Act
    try:
        result = host.may_open_project_file(
            access, "paper.pdf", places=_project_places()
        )
    finally:
        grades.use_places()
    # Assert
    assert result is False


def test_unknown_project_audience_refuses_even_an_existing_file(project_files):
    # Arrange
    access = host.ProjectAccess("p", "Project", project_files, audience_known=False)
    # Act
    result = host.may_open_project_file(access, "paper.pdf", places=_project_places())
    # Assert
    assert result is False


def test_guest_cannot_open_a_hard_link_to_a_member_file(project_files):
    # Arrange
    access = host.ProjectAccess("p", "Project", project_files, is_guest=True)
    link(project_files / "forms/answers.pdf", project_files / "Public/answers.pdf")
    # Act
    result = host.may_open_project_file(
        access, "Public/answers.pdf", places=_project_places()
    )
    # Assert
    assert result is False


def test_file_without_read_permissions_is_refused(project_files):
    # Arrange
    access = host.ProjectAccess("p", "Project", project_files)
    (project_files / "paper.pdf").chmod(0)
    # Act
    result = host.may_open_project_file(access, "paper.pdf")
    # Assert
    assert result is False


def test_members_only_file_prevents_public_project_classification(tmp_path):
    # Arrange
    (tmp_path / ".scitex").mkdir()
    (tmp_path / grades.GRADES_FILE).write_text(
        "grades:\n  - {path: '*', grade: public}\n"
    )
    (tmp_path / "forms.pdf").write_text("Example")
    places = (grades.Place("forms.pdf", "public", members_only=True),)
    # Act
    result = grades.all_public(tmp_path, places=places)
    # Assert
    assert result is False


def _http_fixture(access):
    places = _project_places()

    def file_response(relative):
        try:
            with host.open_project_file(access, relative, places=places) as stream:
                return HttpResponse(stream.read(), content_type="application/pdf")
        except host.ProjectNotFound:
            return HttpResponse(status=404)

    def download(request):
        with BytesIO() as data:
            with ZipFile(data, "w") as archive:
                for relative in ("paper.pdf", "forms/answers.pdf"):
                    response = file_response(relative)
                    if response.status_code == 200:
                        archive.writestr(relative, response.content)
            return StreamingHttpResponse(
                [data.getvalue()], content_type="application/zip"
            )

    routes = ModuleType("guest_file_test_routes")
    routes.urlpatterns = [
        path(
            "files/<path:relative>", lambda request, relative: file_response(relative)
        ),
        path("download/", download),
    ]
    return routes


def test_invited_guest_cannot_download_member_files_through_http(project_files):
    # Arrange
    access = host.ProjectAccess("p", "Project", project_files, is_guest=True)
    routes = _http_fixture(access)
    # Act
    with override_settings(ROOT_URLCONF=routes):
        result = assert_guest_file_refused(
            Client(),
            allowed_url="/files/paper.pdf",
            direct_url="/files/forms/answers.pdf",
            archive_url="/download/",
            published_url="/files/published/first/answers.pdf",
            archive_member="forms/answers.pdf",
        )
    # Assert
    assert result is None
