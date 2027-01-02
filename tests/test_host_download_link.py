"""The download-link host capability: checked paths, host-signed links."""

import os
from dataclasses import replace

import pytest
from django.test import RequestFactory, override_settings

from scitex_sdk.grades import Place
from scitex_sdk.host import (
    AccessError,
    CapabilityUnavailable,
    DownloadLink,
    ProjectAccess,
    download_link,
)


class Links:
    """A host provider recording what it was asked to sign."""

    def __init__(self, url="/signed/files/token"):
        self.url, self.asked = url, []

    def download_link(self, project_id, paths, request, *, filename=None):
        self.asked.append((project_id, paths, filename))
        return DownloadLink(self.url, "2026-12-07T00:15:00Z")


class Broken:
    def download_link(self, project_id, paths, request, *, filename=None):
        raise RuntimeError("signer down")


def _raised(call):
    try:
        call()
    except Exception as exc:  # noqa: BLE001 - the tests inspect it
        return exc
    return None


@pytest.fixture
def request_():
    return RequestFactory().get("/")


@pytest.fixture
def project(tmp_path):
    (tmp_path / "paper").mkdir()
    (tmp_path / "paper" / "manuscript.pdf").write_bytes(b"%PDF-1.7\n")
    (tmp_path / "paper" / "claims.json").write_text("{}")
    return ProjectAccess("owner/p", "p", tmp_path)


def test_one_file_is_signed_by_the_host(request_, project):
    # Arrange
    links = Links()
    # Act
    with override_settings(SCITEX_DOWNLOAD_LINKS=links):
        link = download_link(request_, project, "paper/manuscript.pdf")
    # Assert
    assert (link.url, links.asked) == (
        "/signed/files/token",
        [("owner/p", "paper/manuscript.pdf", None)],
    )


def test_several_files_are_one_named_archive(request_, project):
    # Arrange
    links = Links("/signed/archives/token")
    # Act
    with override_settings(SCITEX_DOWNLOAD_LINKS=links):
        download_link(
            request_,
            project,
            ["paper/manuscript.pdf", "paper/claims.json"],
            filename="paper.zip",
        )
    # Assert
    assert links.asked == [
        ("owner/p", ("paper/manuscript.pdf", "paper/claims.json"), "paper.zip")
    ]


@pytest.mark.parametrize(
    ("paths", "filename"),
    [
        ("paper/claims.json", None),
        (["paper/manuscript.pdf", "paper/claims.json"], "paper.zip"),
    ],
)
def test_guest_cannot_get_link_to_member_file(request_, project, paths, filename):
    # Arrange
    guest = replace(project, is_guest=True)
    links = Links()
    places = (
        Place("paper/manuscript.pdf", "internal", members_only=False),
        Place("paper/claims.json", "internal", members_only=True),
    )
    # Act
    with override_settings(SCITEX_DOWNLOAD_LINKS=links):
        error = _raised(
            lambda: download_link(
                request_, guest, paths, filename=filename, places=places
            )
        )
    # Assert
    assert (error.status, links.asked) == (404, [])


@pytest.mark.parametrize(
    "path", ["/etc/passwd", "../outside.txt", "paper/../../outside.txt", "paper"]
)
def test_a_path_outside_the_project_or_not_a_file_is_refused(request_, project, path):
    # Arrange
    links = Links()
    # Act
    with override_settings(SCITEX_DOWNLOAD_LINKS=links):
        error = _raised(lambda: download_link(request_, project, path))
    # Assert
    assert (isinstance(error, AccessError), error.status, links.asked) == (
        True,
        403,
        [],
    )


def test_a_file_reached_through_a_link_is_refused(request_, project, tmp_path):
    # Arrange
    outside = tmp_path.parent / f"{tmp_path.name}-outside.pdf"
    outside.write_bytes(b"%PDF")
    os.symlink(outside, tmp_path / "paper" / "linked.pdf")
    # Act
    with override_settings(SCITEX_DOWNLOAD_LINKS=Links()):
        error = _raised(lambda: download_link(request_, project, "paper/linked.pdf"))
    # Assert
    assert isinstance(error, AccessError) and error.status == 403


def test_a_link_inside_the_project_is_refused_too(request_, project, tmp_path):
    # Arrange
    os.symlink(tmp_path / "paper", tmp_path / "alias")
    # Act
    with override_settings(SCITEX_DOWNLOAD_LINKS=Links()):
        error = _raised(lambda: download_link(request_, project, "alias/claims.json"))
    # Assert
    assert isinstance(error, AccessError)


def test_an_archive_needs_a_plain_zip_name(request_, project):
    # Arrange
    paths = ["paper/claims.json"]
    # Act
    with override_settings(SCITEX_DOWNLOAD_LINKS=Links()):
        error = _raised(
            lambda: download_link(request_, project, paths, filename="../x.zip")
        )
    # Assert
    assert isinstance(error, ValueError)


def test_no_provider_is_unavailable(request_, project):
    # Arrange
    path = "paper/claims.json"
    # Act
    with override_settings(SCITEX_DOWNLOAD_LINKS=None):
        error = _raised(lambda: download_link(request_, project, path))
    # Assert
    assert isinstance(error, CapabilityUnavailable)


def test_a_failing_provider_is_unavailable_not_a_crash(request_, project):
    # Arrange
    path = "paper/claims.json"
    # Act
    with override_settings(SCITEX_DOWNLOAD_LINKS=Broken()):
        error = _raised(lambda: download_link(request_, project, path))
    # Assert
    assert isinstance(error, CapabilityUnavailable)


@pytest.mark.parametrize("url", ["javascript:alert(1)", "//evil.example/x", "http://x"])
def test_a_link_off_the_host_or_insecure_is_refused(request_, project, url):
    # Arrange
    path = "paper/claims.json"
    # Act
    with override_settings(SCITEX_DOWNLOAD_LINKS=Links(url)):
        error = _raised(lambda: download_link(request_, project, path))
    # Assert
    assert isinstance(error, CapabilityUnavailable)
