"""Path rules and their on-disk representation for project grades."""

from functools import lru_cache
from pathlib import Path, PurePosixPath

import scitex_logging as slogging

from . import levels as _level_policy
from .levels import rank, unmarked
from .paths import Rule, _key, _normal

logger = slogging.getLogger("scitex_sdk.grades")

GRADES_FILE = ".scitex/grades.yaml"


class GradesFileError(ValueError):
    """The project's grades file does not validate."""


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
