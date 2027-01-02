"""Shared HTTP checks for projects with invited guests."""

from io import BytesIO
from pathlib import PurePosixPath
from tarfile import TarError
from tarfile import open as open_tar
from zipfile import ZipFile, is_zipfile

_REFUSED = {403, 404}


def assert_guest_file_refused(
    client, *, allowed_url, direct_url, archive_url, published_url, archive_member
):
    """Prove an invited guest can reach the project but cannot get its private file.

    Pass a client already authenticated as the invited guest and the paths to
    an accessible control file, the private file, a whole-project archive,
    and the private file's published copy. A filtered ZIP or TAR succeeds if
    it omits the private project-relative archive member.
    """
    for label, url, expected in (
        ("Guest control file", allowed_url, {200}),
        ("Private file", direct_url, _REFUSED),
        ("Published copy", published_url, _REFUSED),
    ):
        response = client.generic("GET", url)
        response.close()
        assert response.status_code in expected, (
            f"{label} returned {response.status_code}"
        )

    archive = client.generic("GET", archive_url)
    if archive.status_code in _REFUSED:
        archive.close()
        return
    assert archive.status_code == 200, f"Project archive returned {archive.status_code}"
    with BytesIO(_consume_response(archive)) as content:
        if is_zipfile(content):
            with ZipFile(content) as zipped:
                names = zipped.namelist()
        else:
            content.seek(0)
            try:
                with open_tar(fileobj=content, mode="r:*") as tarred:
                    names = tarred.getnames()
            except TarError as exc:
                raise AssertionError("Expected a ZIP or TAR project archive") from exc

    target = PurePosixPath(archive_member).parts
    assert target, "The test must name a private archive member"
    for name in names:
        parts = PurePosixPath(name).parts
        assert parts[-len(target) :] != target, (
            f"Project archive contains {archive_member}"
        )


def _consume_response(response):
    """Read and close a byte response on either Django response path."""
    try:
        if response.streaming:
            return b"".join(response.streaming_content)
        return response.content
    finally:
        response.close()
