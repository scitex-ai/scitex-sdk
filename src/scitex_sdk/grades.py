"""Grades of a project's materials: which AI may receive a file's content.

One rule for every host and app: a material's grade decides whether it may go
to an AI outside the deployment or must stay inside. Standard library and
PyYAML only; no web framework.

* **Grades**, lowest to highest: ``public`` < ``internal`` < ``confidential``.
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
  "confidential")])``). A host passes the places of ALL its apps to
  :func:`check`: another package's operation may name the same file. A place
  decides where no rule does; a rule overrides a place only when it names the
  place itself or something inside it. A broader rule (``data/`` or ``*.csv``)
  was not a decision about the place: then the stricter of the two counts.
* Neither rule nor place: :data:`DEFAULT_GRADE`.
* **A source's own record.** An app may record a grade beside a material, as
  ``confidentiality`` in the ``source.json`` of its folder. A record only ever
  makes a material STRICTER than the rules and places do: any program that
  writes project files can write a record.
* **Links** count by where they lie and by where they lead, whichever is
  stricter; one that leads out of the project is ``confidential``.
* **Fails closed.** A grades file that cannot be read or does not validate
  makes every file of the project ``confidential`` until it is fixed.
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
import unicodedata
from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path, PurePosixPath

logger = logging.getLogger(__name__)

__all__ = [
    "DEFAULT_GRADE",
    "FAIL_CLOSED_GRADE",
    "GRADES",
    "GRADES_FILE",
    "GradesFileError",
    "Place",
    "RECORD_FIELD",
    "Refusal",
    "Rule",
    "SOURCE_RECORD",
    "all_public",
    "check",
    "grade_in_record",
    "grade_of",
    "grade_under",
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
    "with_rule",
]

#: Lowest to highest.
GRADES = ("public", "internal", "confidential")
DEFAULT_GRADE = "internal"
#: What every file is when the grades file is unreadable or invalid.
FAIL_CLOSED_GRADE = "confidential"
GRADES_FILE = ".scitex/grades.yaml"
#: The record an app keeps beside a material, and its field for the grade.
SOURCE_RECORD = "source.json"
RECORD_FIELD = "confidentiality"
#: Most entries looked at for one answer, over all folders it reaches (more: closed).
MAX_RECORD_ENTRIES = 20_000


def rank(grade: str) -> int:
    """The grade's position (``public`` = 0); ValueError for an unknown one."""
    try:
        return GRADES.index(grade)
    except ValueError:
        raise ValueError(f"unknown grade {grade!r}; one of {', '.join(GRADES)}")


def may_receive(clearance: str, grade: str) -> bool:
    """True when a destination cleared for *clearance* may receive *grade*."""
    return rank(grade) <= rank(clearance)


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
        rank(self.grade)
        parts = PurePosixPath(self.path).parts
        if not self.path.strip("/") or ".." in parts or any(c in self.path for c in "*?["):
            raise ValueError(f"place {self.path!r} is not a plain path inside the project")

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
        if grade not in GRADES:
            raise GradesFileError(
                f"rule {number}: grade {grade!r} is not one of {', '.join(GRADES)}"
            )
        exact = raw.get("exact", False)
        if not isinstance(exact, bool):
            raise GradesFileError(f"rule {number}: 'exact' is true or false")
        rules.append(Rule(path, grade, exact))
    return tuple(rules)


def all_public(root: Path | None, *, places=()) -> bool:
    """Whether every file of the project at *root* may go to anybody.

    By its rules, *places*, records and links, as :func:`check` decides; ``.git``
    is left out. A project without rules is ``internal``, so not public.
    """
    if root is None or not rules_of(root):
        return False
    return _reachable_grade(root, "", tuple(places), whole_project=True) == GRADES[0]


