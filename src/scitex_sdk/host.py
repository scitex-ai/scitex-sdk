"""Host capabilities consumed by leaf GUIs in standalone and mounted modes.

The host owns authorization and credentials. Leaves own schema, computation,
views and rendering. Providers are trusted host settings, never request input.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

from ._project_policy.file_access import may_open_project_file, open_project_file


class AccessError(Exception):
    def __init__(self, message: str, status: int = 400):
        self.status = status
        super().__init__(message)


class ProjectNotFound(AccessError):
    """The named project is absent or not this user's: one answer for both."""

    def __init__(self, message: str = "Project not available"):
        super().__init__(message, 404)


class CapabilityUnavailable(Exception):
    """The host has not supplied the requested authorized capability."""


class StorageRefused(AccessError):
    """The host's storage quota or spend controls refuse a write.

    ``status`` is 402 (spend controls) or 413 (quota); ``code`` is the host's
    machine-readable reason and ``link`` where the user can act on it (raise a
    cap, free space). A leaf shows ``str(exc)`` and ``link``; it never retries
    around the refusal.
    """

    def __init__(
        self,
        message: str,
        status: int = 402,
        *,
        code: str = "",
        link: str | None = None,
    ):
        super().__init__(message, status)
        self.code = code
        self.link = link


@dataclass(frozen=True)
class StorageBudget:
    """What the host reports about the storage behind one project.

    Every field is optional: a host states what it knows and leaves the rest
    ``None`` ("not reported"), which is different from zero. ``spend_level``
    is the host's own word for the account's standing (for example ``ok``,
    ``warning``, ``blocked``).
    """

    used_bytes: int | None = None
    quota_bytes: int | None = None
    max_file_bytes: int | None = None
    spend_level: str | None = None
    spend_percent: float | None = None
    link: str | None = None

    @property
    def remaining_bytes(self) -> int | None:
        if self.used_bytes is None or self.quota_bytes is None:
            return None
        return max(0, self.quota_bytes - self.used_bytes)


#: What somebody is in a project, from the least to the most.
PROJECT_ROLES = ("view", "comment", "edit", "manage", "owner")


@dataclass(frozen=True)
class ProjectAccess:
    """One project, as the person who asks may use it.

    ``can_write`` alone decides about writing. ``role`` (one of
    :data:`PROJECT_ROLES`) and ``is_guest`` (an account that was only invited
    to shared projects) describe the authorized audience. A role the SDK does
    not know is ``"view"``. A hosted provider that cannot identify the audience
    sets ``audience_known=False`` so file reads can fail closed.
    """

    id: str
    name: str
    root: Path = field(repr=False)
    can_write: bool = False
    role: str = "view"
    is_guest: bool = False
    audience_known: bool = field(default=True, repr=False)

    def __post_init__(self) -> None:
        if self.role not in PROJECT_ROLES:
            object.__setattr__(self, "role", "view")

    def path(self, relative: str) -> Path:
        root = self.root.resolve()
        path = (root / relative).resolve()
        if not path.is_relative_to(root):
            raise AccessError("File must be inside this project")
        return path


@dataclass(frozen=True)
class StoreAccess:
    tenant_id: UUID
    dsn: str = field(repr=False)
    project_scope: str
    owner_role: str


def _provider(setting):
    from django.conf import settings
    from django.utils.module_loading import import_string

    value = getattr(settings, setting, None)
    if not value:
        raise CapabilityUnavailable("Host capability is not configured")
    provider = import_string(value) if isinstance(value, str) else value
    return provider() if isinstance(provider, type) else provider


def is_hosted() -> bool:
    """Whether this process serves the users of a host, not one local developer.

    Only the standalone launcher says otherwise, with
    ``SCITEX_APP_MODE = "standalone"``. A missing or unknown mode is a host, so
    what is meant for a developer's own machine is never open by mistake.
    """
    from django.conf import settings

    return getattr(settings, "SCITEX_APP_MODE", "hub") != "standalone"


