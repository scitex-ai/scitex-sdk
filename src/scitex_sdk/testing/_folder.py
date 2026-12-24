"""What lies in a folder, to compare before and after."""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Union

from scitex_sdk.file_versions import file_version


def state_of(place: str | Path) -> dict[str, tuple]:
    """``{name: (rights and kind, content)}`` of everything at and below ``place``.

    The content of a file is the version of its bytes, of a link where it leads;
    links are not followed. Times do not count.
    """
    place = Path(place)
    found: dict[str, tuple] = {}

    def look(path: Path, name: str) -> None:
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            return
        content = None
        if stat.S_ISREG(mode):
            content = file_version(path)
        elif stat.S_ISLNK(mode):
            content = os.readlink(path)
        found[name] = (mode, content)
        if stat.S_ISDIR(mode):
            for below in sorted(os.listdir(path)):
                look(path / below, f"{name}/{below}" if name else below)

    look(place, "")
    return found


def differences(before: dict, after: dict) -> list[str]:
    """What was added, removed or changed, one sentence each."""
    said = []
    for name in sorted(before.keys() | after.keys()):
        if before.get(name) != after.get(name):
            word = (
                "changed"
                if name in before and name in after
                else ("removed" if name in before else "added")
            )
            said.append(f"{word} {name or 'the folder itself'}")
    return said
