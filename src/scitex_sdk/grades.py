"""Grades of a project's materials: which AI may receive a file's content.

One rule for every host and app: a material's grade decides whether it may go
to an AI outside the deployment or must stay inside. Standard library and
PyYAML only; no web framework.

* **Grades** are steps on one scale from 1 to 8 (:data:`SCALE`), the same
  everywhere; 1 may go to anyone. A host names the steps it uses. Without a
  word from it there are three: ``public`` (1) < ``internal`` (4) <
  ``confidential`` (8). A host with other steps or names says so once at
  start-up (:func:`use_levels`). Only the host can: a project file cannot,
  since any program in the workspace can write one. The rules here know the
  numbers and three roles: :func:`lowest` (all that an AI without a stated
  clearance gets), :func:`unmarked` (a material nobody graded) and
  :func:`highest` (whatever cannot be read, or carries a level the host does
  not know).
* **The project's rules.** ``.scitex/grades.yaml``, a project file like any other::

      grades:
        - path: sources/interviews/     # a folder: everything inside it
          grade: confidential
        - path: "*.pdf"
          grade: internal
        - path: sources/press-release.pdf
          grade: public

  The **last** rule that matches a path decides (as in ``.gitignore``), so
  list broad rules first and exceptions after. ``*`` and ``?`` are shell
  wildcards and ``*`` crosses folders; with ``exact: true`` they are part of a
  file's name, and the rule means that one name. This is the ONLY place where a material
  is graded looser than it would be without it (:func:`set_grade`), so it is
  the one file a host has to guard against its AIs.
* **Places.** An app declares where it keeps what people told it, once, beside
  its operations (``build_plugin(..., places=[Place("data/surveys",
  "confidential")])``). A host says once at start-up where ALL its apps keep
  such material (:func:`use_places`): another package's operation may name the
  same file. What an app passes to :func:`check` itself counts besides. A place
  decides where no rule does; a rule overrides a place only when it names the
  place itself or something inside it. A broader rule (``data/`` or ``*.csv``)
  was not a decision about the place: then the stricter of the two counts.
* Neither rule nor place: :func:`unmarked`.
* **A source's own record.** An app may record a grade beside a material, as
  ``confidentiality`` in the ``source.json`` of its folder. A record only ever
  makes a material STRICTER than the rules and places do: any program that
  writes project files can write a record.
* **Links** count by where they lie and by where they lead, whichever is
  stricter; one that leads out of the project has the highest grade.
* **Fails closed.** A grades file that cannot be read or does not validate
  gives every file of the project the highest grade until it is fixed. So does
  a host that cannot say at the moment where its apps keep such material.
* **Who may receive what.** An AI destination has a *clearance*, the highest
  grade it may receive. :func:`check` answers whether one file or folder may go
  to one destination, and why not. A folder carries the highest grade of
  anything inside it.

What this module cannot do: a program running in the project's own workspace
can write any project file, the grades file included. Keeping it from that is
the host's part.
"""

from __future__ import annotations

import fnmatch
import json
import logging
import os
import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path, PurePosixPath
from types import MappingProxyType

from .file_versions import update_below

logger = logging.getLogger(__name__)

__all__ = [
    "GRADES_FILE",
    "RECORD_FIELD",
    "SCALE",
    "SOURCE_RECORD",
    "GradesFileError",
    "Level",
    "LevelsError",
    "Place",
    "Refusal",
    "Rule",
    "all_public",
    "check",
    "grade_in_record",
    "grade_of",
    "grade_under",
    "highest",
    "level_at",
    "level_name",
    "levels",
    "lowest",
    "may_receive",
    "parse",
    "rank",
    "recorded_above",
    "recorded_grade",
    "render",
    "rules_of",
    "set_grade",
    "stated_grade",
    "strictest",
    "unmarked",
    "use_levels",
    "use_places",
    "with_rule",
]

GRADES_FILE = ".scitex/grades.yaml"
#: The record an app keeps beside a material, and its field for the grade.
SOURCE_RECORD = "source.json"
RECORD_FIELD = "confidentiality"
#: Most entries looked at for one answer, over all folders it reaches (more: closed).
MAX_RECORD_ENTRIES = 20_000