def rules_of(root: Path) -> tuple[Rule, ...] | None:
    """The project's rules; ``None`` when its grades file is unreadable or invalid.

    Parsed once per version of the file (its path, mtime and size), so a
    listing of many files reads it once.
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
    return _rules_of_version(str(target), stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=256)
def _rules_of_version(target: str, _mtime_ns: int, _size: int):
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
    if rules is None:
        return FAIL_CLOSED_GRADE
    relative = _key(relative)
    decided = None
    for rule in rules:
        if relative and rule.matches_key(relative):
            decided = rule
    grade = decided.grade if decided else DEFAULT_GRADE
    here = [place for place in places if place.holds_key(relative)]
    if here and decided is None:
        grade = strictest(*(place.grade for place in here))
    elif here:
        grade = strictest(
            grade, *(place.grade for place in here if not place.named_by(decided))
        )
    if folder:
        inside = [rule.grade for rule in rules if rule.lies_inside(relative)]
        inside += [
            grade_under(rules, place.path, places=places)
            for place in places
            if relative == "" or place.folder.startswith(relative + "/")
        ]
        grade = max([grade, *inside], key=rank)
    return grade


def stated_grade(text: str) -> str | None:
    """The grade a ``source.json``'s text states; ``None`` when it states none.

    Text that cannot be read, or states something that is not a grade, is
    :data:`FAIL_CLOSED_GRADE`.
    """
    try:
        record = json.loads(text)
    except ValueError:
        return FAIL_CLOSED_GRADE
    if not isinstance(record, dict):
        return FAIL_CLOSED_GRADE
    stated = record.get(RECORD_FIELD)
    if stated in (None, ""):
        return None
    return stated if stated in GRADES else FAIL_CLOSED_GRADE


def grade_in_record(path: Path) -> str | None:
    """The grade the record at *path* states; ``None`` without one."""
    try:
        text = path.read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError) as exc:
        logger.warning("source record %s unreadable, failing closed: %s", path, exc)
        return FAIL_CLOSED_GRADE
    return stated_grade(text)


def strictest(*grades: str | None) -> str | None:
    """The highest of *grades*, ``None`` left out."""
    return max((grade for grade in grades if grade), key=rank, default=None)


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
                return FAIL_CLOSED_GRADE
            if SOURCE_RECORD in files:
                found.append(grade_in_record(Path(folder) / SOURCE_RECORD))
    except OSError as exc:
        logger.warning("folder under %s unreadable, failing closed: %s", target, exc)
        return FAIL_CLOSED_GRADE
    return strictest(*found)


@dataclass(frozen=True)
class Refusal:
    """Why a material may not go to a destination."""

    path: str
    grade: str
    clearance: str
    destination: str

    def message(self, language: str | None = None) -> str:
        if (language or "").lower().startswith("ja"):
            return (
                f"「{self.path}」の等級は {self.grade} です。選ばれた AI"
                f"（{self.destination}）が受け取れるのは {self.clearance} までなので、"
                "この資料は送っていません。"
            )
        return (
            f"'{self.path}' is graded {self.grade}; the chosen AI "
            f"({self.destination}) may receive up to {self.clearance}, so this "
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
    ``confidential``. *whole_project*: only the content counts, without ``.git``.
    """
    rules = rules_of(root)
    worst = GRADES[-1]
    grade, looked = GRADES[0], 0
    waiting: list[tuple[Path, str]] = []
    visited: set[str] = set()

    def named(path: str, folder: bool) -> str:
        return strictest(
            grade_under(rules, path, folder=folder, places=places),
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
                        grade = strictest(grade, grade_under(rules, path, places=places))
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
    :class:`Place` declarations of every app of the host.
    """
    grade = _reachable_grade(root, relative, tuple(places))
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
        "# Material grades: public < internal < confidential. The last matching\n"
        "# rule decides; a path no rule matches is internal.\n" + body
    )


def set_grade(root: Path, relative: str, grade: str, *, places=()) -> str:
    """Grade one file or folder in the project's grades file; its grade afterwards.

    The one way to grade a material looser. A host lets a person do it, not an AI.

    Raises:
        GradesFileError: the grades file does not validate (fix it first).
        ValueError: *grade* is not a grade.
    """
    rank(grade)
    target = Path(root) / GRADES_FILE
    rules = with_rule(
        rules_of(root), relative, grade, folder=(Path(root) / _normal(relative)).is_dir()
    )
    if rules is None:
        raise GradesFileError(f"{GRADES_FILE} does not validate; fix it first")
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f".{target.name}.write")
    temp.write_text(render(rules), encoding="utf-8")
    temp.replace(target)
    return grade_of(
        root, relative, folder=(Path(root) / _normal(relative)).is_dir(), places=places
    )

