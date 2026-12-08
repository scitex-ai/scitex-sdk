#!/usr/bin/env python3
"""What a leaf app can open: the manifest ``opens`` declaration.

A host offers ONE "Open with" menu on its project and file pages (and in
its launcher) instead of a button per app. The menu lists only the apps
whose manifest says they can open the thing at hand::

    "opens": {
      "projects_with": ["claims.json", "data/live_paper/bundle/claims.json"],
      "file_extensions": [".pdf"],
      "file_param": "file"
    }

* ``projects_with`` -- project-relative POSIX paths; the app opens a project
  that contains ANY of them as a regular file.
* ``file_extensions`` -- lower-case suffixes (``".pdf"``); the app opens a
  file with one of them. Requires ``file_param``.
* ``file_param`` -- the query parameter that carries the project-relative
  file path to the app (``/apps/<slug>/?project=<id>&<file_param>=<path>``).

All keys are optional; an absent ``opens`` means the app opens nothing from
the menu (it is still reachable from the launcher). The declaration is
CLOSED: an unknown key or a malformed value is a hard manifest error (fail
loud), never a silently missing menu entry. The host decides only WHERE the
menu is shown; this module decides WHETHER an app belongs in it, so every
host judges by one implementation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Optional

__all__ = ["Opens", "normalize_opens"]

_KEYS = ("projects_with", "file_extensions", "file_param")
_EXTENSION = re.compile(r"^\.[a-z0-9][a-z0-9.+-]*$")
_PARAM = re.compile(r"^[a-z][a-z0-9_]*$")


@dataclass(frozen=True)
class Opens:
    """A validated ``opens`` declaration."""

    projects_with: tuple[str, ...] = ()
    file_extensions: tuple[str, ...] = ()
    file_param: str = ""

    def opens_project(self, root: Path) -> bool:
        """Whether a project rooted at ``root`` holds one of the marker files.

        A marker reached through a symbolic link does not count: the menu
        must not advertise a project by a file that lives elsewhere.
        """
        root = Path(root)
        for marker in self.projects_with:
            candidate = root / marker
            if candidate.is_file() and not _through_link(root, candidate):
                return True
        return False

    def opens_file(self, name: str) -> bool:
        """Whether a file called ``name`` has one of the declared extensions."""
        if not self.file_extensions:
            return False
        lowered = str(name).lower()
        return any(lowered.endswith(ext) for ext in self.file_extensions)


def _through_link(root: Path, candidate: Path) -> bool:
    path = root
    for part in candidate.relative_to(root).parts:
        path = path / part
        if path.is_symlink():
            return True
    return False


def _relative_marker(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            f"'opens.projects_with' entries must be non-empty paths (got {value!r})"
        )
    path = PurePosixPath(value.strip())
    if path.is_absolute() or ".." in path.parts or "\\" in value:
        raise ValueError(
            f"'opens.projects_with' entries must be project-relative POSIX paths "
            f"without '..' (got {value!r})"
        )
    return path.as_posix()


def normalize_opens(value: Any) -> Opens | None:
    """Return the validated :class:`Opens` for a raw manifest value.

    ``None`` -> ``None`` (the app opens nothing from the menu). Anything
    malformed RAISES ``ValueError`` naming the offending key.
    """
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError(
            f"manifest 'opens' must be an object (got {type(value).__name__})"
        )
    unknown = sorted(set(value) - set(_KEYS))
    if unknown:
        raise ValueError(
            f"manifest 'opens' has unknown key(s) {unknown}; allowed: {list(_KEYS)}"
        )
    markers = value.get("projects_with", [])
    extensions = value.get("file_extensions", [])
    param = value.get("file_param", "")
    if not isinstance(markers, list) or not isinstance(extensions, list):
        raise ValueError(
            "'opens.projects_with' and 'opens.file_extensions' must be lists"
        )
    projects_with = tuple(_relative_marker(m) for m in markers)
    for ext in extensions:
        if not isinstance(ext, str) or not _EXTENSION.match(ext):
            raise ValueError(
                f"'opens.file_extensions' entries must be lower-case suffixes like '.pdf' "
                f"(got {ext!r})"
            )
    if not isinstance(param, str) or (param and not _PARAM.match(param)):
        raise ValueError(
            f"'opens.file_param' must be a lower-case identifier (got {param!r})"
        )
    if extensions and not param:
        raise ValueError(
            "'opens.file_extensions' needs 'opens.file_param' to pass the file"
        )
    return Opens(
        projects_with=projects_with, file_extensions=tuple(extensions), file_param=param
    )