#: The steps there are; the first may go to anyone. An AI may read up to its own step.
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
        return self.names.get(wanted) or self.names.get("en") or next(iter(self.names.values()))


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
    if isinstance(definition, (str, bytes, Mapping)) or not isinstance(definition, Iterable):
        raise LevelsError("levels: expected a list, lowest to highest, of {id, level, names}")
    found = []
    for number, raw in enumerate(definition, start=1):
        if not isinstance(raw, Mapping) or set(raw) != {"id", "level", "names"}:
            raise LevelsError(f"level {number}: needs exactly 'id', 'level' and 'names'")
        level, step, names = raw["id"], raw["level"], raw["names"]
        if not isinstance(level, str) or not _LEVEL_ID.fullmatch(level):
            raise LevelsError(
                f"level {number}: id {level!r} is not lower-case letters and digits, joined by single _"
            )
        if level.replace("_", "").isdigit():
            raise LevelsError(f"level {number}: id {level!r} would be taken for a step; it needs a letter")
        if type(step) is not int or step not in SCALE:
            raise LevelsError(f"level {number} ({level}): {step!r} is not a step from {SCALE[0]} to {SCALE[-1]}")
        if found and step <= found[-1].level:
            raise LevelsError(f"level {number} ({level}): {step} does not come after {found[-1].level}")
        if (
            not isinstance(names, Mapping)
            or not names
            or not all(isinstance(x, str) and x.strip() for pair in names.items() for x in pair)
        ):
            raise LevelsError(f"level {number} ({level}): needs a name for at least one language")
        found.append(Level(level, step, MappingProxyType({k.lower(): v for k, v in names.items()})))
    ids = [level.id for level in found]
    if len(ids) < 2:
        raise LevelsError("levels: at least two are needed")
    if len(set(ids)) != len(ids):
        raise LevelsError(f"levels: an id occurs twice in {', '.join(ids)}")
    if found[0].level != SCALE[0]:
        raise LevelsError(f"levels: step {SCALE[0]}, which may go to anyone, needs a name")
    unmarked = ids[1] if unmarked is None else unmarked
    if unmarked not in ids:
        raise LevelsError(f"unmarked level {unmarked!r} is not one of {', '.join(ids)}")
    if unmarked == ids[0]:
        raise LevelsError(f"unmarked material cannot be {unmarked!r}: any AI may receive the lowest level")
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
    return next((level.name(language) for level in _scale.levels if level.id == grade), grade)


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
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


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


class GradesFileError(ValueError):
    """The project's grades file does not validate."""


@dataclass(frozen=True)
class Rule:
    path: str
    grade: str
    #: ``path`` is a name, not a pattern: ``report[1].pdf`` is that file alone.
    exact: bool = False

    @cached_property
    def pattern(self) -> str:
        return _key(self.path)

    def matches(self, relative: str) -> bool:
        return self.matches_key(_key(relative))

    def matches_key(self, key: str) -> bool:
        """:meth:`matches` for a path already in the form it is compared in."""
        if key == self.pattern or key.startswith(self.pattern + "/"):
            return True
        return not self.exact and fnmatch.fnmatchcase(key, self.pattern)

    def lies_inside(self, folder: str) -> bool:
        """True when the rule names something inside *folder*."""
        folder = _key(folder)
        return folder == "" or self.pattern.startswith(folder + "/")

    def may_reach_into(self, folder: str) -> bool:
        """True when a wildcard rule could match something named under *folder*."""
        if self.exact:
            return False
        pattern, inside = self.pattern, _key(folder) + "/"
        fixed = pattern[: min((pattern.index(c) for c in "*?[" if c in pattern), default=0)]
        if not fixed:  # "*.csv" matches a file by its real name as well; "*/x/*.csv" may not
            return any(c in pattern for c in "*?[") and "/" in pattern
        return fixed.startswith(inside) or inside.startswith(fixed)


