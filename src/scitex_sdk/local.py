"""Single-user standalone providers for the same leaf capability contract."""

from pathlib import Path
from uuid import UUID

from scitex_sdk.host import CapabilityUnavailable, StoreAccess
from scitex_sdk.ui import project_scope


def _root(fallback=None):
    from django.conf import settings

    root = getattr(settings, "SCITEX_LOCAL_PROJECT_ROOT", fallback)
    if root is None:
        raise CapabilityUnavailable("The local project root is unavailable")
    return Path(root).resolve()


class LocalProjectProvider(project_scope.LocalProjectProvider):
    def __init__(self, *, fallback_root=None):
        super().__init__(_root(fallback_root))

    def list_projects(self, request=None):
        return [
            project_scope.ProjectEntry(id=entry.id, name=entry.name)
            for entry in super().list_projects(request)
            if _project_path(self.root, entry.id) is not None
        ]


def _project_path(root: Path, project_id: str) -> Path | None:
    path = root / project_id
    if path.parent != root or path.name.startswith(".") or path.is_symlink():
        return None
    return path if path.is_dir() else None


class LocalProjectStorage:
    def project_path(self, project_id, request):
        path = _project_path(_root(), project_id)
        return str(path) if path is not None else None

    def can_write(self, project_id, request):
        return self.project_path(project_id, request) is not None

    def project_role(self, project_id, request):
        return "owner"


class LocalProjectStore:
    def store_access(self, project_id, request):
        from django.conf import settings

        if LocalProjectStorage().project_path(project_id, request) is None:
            raise CapabilityUnavailable("Project not available")
        entry = getattr(settings, "SCITEX_LOCAL_PROJECT_STORES", {}).get(project_id)
        if not entry:
            raise CapabilityUnavailable(
                "Private store is not configured for this project"
            )
        try:
            return StoreAccess(
                tenant_id=UUID(entry["tenant_id"]),
                dsn=entry["dsn"],
                project_scope=entry["project_scope"],
                owner_role=entry["owner_role"],
            )
        except (KeyError, ValueError, TypeError, AttributeError) as exc:
            raise CapabilityUnavailable(
                "Private store configuration is invalid"
            ) from exc
