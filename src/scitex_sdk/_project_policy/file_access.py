"""Project file audience decisions shared by SDK hosts and apps."""

from __future__ import annotations

import os
import re
import stat
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from typing import TYPE_CHECKING, BinaryIO

if TYPE_CHECKING:
    from ..host import ProjectAccess

_ENCODED_OCTET = re.compile(r"%[0-9a-fA-F]{2}")


def _valid_relative(relative: str) -> bool:
    return (
        isinstance(relative, str)
        and not _ENCODED_OCTET.search(relative)
        and "\\" not in relative
        and not any(ord(char) < 32 or ord(char) == 127 for char in relative)
        and all(part not in {"", ".", ".."} for part in relative.split("/"))
    )


def _guest_can_read(relative: str, places) -> bool:
    from ..grades import Place, _with_the_hosts

    parts = relative.casefold().split("/")
    if ".git" in parts:
        return False
    scitex_depth = max(
        (depth for depth, part in enumerate(parts, start=1) if part == ".scitex"),
        default=0,
    )
    try:
        known = _with_the_hosts(places)
    except Exception:  # noqa: BLE001 - a failed policy provider cannot grant access
        return False
    if known is None or any(not isinstance(place, Place) for place in known):
        return False
    matches = [
        place
        for place in known
        if place.members_only is not None and place.matches_audience(relative)
    ]
    if any(place.members_only is True for place in matches):
        return False
    if not scitex_depth:
        return bool(matches)
    # A matching plain rule must name a path below the innermost .scitex.
    return any(
        place.path.rstrip("/").count("/") >= scitex_depth
        and not any(char in place.path for char in "*?[")
        for place in matches
    )


@contextmanager
def open_project_file(
    access: ProjectAccess, relative: str, *, places=()
) -> Iterator[BinaryIO]:
    """Open an authorized file and yield its binary stream.

    Use this reader for responses, archives and tools to keep the path check
    and the served descriptor together. Pass a project-relative path decoded
    once by the router. Guests need an explicit guest-readable place. A
    member-only declaration takes precedence. Guests cannot open .git, and
    files inside .scitex require a matching plain path below that directory.
    The host must preserve the audience when moving or publishing a copy.

    Missing and refused files both raise :class:`~scitex_sdk.host.ProjectNotFound`.
    """
    from ..files_below import open_file_below
    from ..host import (
        AccessError,
        CapabilityUnavailable,
        ProjectAccess,
        ProjectNotFound,
    )

    if (
        not isinstance(access, ProjectAccess)
        or access.audience_known is not True
        or type(access.is_guest) is not bool
        or not _valid_relative(relative)
        or access.is_guest
        and not _guest_can_read(relative, places)
    ):
        raise ProjectNotFound()
    with ExitStack() as stack:
        try:
            stream = stack.enter_context(open_file_below(access.root, relative))
            info = os.fstat(stream.fileno())
        except (AccessError, CapabilityUnavailable, OSError, ValueError) as exc:
            raise ProjectNotFound() from exc
        if not info.st_mode & (stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH):
            raise ProjectNotFound()
        if access.is_guest and info.st_nlink != 1:
            raise ProjectNotFound()
        yield stream


def may_open_project_file(access: ProjectAccess, relative: str, *, places=()) -> bool:
    """Whether the project's file exists, is readable and may be opened by this person."""
    from ..host import ProjectNotFound

    try:
        with open_project_file(access, relative, places=places):
            return True
    except ProjectNotFound:
        return False