@dataclass(frozen=True)
class Place:
    """A project folder (or file) an app declares a grade for, e.g. where it keeps answers."""

    path: str
    grade: str

    def __post_init__(self):
        # An app is written before it meets its host, so the three of old are always known.
        if self.grade not in _THREE.ids:
            rank(self.grade)
        parts = PurePosixPath(self.path).parts
        if not self.path.strip("/") or ".." in parts or any(c in self.path for c in "*?["):
            raise ValueError(f"place {self.path!r} is not a plain path inside the project")

    @property
    def counts_as(self) -> str:
        """The place's grade on this host.

        Where the host has no level of that name, the three of old are known by
        their step: the host's lowest level that is not below it.
        """
        if self.grade in _scale.ids or self.grade not in _THREE.ids:
            return _of_material(self.grade)
        step = next(level.level for level in _THREE.levels if level.id == self.grade)
        return next((level.id for level in _scale.levels if level.level >= step), highest())

    @cached_property
    def folder(self) -> str:
        return _key(self.path)

    def holds(self, relative: str) -> bool:
        """True for the place itself and everything inside it."""
        return self.holds_key(_key(relative))

    def holds_key(self, key: str) -> bool:
        """:meth:`holds` for a path already in the form it is compared in."""
        return key == self.folder or key.startswith(self.folder + "/")

    def named_by(self, rule: Rule) -> bool:
        """True when *rule* names the place or something inside it."""
        return self.holds_key(rule.pattern)


def parse(text: str) -> tuple[Rule, ...]:
    """The rules of a grades file's text; :class:`GradesFileError` if invalid."""
    import yaml

    try:
        data = yaml.safe_load(text) if text.strip() else {}
    except yaml.YAMLError as exc:
        raise GradesFileError(f"not YAML: {exc}") from exc
    data = data or {}
    if not isinstance(data, dict) or not isinstance(data.get("grades", []), list):
        raise GradesFileError("expected 'grades:' with a list of {path, grade}")
    rules = []
    for number, raw in enumerate(data.get("grades") or [], start=1):
        if not isinstance(raw, dict) or not isinstance(raw.get("path"), str):
            raise GradesFileError(f"rule {number}: needs a 'path' text")
        path = raw["path"].strip()
        if not path.strip("/") or ".." in PurePosixPath(path).parts:
            raise GradesFileError(
                f"rule {number}: path {path!r} is not inside the project"
            )
        grade = raw.get("grade")
        if grade not in _scale.ids:
            raise GradesFileError(
                f"rule {number}: grade {grade!r} is not one of {', '.join(_scale.ids)}"
            )
        exact = raw.get("exact", False)
        if not isinstance(exact, bool):
            raise GradesFileError(f"rule {number}: 'exact' is true or false")
        rules.append(Rule(path, grade, exact))
    return tuple(rules)


#: Where the host's apps keep confidential material (:func:`use_places`).
_host_places: Callable[[], Iterable[Place] | None] | None = None


def use_places(provider: Callable[[], Iterable[Place] | None] | None = None) -> None:
    """Name the places of all the host's apps, for a host at start-up.

    *provider* is asked at every answer of this module, so it should remember
    what it found. The places it returns count besides the ones a caller passes:
    an app that asks :func:`check` itself then keeps the places of every other
    app, too. ``None``, or an error, means that the host cannot say it at the
    moment: every material counts as :func:`highest`, no project is public and
    :func:`set_grade` writes nothing. That is not the same as no places, ``()``.

    Without a provider (no host, or an older one) only the passed places count.
    Every process of a host has to make the same call.
    """
    global _host_places
    _host_places = provider


def _with_the_hosts(places) -> tuple[Place, ...] | None:
    """*places* and the host's; ``None`` while the host cannot name its own."""
    if _host_places is None:
        return tuple(places)
    try:
        found = _host_places()
    except Exception:
        logger.exception("the host cannot name the places of its apps, failing closed")
        return None
    return None if found is None else tuple(dict.fromkeys((*places, *found)))


def all_public(root: Path | None, *, places=()) -> bool:
    """Whether every file of the project at *root* may go to anybody.

    By its rules, *places*, records and links, as :func:`check` decides; ``.git``
    is left out. A project without rules is :func:`unmarked`, so not public.
    """
    known = _with_the_hosts(places)
    if root is None or known is None or not rules_of(root):
        return False
    return _reachable_grade(root, "", known, whole_project=True) == lowest()


