#!/usr/bin/env python3
# Timestamp: 2026-03-13
# File: scitex_sdk/app/sdk/_cloud_files.py

"""FileVault client — per-app namespaced file storage via REST API.

REST endpoints:
  GET    /platform/api/files/<app>/                 (list root)
  GET    /platform/api/files/<app>/<file_path>      (read file)
  POST   /platform/api/files/<app>/<file_path>      (upload/write)
  DELETE /platform/api/files/<app>/<file_path>       (delete file)
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator, List, Optional, Union
from urllib.parse import quote

from ._client import get_client


def _endpoint(app: str, file_path: str = "") -> str:
    """The address of a file. A ``#`` or ``?`` in a name stays in the name."""
    return f"/platform/api/files/{quote(app, safe='')}/{quote(file_path)}"


def list_files(
    app: str,
    *,
    path: str = "",
    project: Optional[str] = None,
    extensions: Optional[str] = None,
) -> dict:
    """List files in an app's vault."""
    client = get_client()
    params: dict[str, Any] = {}
    if project:
        params["project"] = project
    if extensions:
        params["ext"] = extensions
    return client.request("GET", _endpoint(app, path), params=params)


def _download_bytes(
    app: str, file_path: str, *, project: Optional[str] = None
) -> bytes:
    """The bytes of a file, whatever its type."""
    client = get_client()
    params: dict[str, Any] = {}
    if project:
        params["project"] = project
    return client.request("GET", _endpoint(app, file_path), params=params, raw=True)


def download(app: str, file_path: str, *, project: Optional[str] = None) -> dict:
    """Download a text file from the vault as ``{"content": text}``."""
    content = _download_bytes(app, file_path, project=project)
    return {"content": content.decode("utf-8", errors="replace")}


def upload(
    app: str,
    file_path: str,
    content: Union[str, bytes],
    *,
    project: Optional[str] = None,
) -> dict:
    """Upload a file to the vault."""
    client = get_client()
    data: dict[str, Any] = {}
    if project:
        data["project"] = project

    if isinstance(content, str):
        content = content.encode("utf-8")
    files = {"file": (file_path.split("/")[-1], content)}
    return client.request("POST", _endpoint(app, file_path), data=data, files=files)


def delete(app: str, file_path: str, *, project: Optional[str] = None) -> dict:
    """Delete a file from the vault."""
    client = get_client()
    params: dict[str, Any] = {}
    if project:
        params["project"] = project
    return client.request("DELETE", _endpoint(app, file_path), params=params)


@contextmanager
def _missing_is_file_not_found(path: str) -> Iterator[None]:
    """HTTP 404 as ``FileNotFoundError``; every other error stays as it is."""
    try:
        yield
    except Exception as exc:
        # `is None`, because an error answer of requests counts as false.
        response = getattr(exc, "response", None)
        if response is None or response.status_code != 404:
            raise
        raise FileNotFoundError(f"File not found: {path!r}") from exc


class CloudFilesBackend:
    """Cloud implementation of FilesBackend — wraps FileVault REST API.

    Parameters
    ----------
    app : str
        App identifier for namespacing files.
    project : str, optional
        Project identifier for scoping.
    """

    def __init__(self, app: str, *, project: Optional[str] = None, **kwargs):
        self._app = app
        self._project = project

    def read(self, path: str, *, binary: bool = False) -> Union[str, bytes]:
        """Read file content via REST API."""
        with _missing_is_file_not_found(path):
            content = _download_bytes(self._app, path, project=self._project)
        return content if binary else content.decode("utf-8")

    def write(self, path: str, content: Union[str, bytes]) -> None:
        """Write content to a file via REST API."""
        upload(self._app, path, content, project=self._project)

    def list(
        self,
        directory: str = "",
        *,
        extensions: Optional[List[str]] = None,
    ) -> List[str]:
        """List file paths in a directory via REST API."""
        ext_str = ",".join(extensions) if extensions else None
        result = list_files(
            self._app, path=directory, project=self._project, extensions=ext_str
        )
        return [
            entry["path"] for entry in result["entries"] if entry["type"] == "file"
        ]

    def exists(self, path: str) -> bool:
        """Whether a file exists.

        Only HTTP 404 means "no". A refused token, a server error or a lost
        connection is raised, so that nobody takes it for a missing file.
        """
        try:
            self.read(path, binary=True)
        except FileNotFoundError:
            return False
        return True

    def delete(self, path: str) -> None:
        """Delete a file via REST API."""
        with _missing_is_file_not_found(path):
            delete(self._app, path, project=self._project)

    def rename(self, old_path: str, new_path: str) -> None:
        """Rename/move a file via download+upload+delete."""
        content = self.read(old_path, binary=True)
        if self.exists(new_path):
            raise FileExistsError(f"File already exists: {new_path!r}")
        self.write(new_path, content)
        self.delete(old_path)

    def copy(self, src_path: str, dest_path: str) -> None:
        """Copy a file via download+upload."""
        content = self.read(src_path, binary=True)
        self.write(dest_path, content)

    def __repr__(self) -> str:
        return f"CloudFilesBackend(app={self._app!r})"


def cloud_files_factory(root=None, *, app: str = "", **kwargs):
    """Factory for CloudFilesBackend — used with register_backend."""
    return CloudFilesBackend(app=app or str(root or "default"), **kwargs)


# EOF
