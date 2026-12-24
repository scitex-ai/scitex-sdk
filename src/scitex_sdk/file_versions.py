"""Saving a file without overwriting somebody else's change.

An app gives a file's version out together with its content and takes it back
with the save. A save on an outdated version writes nothing::

    from scitex_sdk.file_versions import (
        FileChanged, file_changed_body, file_version, save_below, update_below,
    )
    from scitex_sdk.files_below import read_below

    data = read_below(project.root, "paper/main.tex")
    answer = {"content": data.decode(), "version": file_version(data)}

    try:
        version = save_below(project.root, name, new_data, expected=sent_version)
    except FileChanged as changed:
        return JsonResponse(file_changed_body(changed), status=changed.status)

A list that several people or programs add to (comments, a bibliography) needs
no refusal: :func:`update_below` reads the newest state itself::

    update_below(project.root, "refs.bib", lambda old: (old or b"") + entry)

Comparing alone is not enough, since two saves can compare at the same moment.
Both functions therefore lock the file's FOLDER from the comparison until the
file is written, with ``flock`` on the open folder: no lock file in the project,
and the system releases the lock when a process dies. They wait at most
:data:`LOCK_WAIT_SECONDS`, then raise :class:`FileBusy`.

Limits:

* A program that writes without these functions is not stopped by the lock. The
  next save notices its change, because the version differs.
* ``flock`` on a folder of a network file system (NFS, SMB, sshfs) may hold on
  the one machine only and say nothing. Processes on several machines that save
  in the same folder are then compared, but not kept apart.
* Names are treated as in :mod:`scitex_sdk.files_below`: no link is followed.
  Systems without ``flock`` get
  :class:`~scitex_sdk.host.CapabilityUnavailable`.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import random
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional, Union

from .files_below import (
    _FILE,
    _FOLDER,
    Root,
    _folder,
    _open,
    _parts,
    _regular,
    open_file_below,
    read_below,
    write_below,
)
from .host import AccessError, CapabilityUnavailable

try:
    import fcntl
except ImportError:  # not a POSIX system
    fcntl = None

#: The version of a file that is not there.
NO_FILE = "none"
#: How long a save waits for another one in the same folder.
LOCK_WAIT_SECONDS = 2.0
_CHUNK = 1024 * 1024
_CHANGERS = ("person", "ai", "unknown")


class FileChanged(AccessError):
    """The file is not at the version the save is based on; nothing was written.

    ``current`` is the version now (:data:`NO_FILE`: deleted or renamed),
    ``expected`` the one that was sent, ``path`` the name that was saved.
    """

    code = "file_changed"

    def __init__(self, current: str, *, expected: str = "", path: str = ""):
        super().__init__("The file changed after it was opened", 409)
        self.current = current
        self.expected = expected
        self.path = path


class FileBusy(AccessError):
    """Another save in the same folder did not end in time; nothing was written."""

    code = "file_busy"

    def __init__(self, path: str = ""):
        super().__init__("The file is being saved by somebody else, try again", 503)
        self.path = path


# ------------------------------------------------------------------ versions


def _version_of_stream(stream) -> str:
    digest = hashlib.sha256()
    while chunk := stream.read(_CHUNK):
        digest.update(chunk)
    return f"sha256:{digest.hexdigest()}"


def file_version(source: str | Path | bytes) -> str:
    """The version of a file, by its path or by the bytes read from it.

    ``"sha256:<hex>"`` of the bytes as they are on disk, ``"none"`` when there
    is no file. A ``str`` is always a path. The path is trusted; for a name
    from a request use :func:`version_below`.
    """
    if isinstance(source, bytes):
        return f"sha256:{hashlib.sha256(source).hexdigest()}"
    try:
        fd = _open(source, os.O_RDONLY | _FILE)
    except FileNotFoundError:
        return NO_FILE
    try:
        _regular(os.fstat(fd))
        with open(fd, "rb", closefd=False) as stream:
            return _version_of_stream(stream)
    finally:
        os.close(fd)


def version_below(root: Root, name: str) -> str:
    """The version of the file ``name`` below ``root``; ``"none"`` without one."""
    try:
        with open_file_below(root, name) as stream:
            return _version_of_stream(stream)
    except FileNotFoundError:
        return NO_FILE


def combined_version(versions: Mapping[str, str]) -> str:
    """One version for a thing made of several files: ``{name: version}``.

    The order does not matter. Name the same files each time, also those that
    are not there (``"none"``); when none of them is, the answer is ``"none"``.
    """
    if all(version == NO_FILE for version in versions.values()):
        return NO_FILE
    return file_version(json.dumps(sorted(versions.items())).encode("ascii"))


# -------------------------------------------------------------------- saving


@contextmanager
def _locked(folder: int, name: str) -> Iterator[None]:
    """The open ``folder``, locked for this caller alone."""
    if fcntl is None:
        raise CapabilityUnavailable("This system cannot lock a folder")
    # Opened anew: a lock belongs to one opening, and a copied descriptor
    # would share the lock of whoever else uses the caller's.
    own = _open(".", _FOLDER, folder)
    try:
        until = time.monotonic() + LOCK_WAIT_SECONDS
        while True:
            try:
                fcntl.flock(own, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in (errno.EAGAIN, errno.EACCES, errno.EINTR):
                    raise CapabilityUnavailable(
                        f"This file system cannot lock a folder: {exc.strerror}"
                    ) from exc
            left = until - time.monotonic()
            if left <= 0:
                raise FileBusy(name)
            time.sleep(min(left, random.uniform(0.005, 0.03)))
        try:
            yield
        finally:
            # Not left to close(): a process forked meanwhile has a copy.
            fcntl.flock(own, fcntl.LOCK_UN)
    finally:
        os.close(own)


def _change_below(
    root: Root, name: str, change: Callable[[bytes | None], bytes], parents: bool
) -> str:
    *folders, last = _parts(name)
    with _folder(root, folders, parents) as folder, _locked(folder, name):
        try:
            old = read_below(folder, last)
        except FileNotFoundError:
            old = None
        new = change(old)
        if not isinstance(new, bytes):
            raise TypeError(f"bytes are saved, not {type(new).__name__}")
        if new != old:
            write_below(folder, last, new)
        return file_version(new)


def save_below(
    root: Root, name: str, data: bytes, *, expected: str, parents: bool = False
) -> str:
    """Save ``data`` at ``name`` if the file still has the version ``expected``.

    Returns the new version. ``expected="none"`` makes a new file and refuses a
    taken name; ``parents=True`` then makes missing folders.

    A caller must expect ``AccessError`` (``FileChanged`` and ``FileBusy`` are
    such, and neither an ``OSError`` nor a ``ValueError``),
    ``CapabilityUnavailable`` and ``OSError``. After each the file is as it was.

    Raises:
        FileChanged: the file has another version; nothing was written.
        FileBusy: another save in this folder did not end in time.
    """
    if not isinstance(expected, str) or not expected:
        raise TypeError("expected is the version the file had when it was opened")

    def checked(old: bytes | None) -> bytes:
        current = NO_FILE if old is None else file_version(old)
        if current != expected:
            raise FileChanged(current, expected=expected, path=name)
        return data

    try:
        return _change_below(root, name, checked, parents and expected == NO_FILE)
    except FileNotFoundError:
        if expected == NO_FILE:
            raise
        # The folder went away, and the file with it.
        raise FileChanged(NO_FILE, expected=expected, path=name) from None


def update_below(
    root: Root,
    name: str,
    change: Callable[[bytes | None], bytes],
    *,
    parents: bool = False,
) -> str:
    """Read ``name``, write ``change(old)``, and return the new version.

    ``old`` is ``None`` when there is no file. The folder is locked meanwhile,
    so ``change`` must be quick, and saving in the same folder with these
    functions from inside it ends in :class:`FileBusy`. When ``change`` raises,
    nothing is written: for a thing of several files in one folder it can
    compare their :func:`combined_version` and raise :class:`FileChanged`.

    Raises:
        FileBusy: another save in this folder did not end in time.
    """
    return _change_below(root, name, change, parents)


# ------------------------------------------------------------------- answers

_SENTENCES = {
    "changed": (
        "This file was changed after you opened it. Your version was not saved.",
        "このファイルは、開いた後に変更されています。今回の内容は保存していません。",
    ),
    "gone": (
        "This file was deleted or renamed after you opened it. "
        "Your version was not saved.",
        "このファイルは、開いた後に削除されたか、名前が変わっています。"
        "今回の内容は保存していません。",
    ),
    "taken": (
        "A file with this name exists already. Your version was not saved.",
        "同じ名前のファイルがすでにあります。今回の内容は保存していません。",
    ),
    "busy": (
        "This file is being saved by somebody else. Please try again.",
        "このファイルは、ほかの保存の処理中です。もう一度お試しください。",
    ),
}


def _sentence(which: str, language: str | None) -> str:
    """The sentence in ``language``, else in the one active for this request."""
    if language is None:
        from .app.i18n import SUPPORTED_LANGUAGES, _host_language

        language = _host_language(None, dict(SUPPORTED_LANGUAGES)) or "en"
    english, japanese = _SENTENCES[which]
    return japanese if language.lower().startswith("ja") else english


def file_changed_body(
    changed: FileChanged,
    *,
    changed_by: Mapping[str, str] | None = None,
    changed_at: str | datetime | None = None,
    language: str | None = None,
) -> dict:
    """The body of the 409 answer to a save that :class:`FileChanged` refused.

    ``changed_by`` is ``{"kind": "person" | "ai" | "unknown", "name": ...}``.
    Pass it only when it is known for the current version. The sentence is in
    ``language``, by default the one active in Django, for example through
    :func:`scitex_sdk.app.i18n.localized`; without Django it is English.
    """
    by = {"kind": "unknown", "name": "", **(changed_by or {})}
    if by["kind"] not in _CHANGERS:
        raise ValueError(f"changed_by kind must be one of {_CHANGERS}")
    if isinstance(changed_at, datetime):
        changed_at = changed_at.astimezone().isoformat()
    which = "changed"
    if changed.current == NO_FILE:
        which = "gone"
    elif changed.expected == NO_FILE:
        which = "taken"
    return {
        "success": False,
        "code": changed.code,
        "error": _sentence(which, language),
        "path": changed.path,
        "your_version": changed.expected,
        "current_version": changed.current,
        "changed_by": by,
        "changed_at": changed_at,
    }


def file_busy_body(busy: FileBusy, *, language: str | None = None) -> dict:
    """The body of the 503 answer to a save that :class:`FileBusy` refused."""
    return {
        "success": False,
        "code": busy.code,
        "error": _sentence("busy", language),
        "path": busy.path,
    }


__all__ = [
    "LOCK_WAIT_SECONDS",
    "NO_FILE",
    "FileBusy",
    "FileChanged",
    "combined_version",
    "file_busy_body",
    "file_changed_body",
    "file_version",
    "save_below",
    "update_below",
    "version_below",
]
