"""Where a project file came from, as recorded beside it: for a source line a program writes.

An app keeps a ``source.json`` in the folder of a material (the record
:mod:`scitex_sdk.grades` reads too). It tells an origin in one of two ways:

* **fetched**: the app downloaded one file itself and recorded ``url``,
  ``file`` and ``sha256``, with ``publisher``, ``title`` and ``attribution``
  where known. This holds for that file only, and only while its bytes are the
  recorded ones: another file in the folder did not come from the publisher.
* **stated**: a person said where the material came from, ``origin: {text,
  stated_by, stated_at}``. This holds for everything in the folder.

Anything else is no origin, and :func:`origin_of` says ``None``: a wrong source
under a chart is worse than none. ::

    from scitex_sdk.origins import origin_of

    origin = origin_of(project.root, "data/statistics/jobs/2026-09.pdf")
    if origin is not None:
        draw_below_the_chart(origin.text)

The record is a project file, which any program in the workspace can write. So
the texts are plain text of limited length, without control characters: escape
them as any other user text. An origin proves nothing about who may see a file.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath

from .files_below import Root, open_file_below
from .grades import SOURCE_RECORD

__all__ = ["MAX_TEXT", "Origin", "origin_of"]

#: Longest text of an origin, in characters.
MAX_TEXT = 300
_MAX_RECORD_BYTES = 256 * 1024


@dataclass(frozen=True)
class Origin:
    """The recorded origin of one file."""

    #: One line for people. A fetched file's is the publisher's own ``attribution`` where recorded.
    text: str
    #: ``fetched`` or ``stated``.
    kind: str
    #: The address of a fetched file (http or https), else empty.
    url: str = ""
    #: Who stated it, and when, else empty.
    by: str = ""
    at: str = ""


def _line(value: object) -> str:
    if not isinstance(value, str):
        return ""
    # Cc control, Cf format (direction marks can reverse what is read), Cs lone surrogates
    shown = "".join(" " if unicodedata.category(c) in {"Cc", "Cf", "Cs"} else c for c in value)
    return " ".join(shown.split())[:MAX_TEXT].rstrip()


def _record(root: Root, folder: PurePosixPath) -> Mapping | None:
    """The folder's record; ``None`` without one. One that cannot be read is empty."""
    try:
        with open_file_below(root, str(folder / SOURCE_RECORD)) as stream:
            data = stream.read(_MAX_RECORD_BYTES + 1)
    except FileNotFoundError:
        return None
    if len(data) > _MAX_RECORD_BYTES:
        return {}
    try:
        found = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        return {}
    return found if isinstance(found, Mapping) else {}


def _fetched(root: Root, name: PurePosixPath, folder: PurePosixPath, record: Mapping) -> Origin | None:
    url, file, digest = record.get("url"), record.get("file"), record.get("sha256")
    if not all(isinstance(value, str) and value for value in (url, file, digest)):
        return None
    same = unicodedata.normalize("NFC", file) == unicodedata.normalize("NFC", str(name.relative_to(folder)))
    if not same or not url.startswith(("https://", "http://")) or url != _line(url):
        return None
    whole = hashlib.sha256()
    with open_file_below(root, str(name)) as stream:
        while block := stream.read(1 << 20):
            whole.update(block)
    if whole.hexdigest() != digest.lower():
        return None
    known = " ".join(filter(None, (_line(record.get("publisher")), _line(record.get("title")))))
    return Origin(text=_line(record.get("attribution")) or known[:MAX_TEXT] or url, kind="fetched", url=url)


def origin_of(root: Root, name: str) -> Origin | None:
    """The recorded origin of the project file *name*, or ``None``.

    The nearest folder with a ``source.json`` decides, from the file's own
    folder upwards; the project's root itself is not a material's folder.

    Raises:
        AccessError: *name* leaves the project, or a link is on the way.
        FileNotFoundError: there is no such file.
    """
    with open_file_below(root, name):
        pass  # refuses what is not a file of the project, before anything is said about it
    path = PurePosixPath(name)
    if path.name == SOURCE_RECORD:
        return None
    for folder in path.parents:
        if folder == PurePosixPath("."):
            return None
        record = _record(root, folder)
        if record is None:
            continue
        if record.get("url"):  # fetched: a statement never stands in for a file that changed
            return _fetched(root, path, folder, record)
        stated = record.get("origin")
        if isinstance(stated, Mapping) and (text := _line(stated.get("text"))):
            return Origin(text=text, kind="stated", by=_line(stated.get("stated_by")), at=_line(stated.get("stated_at")))
        return None
    return None