def rules_of(root: Path) -> tuple[Rule, ...] | None:
    """The project's rules; ``None`` when its grades file is unreadable or invalid.

    Parsed once per version of the file (its path, inode, mtime and size),
    so a listing of many files reads it once. Two quick writes can share an mtime.
    """
    target = Path(root) / GRADES_FILE
    try:
        stat = target.stat()
    except FileNotFoundError:
        return ()
    except OSError as exc:
        logger.warning("grades file %s unreadable, failing closed: %s", target, exc)
        return None
    if not target.is_file():
        return None
    version = (stat.st_ino, stat.st_mtime_ns, stat.st_size)
    return _rules_of_version(str(target), version, _scale.ids)


@lru_cache(maxsize=256)
def _rules_of_version(target: str, _version: tuple[int, ...], _ids: tuple[str, ...]):
    try:
        return parse(Path(target).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, GradesFileError) as exc:
        logger.warning("grades file %s refused, failing closed: %s", target, exc)
        return None


def _normal(relative: str) -> str:
    """``a/b`` for ``/a/b/``, ``./a/b`` or ``a//b``; ``""`` for the project root."""
    text = str(PurePosixPath(relative.strip().strip("/") or "."))
    return "" if text == "." else text


def _key(relative: str) -> str:
    """A path as it is compared: one spelling for names composed or decomposed (macOS)."""
    return unicodedata.normalize("NFC", _normal(relative))


def grade_of(root: Path, relative: str, *, folder: bool = False, places=()) -> str:
    """The grade of one project-relative path (a folder: its highest inside)."""
    return grade_under(rules_of(root), relative, folder=folder, places=places)


def grade_under(rules, relative: str, *, folder: bool = False, places=()) -> str:
    """The grade *rules* and *places* give a path (``None`` rules: the file failed, so closed).

    From the names alone; :func:`check` also looks at what a folder holds.
    """
    known = _with_the_hosts(places)
    if known is None:
        return highest()
    return _grade_under(rules, relative, folder, known)


def _grade_under(rules, relative: str, folder: bool, places) -> str:
    """:func:`grade_under` with *places* being all there are."""
    if rules is None:
        return highest()
    relative = _key(relative)
    decided = None
    for rule in rules:
        if relative and rule.matches_key(relative):
            decided = rule
    grade = _of_material(decided.grade) if decided else unmarked()
    here = [place for place in places if place.holds_key(relative)]
    if here and decided is None:
        grade = strictest(*(place.counts_as for place in here))
    elif here:
        grade = strictest(
            grade, *(place.counts_as for place in here if not place.named_by(decided))
        )
    if folder:
        inside = [rule.grade for rule in rules if rule.lies_inside(relative)]
        inside += [
            _grade_under(rules, place.path, False, places)
            for place in places
            if relative == "" or place.folder.startswith(relative + "/")
        ]
        grade = strictest(grade, *inside)
    return grade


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
    return stated if stated in _scale.ids else highest()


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
    return max((_of_material(grade) for grade in grades if grade), key=rank, default=None)


def recorded_above(root: Path, folder: str) -> str | None:
    """The strictest grade recorded in *folder* or a folder it lies in.

    *folder* is project-relative and need not exist.
    """
    parts = PurePosixPath(_normal(folder)).parts
    return strictest(
        *(
            grade_in_record(Path(root).joinpath(*parts[:depth]) / SOURCE_RECORD)
            for depth in range(len(parts) + 1)
        )
    )


def recorded_grade(root: Path, relative: str) -> str | None:
    """The strictest grade recorded for a path in ``source.json`` files.

    Those of the folders it lies in count, up to the project's root, and for
    a folder also those inside it. ``None``: nothing is recorded.
    """
    relative = _normal(relative)
    target = Path(root) / relative
    if not target.is_dir():
        return recorded_above(root, str(PurePosixPath(relative).parent))
    found, looked = [recorded_above(root, relative)], 0

    def unreadable(error: OSError):
        raise error

    try:
        for folder, folders, files in os.walk(target, onerror=unreadable):
            looked += len(folders) + len(files)
            if looked > MAX_RECORD_ENTRIES:
                return highest()
            if SOURCE_RECORD in files:
                found.append(grade_in_record(Path(folder) / SOURCE_RECORD))
    except OSError as exc:
        logger.warning("folder under %s unreadable, failing closed: %s", target, exc)
        return highest()
    return strictest(*found)


