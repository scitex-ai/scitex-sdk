"""Confidentiality metadata stored beside a source material."""

import json
from pathlib import Path

import scitex_logging as slogging

from . import levels as _level_policy
from .levels import _of_material, highest, rank

logger = slogging.getLogger("scitex_sdk.grades")

SOURCE_RECORD = "source.json"
RECORD_FIELD = "confidentiality"


def stated_grade(text: str) -> str | None:
    """The grade a ``source.json``'s text states; ``None`` when it states none.

    Text that cannot be read, or states something that is not a grade, is
    :func:`highest`.
    """
    try:
        record = json.loads(text)
    except ValueError:
        return highest()
    if not isinstance(record, dict):
        return highest()
    stated = record.get(RECORD_FIELD)
    if stated in (None, ""):
        return None
    return stated if stated in _level_policy._scale.ids else highest()


def grade_in_record(path: Path) -> str | None:
    """The grade the record at *path* states; ``None`` without one."""
    try:
        text = path.read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError) as exc:
        logger.warning("source record %s unreadable, failing closed: %s", path, exc)
        return highest()
    return stated_grade(text)


def strictest(*grades: str | None) -> str | None:
    """The highest of *grades*, ``None`` left out."""
    return max(
        (_of_material(grade) for grade in grades if grade), key=rank, default=None
    )
