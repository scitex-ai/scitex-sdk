"""Path rules and their on-disk representation for project grades."""

import fnmatch
import unicodedata
from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path, PurePosixPath

import scitex_logging as slogging

from . import levels as _level_policy
from .levels import _THREE, _of_material, highest, rank, unmarked

logger = slogging.getLogger("scitex_sdk.grades")

GRADES_FILE = ".scitex/grades.yaml"


def _normal(relative: str) -> str:
    """``a/b`` for ``/a/b/``, ``./a/b`` or ``a//b``; ``""`` for the project root."""
    text = str(PurePosixPath(relative.strip().strip("/") or "."))
    return "" if text == "." else text


def _key(relative: str) -> str:
    """A path as it is compared: one spelling for names composed or decomposed (macOS)."""
    return unicodedata.normalize("NFC", _normal(relative))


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
        fixed = pattern[
            : min((pattern.index(c) for c in "*?[" if c in pattern), default=0)
        ]
        if (
            not fixed
        ):  # "*.csv" matches a file by its real name as well; "*/x/*.csv" may not
            return any(c in pattern for c in "*?[") and "/" in pattern
        return fixed.startswith(inside) or inside.startswith(fixed)


@dataclass(frozen=True)
class Place:
    """A project-relative file or folder with a grade and optional audience.

    An explicit audience allows shell patterns within a path segment. A
    matched folder includes its descendants. A plain grade declaration does
    not say whether a guest may open the material.
    """

    path: str
    grade: str
    #: True restricts to members. False declares guest access. None leaves access unspecified.
    members_only: bool | None = None

    def __post_init__(self):
        # An app is written before it meets its host, so the three of old are always known.
        if self.grade not in _THREE.ids:
            rank(self.grade)
        parts = PurePosixPath(self.path).parts
        if self.members_only is not None and type(self.members_only) is not bool:
            raise TypeError("members_only must be True, False or None")
        if not self.path.strip("/") or ".." in parts:
            raise ValueError(
                f"place {self.path!r} is not a plain path inside the project"
            )
        if self.members_only is None and any(c in self.path for c in "*?["):
            raise ValueError(
                f"place {self.path!r} is not a plain path inside the project"
            )
        if self.members_only is not None and (
            "\\" in self.path
            or any(part in {"", ".", ".."} for part in self.path.rstrip("/").split("/"))
        ):
            raise ValueError(f"place {self.path!r} is not a relative path")

    @property
    def counts_as(self) -> str:
        """The place's grade on this host.

        Where the host has no level of that name, the three of old are known by
        their step: the host's lowest level that is not below it.
        """
        if self.grade in _level_policy._scale.ids or self.grade not in _THREE.ids:
            return _of_material(self.grade)
        step = next(level.level for level in _THREE.levels if level.id == self.grade)
        return next(
            (level.id for level in _level_policy._scale.levels if level.level >= step),
            highest(),
        )

    @cached_property
    def folder(self) -> str:
        return _key(self.path)

    @cached_property
    def patterned(self) -> bool:
        return any(sign in self.path for sign in "*?[")

    def holds(self, relative: str) -> bool:
        """True for the place itself and everything inside it."""
        return self.holds_key(_key(relative))

    def holds_key(self, key: str) -> bool:
        """:meth:`holds` for a path already in the form it is compared in."""
        if self.members_only is None:
            return key == self.folder or key.startswith(self.folder + "/")
        return self._matches_parts(self.folder.split("/"), key.split("/"))

    def matches_audience(self, relative: str) -> bool:
        """A case variant can match a restriction. A grant uses the declared spelling."""
        pattern, key = self.path.rstrip("/"), relative
        if self.members_only is True:
            pattern = unicodedata.normalize("NFC", pattern).casefold()
            key = unicodedata.normalize("NFC", key).casefold()
        return self._matches_parts(pattern.split("/"), key.split("/"))

    @staticmethod
    def _matches_parts(pattern: list[str], name: list[str]) -> bool:
        return len(name) >= len(pattern) and all(
            fnmatch.fnmatchcase(segment, wanted)
            for wanted, segment in zip(pattern, name)
        )

    def may_hold_below(self, relative: str, *, ignore_case: bool = False) -> bool:
        """Whether a declared glob may match a name below this folder."""
        if not relative:
            return True
        folder = self.folder
        if ignore_case:
            folder, relative = folder.casefold(), relative.casefold()
        pattern, prefix = folder.split("/"), relative.split("/")
        return len(pattern) > len(prefix) and all(
            fnmatch.fnmatchcase(segment, wanted)
            for wanted, segment in zip(pattern, prefix)
        )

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
        if grade not in _level_policy._scale.ids:
            raise GradesFileError(
                f"rule {number}: grade {grade!r} is not one of {', '.join(_level_policy._scale.ids)}"
            )
        exact = raw.get("exact", False)
        if not isinstance(exact, bool):
            raise GradesFileError(f"rule {number}: 'exact' is true or false")
        rules.append(Rule(path, grade, exact))
    return tuple(rules)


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
    return _rules_of_version(str(target), version, _level_policy._scale.ids)


@lru_cache(maxsize=256)
def _rules_of_version(target: str, _version: tuple[int, ...], _ids: tuple[str, ...]):
    try:
        return parse(Path(target).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, GradesFileError) as exc:
        logger.warning("grades file %s refused, failing closed: %s", target, exc)
        return None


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
                {
                    "path": rule.path,
                    "grade": rule.grade,
                    **({"exact": True} if rule.exact else {}),
                }
                for rule in rules
            ]
        },
        sort_keys=False,
        allow_unicode=True,
    )
    return (
        f"# Material grades: {' < '.join(_level_policy._scale.ids)}. The last matching\n"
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