def authenticated_user(request):
    """Session identity or the host's explicitly registered API authenticator."""
    user = getattr(request, "user", None)
    if getattr(user, "is_authenticated", False):
        return user
    from django.conf import settings

    if not getattr(settings, "SCITEX_API_AUTHENTICATOR", None):
        return None
    return _provider("SCITEX_API_AUTHENTICATOR")(request)


# Part of the names of texts that browsers already keep: changing it hides them.
_PERSON_WORD_SALT = "scitex_writer.unsaved-text"


def person_word(user) -> str:
    """An opaque word for one account, the same on every visit.

    A page keeps unsaved text in the browser under it, so that two people who
    share a browser never see each other's. ``"local"`` when the app runs alone,
    without accounts. Empty for a visitor without an account: the page then
    keeps nothing.
    """
    if not is_hosted():
        return "local"
    key = getattr(user, "pk", None)
    if key is None:
        return ""
    from django.utils.crypto import salted_hmac

    return salted_hmac(_PERSON_WORD_SALT, str(key)).hexdigest()


def project_access(
    request, *, write: bool = False, remember: bool = True, project_id: str | None = None
) -> ProjectAccess:
    """Authorize a workspace; resource reads may leave navigation unchanged.

    ``remember=False`` resolves explicit projects with the same authorization
    and write checks without storing a new active-project selection.
    """
    from django.conf import settings

    from scitex_sdk.app import project_context

    mode = getattr(settings, "SCITEX_APP_MODE", "hub")
    if mode not in {"hub", "standalone"}:
        raise CapabilityUnavailable("Host mode is invalid")
    if mode == "hub":
        user = authenticated_user(request)
        if not getattr(user, "is_authenticated", False):
            raise AccessError("Authentication required", 401)
        # The host alone authenticates credentials. Bind its identity to this
        # request so project, storage and store providers authorize the same user.
        request.user = user
    resolution = project_context.resolve_active_project(
        request, explicit=project_id, remember=remember
    )
    if resolution.state == project_context.STATE_UNAVAILABLE:
        raise CapabilityUnavailable("Project provider is unavailable")
    if not resolution.ok:
        raise ProjectNotFound()
    storage = _provider("SCITEX_PROJECT_STORAGE")
    project = resolution.project

    def _can_write() -> bool:
        # A missing or raising permission check is a qualified capability
        # failure, never a bare 500, and a non-explicit-True grant is a
        # refusal, not an absent value.
        try:
            return storage.can_write(project.id, request) is True
        except Exception as exc:
            raise CapabilityUnavailable("Write permission check unavailable") from exc

    if write:
        # Authorization precedes resolution: a write request without an
        # explicit-True can_write is refused before any project path is
        # resolved, so path resolution can never precede the write grant.
        # The grant is validated again after resolution: the provider owns
        # atomicity, but the SDK must not issue a capability the provider
        # no longer grants. Read, 401, 404, and provider-unavailable
        # behavior are unchanged.
        if not _can_write():
            raise AccessError("Write access required", 403)
    root = storage.project_path(project.id, request)
    if root is None:
        raise AccessError("Project workspace not found", 404)
    can_write = _can_write()
    if write and not can_write:
        raise AccessError("Write access required", 403)
    # Optional in a host: one from before these methods says nothing, so the
    # fields keep their defaults. A method that fails is not taken for a "no",
    # or a guest would be shown what is meant for members.
    shown = {"audience_known": mode == "standalone"}
    try:
        if hasattr(storage, "project_role"):
            shown["role"] = storage.project_role(project.id, request)
        if hasattr(storage, "is_guest"):
            guest = storage.is_guest(request)
            if type(guest) is bool:
                shown["is_guest"] = guest
                shown["audience_known"] = True
    except Exception as exc:
        raise CapabilityUnavailable("Project role is unavailable") from exc
    return ProjectAccess(
        project.id, project.name, Path(root).resolve(), can_write, **shown
    )