@dataclass(frozen=True)
class Refusal:
    """Why a material may not go to a destination."""

    path: str
    grade: str
    clearance: str
    destination: str

    def message(self, language: str | None = None) -> str:
        grade = level_name(self.grade, language)
        clearance = level_name(self.clearance, language)
        if (language or "").lower().startswith("ja"):
            return (
                f"「{self.path}」の等級は「{grade}」です。選ばれた AI"
                f"（{self.destination}）が受け取れるのは「{clearance}」までなので、"
                "この資料は送っていません。"
            )
        return (
            f"'{self.path}' is graded {grade}; the chosen AI "
            f"({self.destination}) may receive up to {clearance}, so this "
            "material was not sent."
        )


def _leads_to(root: Path, target: Path) -> str | None:
    """Where *target* really lies, project-relative; ``None`` when outside the project."""
    try:
        return _normal(target.resolve().relative_to(Path(root).resolve()).as_posix())
    except (OSError, RuntimeError, ValueError):  # a loop, or out of the project
        return None


def _reachable_grade(root: Path, relative: str, places, *, whole_project: bool = False) -> str:
    """The highest grade of anything a program reaches through a path.

    By rules, places, records and links; for a folder, everything inside it.
    Each real folder is looked into once, whatever leads there, and one count
    covers the whole answer. What this process cannot read, another may:
    the highest. *whole_project*: only the content counts, without ``.git``.
    """
    rules = rules_of(root)
    worst = highest()
    grade, looked = lowest(), 0
    waiting: list[tuple[Path, str]] = []
    visited: set[str] = set()

    def named(path: str, folder: bool) -> str:
        return strictest(
            _grade_under(rules, path, folder, places),
            recorded_above(root, path if folder else str(PurePosixPath(path).parent)),
        )

    def reach(entry: Path, path: str) -> str:
        """The grade of one name by both its ends; a folder waits to be looked into."""
        real = _leads_to(root, entry)
        if real is None:
            return worst
        folder = entry.is_dir()
        found = named(path, folder)
        if _key(real) != _key(path):
            found = strictest(found, named(real, folder))
            if folder:  # its content also has names under the link
                found = strictest(found, *(rule.grade for rule in rules or () if rule.may_reach_into(path)))
        if folder and real not in visited:
            visited.add(real)
            waiting.append((entry.resolve(), real))
        return found

    try:
        if whole_project:
            visited.add("")
            waiting.append((Path(root).resolve(), ""))
        else:
            grade = reach(Path(root) / _normal(relative), _normal(relative))
        while waiting and grade != worst:
            folder, name = waiting.pop()
            with os.scandir(folder) as entries:
                for entry in entries:
                    if whole_project and name == "" and entry.name == ".git":
                        continue
                    looked += 1
                    if looked > MAX_RECORD_ENTRIES:
                        return worst
                    path = f"{name}/{entry.name}" if name else entry.name
                    if entry.name == SOURCE_RECORD:
                        grade = strictest(grade, grade_in_record(Path(entry.path)))
                    if entry.is_symlink():
                        grade = strictest(grade, reach(Path(entry.path), path))
                    elif entry.is_dir():
                        if path not in visited:
                            visited.add(path)
                            waiting.append((Path(entry.path), path))
                    else:  # a rule like "*.pdf" names no folder
                        grade = strictest(grade, _grade_under(rules, path, False, places))
                    if grade == worst:
                        break
    except OSError as exc:
        logger.warning("%s in %s unreadable, failing closed: %s", relative or ".", root, exc)
        return worst
    return grade


def check(
    root: Path, relative: str, clearance: str, destination: str = "", *, places=()
) -> Refusal | None:
    """``None`` when an AI cleared for *clearance* may receive the path, else why not.

    *relative* is a project-relative file or folder; *destination* names the
    AI in the refusal (its name for people). Apps call
    this before they send a project file to an AI themselves. *places* are the
    app's own :class:`Place` declarations; the ones of all the host's apps count
    as well (:func:`use_places`).
    """
    known = _with_the_hosts(places)
    grade = highest() if known is None else _reachable_grade(root, relative, known)
    if may_receive(clearance, grade):
        return None
    return Refusal(_normal(relative), grade, clearance, destination)


