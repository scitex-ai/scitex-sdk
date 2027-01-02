"""Shared destination policy for the Hub assistant and research apps."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path, PurePosixPath

from .. import grades
from ..file_versions import update_below
from ..files_below import read_below
from ..host import AccessError, CapabilityUnavailable, _provider, project_access


@dataclass(frozen=True)
class EndpointClearance:
    """Latest decision for an endpoint. A revoked decision has no ceiling."""

    ceiling: str | None
    changed_by: str
    changed_at: str


def _policy_path(project_id: str) -> tuple[Path, str]:
    try:
        from django.conf import settings
    except ImportError as exc:
        raise CapabilityUnavailable("Endpoint clearance requires scitex-sdk[gui]") from exc

    directory = getattr(settings, "SCITEX_ENDPOINT_CLEARANCE_DIR", None)
    if not directory:
        raise CapabilityUnavailable("Endpoint clearance storage is unavailable")
    name = sha256(project_id.encode("utf-8")).hexdigest()
    return Path(directory), f"{name}.json"


def _parse(data: bytes) -> dict[str, EndpointClearance]:
    try:
        decisions = {
            key: EndpointClearance(**record)
            for key, record in json.loads(data).items()
        }
        for decision in decisions.values():
            if (
                (decision.ceiling is not None and not isinstance(decision.ceiling, str))
                or not isinstance(decision.changed_by, str)
                or not decision.changed_by
                or not isinstance(decision.changed_at, str)
                or not decision.changed_at
            ):
                raise ValueError("Invalid clearance record")
    except (AttributeError, TypeError, ValueError) as exc:
        raise CapabilityUnavailable("Invalid endpoint clearance policy") from exc
    return decisions


def _read(project_id: str) -> dict[str, EndpointClearance]:
    root, name = _policy_path(project_id)
    if not root.is_dir():
        raise CapabilityUnavailable("Endpoint clearance storage is unavailable")
    try:
        return _parse(read_below(root, name))
    except FileNotFoundError:
        return {}


def _project(request, project_id: str, *, write: bool = False):
    if not isinstance(project_id, str) or not project_id.strip():
        raise AccessError("An explicit project ID is required")
    return project_access(request, project_id=project_id, write=write, remember=False)


def endpoint_clearances(request, project_id: str) -> dict[str, EndpointClearance]:
    """Read project decisions and their actor and UTC timestamp for settings."""
    project = _project(request, project_id)
    return _read(project.id)


def set_endpoint_clearance(
    request, project_id: str, endpoint_id: str, ceiling: str | None
) -> EndpointClearance:
    """Record a human decision for an authorized project. None revokes it."""
    project = _project(request, project_id, write=True)
    actor = _provider("SCITEX_ENDPOINT_CLEARANCE_ACTOR")(request)
    if not isinstance(actor, str) or not actor.strip():
        raise AccessError("A verified human identity is required", 403)
    if not isinstance(endpoint_id, str) or not endpoint_id.strip():
        raise AccessError("An endpoint ID is required")
    if ceiling is not None:
        if not _known_level(ceiling):
            raise AccessError("Unknown material grade")
        limit = _provider("SCITEX_ENDPOINT_CLEARANCE_LIMIT")(endpoint_id)
        if not _known_level(limit):
            raise AccessError("Unknown endpoint")
        if not grades.may_receive(limit, ceiling):
            raise AccessError("The clearance exceeds the deployment ceiling")

    root, name = _policy_path(project.id)
    decision = EndpointClearance(
        ceiling, actor, datetime.now(timezone.utc).isoformat(timespec="seconds")
    )

    def change(old: bytes | None) -> bytes:
        decisions = _parse(old) if old is not None else {}
        decisions[endpoint_id] = decision
        return json.dumps(
            {key: vars(record) for key, record in decisions.items()},
            sort_keys=True,
        ).encode("utf-8")

    update_below(root, name, change)
    return decision


def _known_level(level: object) -> bool:
    return isinstance(level, str) and any(item.id == level for item in grades.levels())


def _allows(project_id: str, endpoint_id: str, grade: str) -> bool:
    if not _known_level(grade) or not isinstance(endpoint_id, str) or not endpoint_id:
        return False
    decision = _read(project_id).get(endpoint_id)
    if decision is None or not _known_level(decision.ceiling):
        return False
    limit = _provider("SCITEX_ENDPOINT_CLEARANCE_LIMIT")(endpoint_id)
    return (
        _known_level(limit)
        and grades.may_receive(limit, grade)
        and grades.may_receive(decision.ceiling, grade)
    )


def endpoint_may_receive(request, project_id: str, endpoint_id: str, grade: str) -> bool:
    """Check the chosen endpoint against both ceilings before a send."""
    try:
        project = _project(request, project_id)
        return _allows(project.id, endpoint_id, grade)
    except (AccessError, CapabilityUnavailable, OSError):
        return False
    except Exception:
        grades.logger.exception("Endpoint clearance check failed")
        return False


def endpoint_may_receive_path(
    request, project_id: str, endpoint_id: str, relative: str, *, places=()
) -> bool:
    """Check a canonical project-relative path before sending it to the endpoint."""
    try:
        project = _project(request, project_id)
        known = grades._with_the_hosts(places)
        if not isinstance(relative, str):
            return False
        path = grades._normal(relative)
        if path != relative or ".." in PurePosixPath(path).parts:
            return False
        target = project.root / path
        if (
            known is None
            or grades.rules_of(project.root) is None
            or grades._leads_to(project.root, target) is None
            or not target.exists()
        ):
            return False
        grade = grades._reachable_grade(project.root, path, known)
        return _allows(project.id, endpoint_id, grade)
    except (AccessError, CapabilityUnavailable, OSError):
        return False
    except Exception:
        grades.logger.exception("Endpoint clearance check failed")
        return False
