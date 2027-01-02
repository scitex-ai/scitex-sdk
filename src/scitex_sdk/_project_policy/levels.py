"""Confidentiality levels and the active host scale."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cached_property
from types import MappingProxyType

SCALE = range(1, 9)


#: An id is a value of a host's API as well (rule API-F001, ``app.api_rules``).
_LEVEL_ID = re.compile(r"[a-z0-9]+(_[a-z0-9]+)*")


class LevelsError(ValueError):
    """The host's definition of its levels is not usable."""


@dataclass(frozen=True)
class Level:
    """One step of the scale: its id, its number, and its name for people per language."""

    id: str
    level: int
    names: Mapping[str, str]

    def name(self, language: str | None = None) -> str:
        """The name in *language* (``ja-JP`` finds ``ja``), else English, else the first."""
        wanted = (language or "").lower().replace("_", "-").split("-")[0]
        return (
            self.names.get(wanted)
            or self.names.get("en")
            or next(iter(self.names.values()))
        )


@dataclass(frozen=True)
class _Scale:
    """The levels in force, lowest to highest. Replaced as a whole, never changed."""

    levels: tuple[Level, ...]
    unmarked: str

    @cached_property
    def ids(self) -> tuple[str, ...]:
        return tuple(level.id for level in self.levels)


_THREE = _Scale(
    (
        Level("public", 1, {"en": "public", "ja": "公開"}),
        Level("internal", 4, {"en": "internal", "ja": "内部のみ"}),
        Level("confidential", 8, {"en": "confidential", "ja": "機密"}),
    ),
    "internal",
)
_scale = _THREE


def _scale_from(definition, unmarked: str | None) -> _Scale:
    if isinstance(definition, (str, bytes, Mapping)) or not isinstance(
        definition, Iterable
    ):
        raise LevelsError(
            "levels: expected a list, lowest to highest, of {id, level, names}"
        )
    found = []
    for number, raw in enumerate(definition, start=1):
        if not isinstance(raw, Mapping) or set(raw) != {"id", "level", "names"}:
            raise LevelsError(
                f"level {number}: needs exactly 'id', 'level' and 'names'"
            )
        level, step, names = raw["id"], raw["level"], raw["names"]
        if not isinstance(level, str) or not _LEVEL_ID.fullmatch(level):
            raise LevelsError(
                f"level {number}: id {level!r} is not lower-case letters and digits, joined by single _"
            )
        if level.replace("_", "").isdigit():
            raise LevelsError(
                f"level {number}: id {level!r} would be taken for a step; it needs a letter"
            )
        if type(step) is not int or step not in SCALE:
            raise LevelsError(
                f"level {number} ({level}): {step!r} is not a step from {SCALE[0]} to {SCALE[-1]}"
            )
        if found and step <= found[-1].level:
            raise LevelsError(
                f"level {number} ({level}): {step} does not come after {found[-1].level}"
            )
        if (
            not isinstance(names, Mapping)
            or not names
            or not all(
                isinstance(x, str) and x.strip() for pair in names.items() for x in pair
            )
        ):
            raise LevelsError(
                f"level {number} ({level}): needs a name for at least one language"
            )
        found.append(
            Level(
                level, step, MappingProxyType({k.lower(): v for k, v in names.items()})
            )
        )
    ids = [level.id for level in found]
    if len(ids) < 2:
        raise LevelsError("levels: at least two are needed")
    if len(set(ids)) != len(ids):
        raise LevelsError(f"levels: an id occurs twice in {', '.join(ids)}")
    if found[0].level != SCALE[0]:
        raise LevelsError(
            f"levels: step {SCALE[0]}, which may go to anyone, needs a name"
        )
    unmarked = ids[1] if unmarked is None else unmarked
    if unmarked not in ids:
        raise LevelsError(f"unmarked level {unmarked!r} is not one of {', '.join(ids)}")
    if unmarked == ids[0]:
        raise LevelsError(
            f"unmarked material cannot be {unmarked!r}: any AI may receive the lowest level"
        )
    return _Scale(tuple(found), unmarked)


