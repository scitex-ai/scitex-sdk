"""What an app made in a project, so that a host can take it away again.

An app declares it once, beside its operations::

    build_plugin(..., made=[
        Made(".scitex/lab/articles", "Articles", edited=True),
        Made(".scitex/lab/runs/*", "Runs", keep=only_copy_of_a_form),
        Made(".scitex/lab/published", "Published articles", published=True),
    ])

A host uses this for "Start over, keep my sources": only what a declaration
names goes, everything else in the project stays. This module declares; moving
the files, asking the user and bringing things back is the host's part.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

__all__ = ["Made"]

#: Characters that mean a pattern or an escape elsewhere: refused, not guessed.
_REFUSED = re.compile(r"[?\[\]\\\x00-\x1f]")
#: How an installed declaration names a ``keep`` without importing the app.
_NAMED = re.compile(r"[\w.]+:[\w.<>]+")


@dataclass(frozen=True)
class Made:
    """A folder or file the app made, relative to the project.

    ``path``: a ``*`` stands for exactly one name (``.scitex/lab/runs/*``: every
    run, each on its own), and as in a shell not for a name that begins with a
    dot: those are locks and unfinished work, and they stay. Never ``.git`` or
    something in it, never the whole project or all of ``.scitex``.

    ``label`` is its name for people. A host shows it through the translations
    of the app, so write it as the app's catalogue has it.

    ``edited``: people correct things there by hand; the host says that these go
    too. ``published``: made for others outside; the host never takes it unless
    the user picks it.

    ``keep`` is asked for every match, ``keep(project_root, path)`` with *path*
    relative to the project, and answers why this one has to stay, or ``None``.
    It is a function of the running app. The installed declaration
    (``scitex_api.json``) can only name it, so there ``keep`` is the text
    ``module:function``: a host that has only the name has to let things stay.
    """

    path: str
    label: str
    edited: bool = False
    published: bool = False
    keep: Callable[[Path, str], str | None] | str | None = None

    def __post_init__(self):
        object.__setattr__(self, "path", _plain(self.path))
        if not isinstance(self.label, str) or not self.label.strip():
            raise ValueError(f"made {self.path!r} needs a label for people")
        object.__setattr__(self, "label", self.label.strip())
        for name in ("edited", "published"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"made {self.path!r}: {name!r} is True or False")
        named = isinstance(self.keep, str) and _NAMED.fullmatch(self.keep)
        if not (self.keep is None or callable(self.keep) or named):
            raise ValueError(
                f"made {self.path!r}: 'keep' is a function (project_root, path)"
            )

    def as_data(self) -> dict:
        """The declaration as plain data; a ``keep`` function by its name."""
        data = {
            "path": self.path,
            "label": self.label,
            "edited": self.edited,
            "published": self.published,
        }
        if self.keep is not None:
            data["keep"] = (
                self.keep if isinstance(self.keep, str) else _name_of(self.keep)
            )
        return data


def _plain(path: str) -> str:
    """*path* without a closing ``/``; ValueError when it is not allowed."""
    if not isinstance(path, str) or path.startswith("/"):
        raise ValueError(f"made {path!r} is not a path inside the project")
    parts = path.removesuffix("/").split("/")
    if any(part.strip() in ("", ".", "..") for part in parts) or _REFUSED.search(path):
        raise ValueError(f"made {path!r} is not a plain path inside the project")
    if any("*" in part and part != "*" for part in parts):
        raise ValueError(f"made {path!r}: '*' stands for one whole name")
    if any(part.casefold() == ".git" for part in parts):
        raise ValueError(f"made {path!r}: Git's own data is not something an app made")
    if parts == ["*"] or (
        parts[0].casefold() == ".scitex" and parts[1:] in ([], ["*"])
    ):
        raise ValueError(f"made {path!r} covers more than one app's own things")
    return "/".join(parts)


def _name_of(function: Callable) -> str:
    """``module:function``, or the type's name for an object that has none."""
    owner = function if hasattr(function, "__qualname__") else type(function)
    return f"{owner.__module__}:{owner.__qualname__}"