def store_access(request, project_id: str) -> StoreAccess:
    """Private store configuration for an authorized project; no ambient fallback.

    ``project_id`` is the host's project reference string, the same one
    :func:`project_access` reports as ``ProjectAccess.id`` (a hub uses
    ``"<owner>/<slug>"``). A database primary key is not a reference: it means
    different things on different hosts, so a non-``str`` is refused with a
    ``TypeError`` naming the expected form instead of failing inside a provider.
    """
    if not isinstance(project_id, str):
        raise TypeError(
            "store_access needs the project reference as a str (the "
            "ProjectAccess.id from project_access, e.g. 'owner/slug'), got "
            f"{type(project_id).__name__}"
        )
    capability = _provider("SCITEX_PROJECT_STORE").store_access(project_id, request)
    if not isinstance(capability, StoreAccess):
        raise CapabilityUnavailable("Private store configuration is invalid")
    if not isinstance(capability.tenant_id, UUID) or not capability.tenant_id.int:
        raise CapabilityUnavailable("Private store configuration is invalid")
    if not all((capability.dsn, capability.project_scope, capability.owner_role)):
        raise CapabilityUnavailable("Private store configuration is invalid")
    return capability


def _storage_gate():
    return _provider("SCITEX_STORAGE_GATE")


def storage_budget(request, project: ProjectAccess) -> StorageBudget:
    """The host's storage/spend report for an AUTHORIZED project.

    Read-only. The host decides whose account backs the project (owner,
    organization). Raises :class:`CapabilityUnavailable` when the host does
    not supply ``SCITEX_STORAGE_GATE`` or its answer is malformed.
    """
    if not isinstance(project, ProjectAccess):
        raise TypeError("storage_budget needs the ProjectAccess from project_access")
    try:
        budget = _storage_gate().budget(project.id, request)
    except CapabilityUnavailable:
        raise
    except Exception as exc:
        raise CapabilityUnavailable("Storage budget is unavailable") from exc
    if not isinstance(budget, StorageBudget):
        raise CapabilityUnavailable("Storage budget is invalid")
    return budget


def require_storage_write(
    request, project: ProjectAccess, *, incoming_sizes: Sequence[int]
) -> None:
    """Ask the host whether ``incoming_sizes`` bytes may be written to ``project``.

    Call it BEFORE writing (or queuing a job that writes). Returns ``None`` when
    allowed; raises :class:`StorageRefused` when the quota or spend controls
    refuse, :class:`AccessError` 403 without write access, and
    :class:`CapabilityUnavailable` when the host has no gate — a leaf must then
    not write, because "nobody checked" is not "allowed".
    """
    if not isinstance(project, ProjectAccess):
        raise TypeError(
            "require_storage_write needs the ProjectAccess from project_access"
        )
    if not project.can_write:
        raise AccessError("Write access required", 403)
    sizes = [int(size) for size in incoming_sizes]
    if any(size < 0 for size in sizes):
        raise ValueError("incoming sizes must be non-negative")
    from scitex_sdk.app.api_tier import flag_call

    # API-K003: an API call that writes project storage is flagged exactly.
    flag_call("storage_write")
    gate = _storage_gate()
    try:
        gate.require_storage_write(project.id, request, incoming_sizes=sizes)
    except (StorageRefused, CapabilityUnavailable):
        raise
    except AccessError:
        raise
    except Exception as exc:
        raise CapabilityUnavailable("Storage gate is unavailable") from exc


@dataclass(frozen=True)
class DownloadLink:
    """A short-lived link the host serves file bytes from.

    ``url`` is an absolute ``https://`` URL or a path on the host (``/...``);
    the link itself is the credential, so it is handed only to the caller who
    asked for it. ``expires_at`` is an RFC 3339 time, or ``None`` when the
    host does not say.
    """

    url: str
    expires_at: str | None = None


_ARCHIVE_NAME_CHARS = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-"
)


