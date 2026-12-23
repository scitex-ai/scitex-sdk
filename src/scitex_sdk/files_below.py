"""Files below one folder, reached without following a link.

A project belongs to its user, whose own programs may change it while an app
works in it. So the folders are opened one by one from the root (``openat``
with ``O_NOFOLLOW``) and every step works on the open folder: what was checked
is what is used.

    from scitex_sdk.files_below import read_below, write_below
    from scitex_sdk.host import project_access

    project = project_access(request, write=True)
    write_below(project.root, "paper/main.tex", text.encode(), parents=True)
    data = read_below(project.root, "paper/main.tex")

``root`` is trusted and must be a real folder itself, as ``ProjectAccess.root``
is; ``name`` may come from a request. :class:`~scitex_sdk.host.AccessError`
(403) refuses an absolute name, ``..``, a link on the way or at the end, and
anything that is not a regular file. A missing file is ``FileNotFoundError``.

Quota and permission stay with the caller: see
:func:`scitex_sdk.host.require_storage_write`. These functions need a POSIX
system; elsewhere they raise :class:`~scitex_sdk.host.CapabilityUnavailable`
rather than work with a weaker check.
"""

from __future__ import annotations

import errno
import os
import stat
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Union

from .host import AccessError, CapabilityUnavailable

#: A folder by its path, or as the descriptor ``open_folder_below`` gives.
Root = Union[str, Path, int]

_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_FOLDER = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | _NOFOLLOW | _CLOEXEC
# O_NONBLOCK: opening a pipe that nobody writes to must not wait.
_FILE = _NOFOLLOW | getattr(os, "O_NONBLOCK", 0) | _CLOEXEC
_NEW = os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW | _CLOEXEC
_SUPPORTED = (
    bool(_NOFOLLOW)
    and {
        os.open,
        os.mkdir,
        os.stat,
        os.unlink,
        os.rename,
    }
    <= os.supports_dir_fd
)


def _refused(reason: str) -> AccessError:
    return AccessError(reason, 403)


def _parts(name: str) -> tuple[str, ...]:
    if not isinstance(name, str) or not name.strip() or "\0" in name:
        raise _refused("A file name is required")
    pure = PurePosixPath(name)
    if pure.is_absolute() or not pure.parts or ".." in pure.parts:
        raise _refused("File must be inside this folder")
    return pure.parts


def _open(name, flags: int, folder: int | None = None, mode: int = 0o666) -> int:
    """``os.open`` where a link (or a file in place of a folder) is a refusal."""
    try:
        return os.open(name, flags, mode, dir_fd=folder)
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR, errno.EMLINK):
            raise _refused("File must not be reached through a link") from exc
        if exc.errno in (errno.EISDIR, errno.ENXIO):
            raise _refused("Only regular files can be used") from exc
        raise


@contextmanager
def _folder(root: Root, names: Sequence[str], parents: bool = False) -> Iterator[int]:
    """The folder ``names`` below ``root`` as an open descriptor."""
    if not _SUPPORTED:
        raise CapabilityUnavailable("This system cannot open files below a folder")
    current = os.dup(root) if isinstance(root, int) else _open(root, _FOLDER)
    try:
        for name in names:
            if parents:
                try:
                    os.mkdir(name, dir_fd=current)
                except FileExistsError:
                    pass
                else:
                    _give_to_owner(current, name)
            below = _open(name, _FOLDER, current)
            os.close(current)
            current = below
        yield current
    finally:
        os.close(current)


def _give_to_owner(folder: int, name: str) -> None:
    """What a root process makes belongs to the owner of the folder it is in."""
    if os.geteuid() == 0:
        info = os.fstat(folder)
        os.chown(name, info.st_uid, info.st_gid, dir_fd=folder, follow_symlinks=False)


def _look(folder: int, name: str) -> os.stat_result | None:
    """What ``name`` is; ``None`` when there is nothing. A link is refused."""
    try:
        info = os.stat(name, dir_fd=folder, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode):
        raise _refused("File must not be reached through a link")
    return info


