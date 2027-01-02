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

import os
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import scitex_logging as slogging

from ._project_policy import levels as _level_policy
from ._project_policy.levels import (
    SCALE,
    Level,
    LevelsError,
    _of_material,
    highest,
    level_at,
    level_name,
    levels,
    lowest,
    may_receive,
    rank,
    unmarked,
    use_levels,
)
from ._project_policy.paths import Place, Rule, _key, _normal
from ._project_policy.records import (
    RECORD_FIELD,
    SOURCE_RECORD,
    grade_in_record,
    stated_grade,
    strictest,
)
from ._project_policy.rules import (
    GRADES_FILE,
    GradesFileError,
    _is_graded,
    parse,
    render,
    rules_of,
    with_rule,
)
from .file_versions import update_below

logger = slogging.getLogger(__name__)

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

_ENDPOINT_EXPORTS = (
    "EndpointClearance",
    "endpoint_clearances",
    "endpoint_may_receive",
    "endpoint_may_receive_path",
    "set_endpoint_clearance",
)
__all__.extend(_ENDPOINT_EXPORTS)


def __getattr__(name: str):
    if name in _ENDPOINT_EXPORTS:
        from .app import _endpoint_clearance

        return getattr(_endpoint_clearance, name)
    return _level_policy.__getattr__(name)


#: Most entries looked at for one answer, over all folders it reaches (more: closed).
MAX_RECORD_ENTRIES = 20_000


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
            place.counts_as
            if place.patterned
            else _grade_under(rules, place.path, False, places)
            for place in places
            if place.may_hold_below(relative)
        ]
        grade = strictest(grade, *inside)
    return grade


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


def _reachable_grade(
    root: Path, relative: str, places, *, whole_project: bool = False
) -> str:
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
    member_places = tuple(
        place for place in places if whole_project and place.members_only is True
    )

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
        if any(
            place.matches_audience(path) or place.matches_audience(real)
            for place in member_places
        ):
            return worst
        folder = entry.is_dir()
        found = named(path, folder)
        if _key(real) != _key(path):
            found = strictest(found, named(real, folder))
            if folder:  # its content also has names under the link
                if any(
                    place.may_hold_below(_key(path), ignore_case=True)
                    for place in member_places
                ):
                    return worst
                found = strictest(
                    found,
                    *(rule.grade for rule in rules or () if rule.may_reach_into(path)),
                )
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
                    if any(place.matches_audience(path) for place in member_places):
                        return worst
                    if entry.name == SOURCE_RECORD:
                        grade = strictest(grade, grade_in_record(Path(entry.path)))
                    if entry.is_symlink():
                        grade = strictest(grade, reach(Path(entry.path), path))
                    elif entry.is_dir():
                        if path not in visited:
                            visited.add(path)
                            waiting.append((Path(entry.path), path))
                    else:  # a rule like "*.pdf" names no folder
                        grade = strictest(
                            grade, _grade_under(rules, path, False, places)
                        )
                    if grade == worst:
                        break
    except OSError as exc:
        logger.warning(
            "%s in %s unreadable, failing closed: %s", relative or ".", root, exc
        )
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