def _checked_member(project: ProjectAccess, relative: str) -> str:
    """``relative`` as a clean project-relative POSIX path to a regular file.

    Refused (:class:`AccessError` 403): absolute paths, ``..``, any link on
    the way, anything resolving outside the project, and anything that is not
    a regular file.
    """
    from pathlib import PurePosixPath

    if not isinstance(relative, str) or not relative.strip():
        raise AccessError("A file path is required", 403)
    pure = PurePosixPath(relative)
    if pure.is_absolute() or any(part in ("", "..") for part in pure.parts):
        raise AccessError("File must be inside this project", 403)
    root = project.root.resolve()
    cursor = root
    for part in pure.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise AccessError("File must not be reached through a link", 403)
    target = project.path(pure.as_posix())
    if not target.is_file():
        raise AccessError("Only regular files can be downloaded", 403)
    return target.relative_to(root).as_posix()


def download_link(
    request,
    project: ProjectAccess,
    paths: str | Sequence[str],
    *,
    filename: str | None = None,
    places=(),
) -> DownloadLink:
    """A short-lived link to files of an AUTHORIZED project, from the host.

    One path: the host serves that file. A sequence: the host serves one zip
    archive named ``filename`` (required, a plain ``*.zip`` name) holding
    those files under their project-relative names. Every path must be a
    regular file inside the project reached without a link; anything else is
    an :class:`AccessError` 403 before the host is asked.
    Guest reads also require a guest-readable place. ``places`` supplements
    the host's registered places for this check.

    The host's provider (setting ``SCITEX_DOWNLOAD_LINKS``) answers
    ``download_link(project_id, paths, request, filename=...)`` with a
    :class:`DownloadLink`; it signs the link and re-checks access when the
    link is used. The host streams the bytes with their content type and an
    attachment ``Content-Disposition``, outside the API worker. Without a
    provider this raises :class:`CapabilityUnavailable`.
    """
    if not isinstance(project, ProjectAccess):
        raise TypeError("download_link needs the ProjectAccess from project_access")
    archive = not isinstance(paths, str)
    members = [paths] if not archive else list(paths)
    if not members:
        raise AccessError("At least one file is required", 403)
    check_audience = project.is_guest is not False or project.audience_known is not True
    if check_audience and any(
        not may_open_project_file(project, member, places=places) for member in members
    ):
        raise ProjectNotFound()
    clean = tuple(_checked_member(project, member) for member in members)
    if archive:
        if (
            not isinstance(filename, str)
            or not filename.endswith(".zip")
            or filename.startswith(".")
            or not set(filename) <= _ARCHIVE_NAME_CHARS
        ):
            raise ValueError("an archive needs a plain *.zip filename")
        if len(set(clean)) != len(clean):
            raise ValueError("an archive lists each file once")
    provider = _provider("SCITEX_DOWNLOAD_LINKS")
    try:
        link = provider.download_link(
            project.id,
            clean if archive else clean[0],
            request,
            filename=filename if archive else None,
        )
    except (AccessError, CapabilityUnavailable):
        raise
    except Exception as exc:
        raise CapabilityUnavailable("Download links are unavailable") from exc
    if not isinstance(link, DownloadLink) or not isinstance(link.url, str):
        raise CapabilityUnavailable("Download link is invalid")
    if not (link.url.startswith("https://") or link.url.startswith("/")):
        raise CapabilityUnavailable("Download link is invalid")
    if link.url.startswith("//"):
        raise CapabilityUnavailable("Download link is invalid")
    return link


__all__ = [
    "PROJECT_ROLES",
    "AccessError",
    "CapabilityUnavailable",
    "DownloadLink",
    "ProjectAccess",
    "ProjectNotFound",
    "StorageBudget",
    "StorageRefused",
    "StoreAccess",
    "authenticated_user",
    "download_link",
    "is_hosted",
    "may_open_project_file",
    "open_project_file",
    "person_word",
    "project_access",
    "require_storage_write",
    "storage_budget",
    "store_access",
]