def _regular(info: os.stat_result) -> None:
    if not stat.S_ISREG(info.st_mode):
        raise _refused("Only regular files can be used")


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view) :]


@contextmanager
def open_folder_below(root: Root, name: str) -> Iterator[int]:
    """The folder ``name`` below ``root``, open: usable as ``dir_fd`` and as root."""
    with _folder(root, _parts(name)) as folder:
        yield folder


@contextmanager
def open_file_below(root: Root, name: str) -> Iterator[BinaryIO]:
    """The regular file ``name`` below ``root``, open for reading bytes."""
    *folders, last = _parts(name)
    with _folder(root, folders) as folder:
        fd = _open(last, os.O_RDONLY | _FILE, folder)
    try:
        _regular(os.fstat(fd))
        stream = open(fd, "rb")
    except BaseException:
        os.close(fd)
        raise
    with stream:
        yield stream


def read_below(root: Root, name: str) -> bytes:
    """The bytes of the regular file ``name`` below ``root``."""
    with open_file_below(root, name) as stream:
        return stream.read()


def write_below(
    root: Root, name: str, data: bytes, *, parents: bool = False
) -> None:
    """Put ``data`` at ``name`` in one step: readers see the old file or the new.

    A replaced file keeps its rights. ``parents=True`` makes missing folders.
    """
    *folders, last = _parts(name)
    with _folder(root, folders, parents) as folder:
        before = _look(folder, last)
        if before is not None:
            _regular(before)
        unfinished = f".writing-{uuid.uuid4().hex}"
        fd = _open(unfinished, _NEW, folder)
        try:
            try:
                _write_all(fd, data)
                if before is None:
                    _give_to_owner(folder, unfinished)
                else:
                    if os.geteuid() == 0:
                        os.fchown(fd, before.st_uid, before.st_gid)
                    os.fchmod(fd, stat.S_IMODE(before.st_mode))
                os.fsync(fd)
            finally:
                os.close(fd)
            # Replaces the entry itself: a link put here meanwhile goes away.
            os.replace(unfinished, last, src_dir_fd=folder, dst_dir_fd=folder)
        except BaseException:
            try:
                os.unlink(unfinished, dir_fd=folder)
            except FileNotFoundError:
                pass
            raise


def append_below(
    root: Root, name: str, text: str, *, parents: bool = False
) -> None:
    """Add ``text`` (UTF-8) at the end of ``name``, which is made if missing."""
    *folders, last = _parts(name)
    with _folder(root, folders, parents) as folder:
        try:
            fd = _open(last, os.O_WRONLY | os.O_APPEND | _FILE, folder)
        except FileNotFoundError:
            # Not O_EXCL: another request may make the same file right now.
            fd = _open(last, os.O_WRONLY | os.O_APPEND | os.O_CREAT | _FILE, folder)
            _give_to_owner(folder, last)
        try:
            _regular(os.fstat(fd))
            _write_all(fd, text.encode("utf-8"))
        finally:
            os.close(fd)


def exists_below(root: Root, name: str) -> bool:
    """Whether a file or folder ``name`` is there. A link is refused, not False."""
    *folders, last = _parts(name)
    try:
        with _folder(root, folders) as folder:
            return _look(folder, last) is not None
    except FileNotFoundError:
        return False


def remove_below(root: Root, name: str) -> None:
    """Delete the regular file ``name`` below ``root``."""
    *folders, last = _parts(name)
    with _folder(root, folders) as folder:
        info = _look(folder, last)
        if info is None:
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), name)
        _regular(info)
        os.unlink(last, dir_fd=folder)


def make_folder_below(root: Root, name: str) -> None:
    """Make the new folder ``name``; ``FileExistsError`` when the name is taken."""
    *folders, last = _parts(name)
    with _folder(root, folders) as folder:
        os.mkdir(last, dir_fd=folder)
        _give_to_owner(folder, last)


__all__ = [
    "append_below",
    "exists_below",
    "make_folder_below",
    "open_file_below",
    "open_folder_below",
    "read_below",
    "remove_below",
    "write_below",
]