def use_levels(definition=None, *, unmarked: str | None = None) -> tuple[Level, ...]:
    """Set the levels of this process, for a host at start-up; the levels now in force.

    *definition* names the steps of :data:`SCALE` the host uses, lowest to
    highest, as a JSON setting may hold them. Step 1 has to be there; others may
    be left out, and be named later without moving the rest::

        [{"id": "open", "level": 1, "names": {"en": "Open", "ja": "公開"}},
         {"id": "staff", "level": 5, "names": {"en": "Staff only", "ja": "職員まで"}}]

    *unmarked* is the level of a material nobody graded: the second when left
    out, and never the lowest. ``None`` for *definition*: the three of old.
    Every process of a host has to make the same call.

    An id is lower-case letters and digits, joined by single ``_``, with at least
    one letter: APIs carry it as a value, and a threshold may also be a number.
    Keep an id once it is in use, and change only its names: a project's grades
    file with an id the host no longer has closes the whole project, and a record
    with one counts as the highest.

    Raises:
        LevelsError: the definition is not usable. Nothing has changed then, and
            a host should not start: the levels in force are not the ones it wants.
    """
    global _scale
    if definition is None:
        if unmarked is not None:
            raise LevelsError("an unmarked level needs the levels it belongs to")
        _scale = _THREE
    else:
        _scale = _scale_from(definition, unmarked)
    return _scale.levels


def levels() -> tuple[Level, ...]:
    """The levels in force, lowest to highest."""
    return _scale.levels


def lowest() -> str:
    """The level any AI may receive, and the clearance of one without a stated clearance."""
    return _scale.ids[0]


def unmarked() -> str:
    """The level of a material nobody graded."""
    return _scale.unmarked


def highest() -> str:
    """The level of whatever cannot be read or is not known."""
    return _scale.ids[-1]


def level_at(step: int) -> str:
    """The id of the highest level of this host that is not above *step*.

    For a threshold that travels between hosts as a number, for example in an
    agent's definition: 5 is ``internal`` where the host names 1, 4 and 8.
    Never more than the number allows.
    """
    if type(step) is not int or step not in SCALE:
        raise ValueError(f"{step!r} is not a step from {SCALE[0]} to {SCALE[-1]}")
    return [level.id for level in _scale.levels if level.level <= step][-1]


def level_name(grade: str, language: str | None = None) -> str:
    """The name of a level for people; the id itself when the host does not know it."""
    return next(
        (level.name(language) for level in _scale.levels if level.id == grade), grade
    )


#: Read at each use (``grades.GRADES``). ``from ... import GRADES`` keeps the levels of
#: that moment, so a host with its own levels calls the functions instead.
_OLD_NAMES = {
    "GRADES": lambda: _scale.ids,
    "DEFAULT_GRADE": unmarked,
    "FAIL_CLOSED_GRADE": highest,
}


def __getattr__(name: str):
    if name in _OLD_NAMES:
        return _OLD_NAMES[name]()
    raise AttributeError(f"module 'scitex_sdk.grades' has no attribute {name!r}")


def rank(grade: str) -> int:
    """The grade's step on :data:`SCALE`; ValueError for one the host does not know."""
    for level in _scale.levels:
        if level.id == grade:
            return level.level
    raise ValueError(f"unknown grade {grade!r}; one of {', '.join(_scale.ids)}")


def _of_material(grade: str) -> str:
    """*grade*, or the highest when the host does not know it."""
    return grade if grade in _scale.ids else highest()


def may_receive(clearance: str, grade: str) -> bool:
    """True when a destination cleared for *clearance* may receive *grade*.

    A level the host does not know opens nothing: as a clearance it is the
    lowest, on a material the highest.
    """
    cleared = clearance if clearance in _scale.ids else lowest()
    return rank(_of_material(grade)) <= rank(cleared)