def with_rule(rules, relative: str, grade: str, *, folder: bool = False):
    """*rules* with one for exactly *relative* last (any earlier one for it dropped).

    The last matching rule decides, so the new rule grades the path, and for
    a folder everything inside it. ``None`` *rules* (a broken file) stay
    ``None``: a broken file is fixed by hand, never overwritten.
    """
    if rules is None:
        return None
    rank(grade)
    path = _normal(relative) + ("/" if folder else "")
    new = Rule(path, grade, exact=any(sign in path for sign in "*?["))
    # A pattern somebody wrote with the same text means other files: it stays.
    kept = [r for r in rules if r.pattern != new.pattern or r.exact != new.exact]
    return (*kept, new)


def render(rules) -> str:
    """The text of a grades file holding *rules* (comments are not kept)."""
    import yaml

    body = yaml.safe_dump(
        {
            "grades": [
                {"path": rule.path, "grade": rule.grade, **({"exact": True} if rule.exact else {})}
                for rule in rules
            ]
        },
        sort_keys=False,
        allow_unicode=True,
    )
    return (
        f"# Material grades: {' < '.join(_scale.ids)}. The last matching\n"
        f"# rule decides; a path no rule matches is {unmarked()}.\n" + body
    )


def _is_graded(rules, relative: str, folder: bool) -> bool:
    """Whether a rule decides the path, or a folder's rule would override one inside it."""
    key = _key(relative)
    return any(
        rule.matches_key(key)
        or folder
        and (
            rule.lies_inside(relative)
            or not rule.exact
            and any(sign in rule.path for sign in "*?[")
        )
        for rule in rules
    )


def set_grade(
    root: Path,
    relative: str,
    grade: str,
    *,
    places=(),
    only_if_ungraded: bool = False,
) -> str | None:
    """Grade one file or folder in the project's grades file; its grade afterwards.

    With ``only_if_ungraded=True`` nothing is written, and the answer is
    ``None``, when a rule grades the path already, or one of *places* holds it.
    A program that opens a file nobody has graded needs this: it is asked under
    the lock, so a grade that a person sets at the same moment stays. A folder
    counts as graded also when a rule could mean something inside it. Without
    the argument the answer is never ``None``.

    The one way to grade a material looser. A host lets a person do it, not an AI.

    The rules are read, changed and written under a lock, so grades that several
    processes set at the same moment are all kept.

    A caller must expect ``AccessError`` (``FileBusy`` is one, and neither an
    ``OSError`` nor a ``ValueError``), ``CapabilityUnavailable``, ``OSError``
    and ``GradesFileError``. After each of them the rules are as they were, so
    the file stays as strict as it was.

    Raises:
        GradesFileError: the grades file does not validate (fix it first), or the
            host cannot name the places of its apps at the moment.
        ValueError: *grade* is not a grade.
        scitex_sdk.file_versions.FileBusy: the lock was not free in time.
        scitex_sdk.host.AccessError: ``.scitex`` or the file in it is a link.
        scitex_sdk.host.CapabilityUnavailable: this system cannot lock.
        OSError: the file cannot be read or written.
    """
    rank(grade)
    if rules_of(root) is None:
        raise GradesFileError(f"{GRADES_FILE} does not validate; fix it first")
    known = _with_the_hosts(places)
    if known is None:
        raise GradesFileError(
            "which materials the apps keep confidential is not known at the moment; try again later"
        )
    folder = (Path(root) / _normal(relative)).is_dir()
    if only_if_ungraded and any(place.holds(relative) for place in known):
        return None
    was_graded = False

    def with_this_one(old: bytes | None) -> bytes:
        nonlocal was_graded
        try:
            rules = parse((old or b"").decode("utf-8"))
        except UnicodeDecodeError as exc:
            raise GradesFileError(f"not UTF-8: {exc}") from exc
        if only_if_ungraded and _is_graded(rules, relative, folder):
            was_graded = True
            return old  # there is a rule, so there is a file
        return render(with_rule(rules, relative, grade, folder=folder)).encode("utf-8")

    # The project folder itself may be reached through a link, as before.
    update_below(Path(root).resolve(), GRADES_FILE, with_this_one, parents=True)
    if was_graded:
        return None
    return grade_of(root, relative, folder=folder, places=places)

