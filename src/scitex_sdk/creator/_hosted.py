"""The app builder in a host: it works inside a project of the signed-in user.

A new app is a new folder of the project, named after the app; nothing is
replaced. An existing app is named by its folder below the project. The
project, the right to write and the quota come from the host
(:mod:`scitex_sdk.host`); without them nothing is written or read.
"""

from __future__ import annotations

import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from scitex_sdk import files_below
from scitex_sdk.host import (
    AccessError,
    ProjectNotFound,
    project_access,
    require_storage_write,
)

#: Folders that are not the app's own source.
SKIPPED = frozenset({".git", ".venv", "__pycache__", "node_modules", "venv"})
MAX_ENTRIES = 5_000
MAX_BYTES = 64 << 20
MAX_DEPTH = 32


def open_project(request, data: dict, *, write: bool):
    """The project named by ``data["project"]``, else the one last picked."""
    selected = data.get("project") or ""
    if not isinstance(selected, str):
        raise AccessError("project must be a text")
    if selected:
        query = request.GET.copy()
        query["project"] = selected
        request.GET = query
    try:
        return project_access(request, write=write, remember=False)
    except ProjectNotFound:
        if selected:
            raise
        raise AccessError("Pick a project first.", 404) from None


def create(request, data: dict, folder: str, files: dict[str, str]) -> None:
    """Write ``files`` into the new folder ``folder`` of the user's project."""
    if data.get("target_dir") or data.get("overwrite"):
        raise AccessError(
            "The app gets a new folder in your project. Leave out target_dir "
            "and overwrite."
        )
    project = open_project(request, data, write=True)
    contents = {name: text.encode("utf-8") for name, text in files.items()}
    require_storage_write(
        request, project, incoming_sizes=[len(content) for content in contents.values()]
    )
    try:
        files_below.make_folder_below(project.root, folder)
    except FileExistsError:
        raise AccessError(
            f"This project already has “{folder}”. Pick another app name.", 409
        ) from None
    for name, content in contents.items():
        files_below.write_below(project.root, f"{folder}/{name}", content, parents=True)


#: What the check reads in the folder above a package (``project_dir``).
BESIDE = ("pyproject.toml", "LICENSE", "README.md")


@contextmanager
def app_copy(request, data: dict, *, write: bool) -> Iterator[Path]:
    """A private copy of the app ``data["app_dir"]``, to be checked in peace.

    The checks open files by path, and the user's programs may change the
    project meanwhile. The copy holds only what lies in the project itself. For an
    app whose package lies one folder below its ``pyproject.toml`` the files that
    describe it (:data:`BESIDE`) come along, so that the check finds them.
    """
    app_dir = data.get("app_dir")
    project = open_project(request, data, write=write)
    try:
        with files_below.open_folder_below(project.root, app_dir) as source:
            with TemporaryDirectory(prefix="scitex-app-") as place:
                target = Path(place) / Path(app_dir).name
                budget = _Budget()
                _copy(source, target, budget, 0)
                if len(Path(app_dir).parts) > 1:
                    _copy_beside(project.root, app_dir, Path(place), budget)
                yield target
    except FileNotFoundError:
        raise AccessError("This project has no such app folder.", 404) from None


def _copy_beside(root, app_dir: str, place: Path, budget: _Budget) -> None:
    """:data:`BESIDE` from the folder above the app, plain files only."""
    with files_below.open_folder_below(root, str(Path(app_dir).parent)) as above:
        for name in BESIDE:
            try:
                info = os.stat(name, dir_fd=above, follow_symlinks=False)
            except FileNotFoundError:
                continue
            if stat.S_ISREG(info.st_mode):
                _copy_file(above, name, place / name, budget)


class _Budget:
    def __init__(self) -> None:
        self.entries, self.bytes = MAX_ENTRIES, MAX_BYTES

    def take(self, *, entries: int = 0, size: int = 0) -> None:
        self.entries -= entries
        self.bytes -= size
        if self.entries < 0 or self.bytes < 0:
            raise AccessError("This folder is too large for an app.", 413)


def _copy_file(source: int, name: str, target: Path, budget: _Budget) -> None:
    with files_below.open_file_below(source, name) as stream:
        with target.open("wb") as copy:
            while chunk := stream.read(1 << 20):
                budget.take(size=len(chunk))
                copy.write(chunk)


def _copy(source: int, target: Path, budget: _Budget, depth: int) -> None:
    if depth > MAX_DEPTH:
        raise AccessError("This folder is too deep for an app.", 413)
    target.mkdir()
    for name in sorted(os.listdir(source)):
        if name in SKIPPED:
            continue
        budget.take(entries=1)
        info = os.stat(name, dir_fd=source, follow_symlinks=False)
        if stat.S_ISDIR(info.st_mode):
            with files_below.open_folder_below(source, name) as below:
                _copy(below, target / name, budget, depth + 1)
        elif stat.S_ISREG(info.st_mode):
            _copy_file(source, name, target / name, budget)
        else:
            raise AccessError(f"“{name}” is a link. An app needs the file itself.", 403)


__all__ = ["app_copy", "create", "open_project"]
