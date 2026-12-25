"""App layout — required files, and the manifest reads every check depends on."""

from __future__ import annotations

import json
from pathlib import Path

#: Folders of a project that are never its Python package.
_NOT_A_PACKAGE = {"node_modules", "tests", "docs", "examples", "dist", "build", "venv"}

REQUIRED_FILES = [
    "apps.py",
    "views.py",
    "urls.py",
    "LICENSE",
    "README.md",
    "manifest.json",
]


def package_dir(app_dir: str | Path) -> Path:
    """The folder with the app's ``manifest.json``: *app_dir* itself, or one inside it.

    ``scitex-sdk app init`` puts the Python package one folder below the project
    (``my_app/my_app/manifest.json``, beside ``pyproject.toml``, ``LICENSE`` and
    ``README.md``). Older apps keep everything in one folder. A check may be given
    either folder of the first layout, or the one folder of the second.

    With several candidates the one named like the project is taken. Without such
    a one nothing is guessed: *app_dir* comes back, and the manifest is reported
    as missing.
    """
    root = Path(app_dir)
    if (root / "manifest.json").exists() or not root.is_dir():
        return root
    inner = [
        folder
        for folder in sorted(root.iterdir())
        if folder.is_dir()
        and not folder.name.startswith(".")
        and folder.name not in _NOT_A_PACKAGE
        and (folder / "manifest.json").is_file()
    ]
    if len(inner) > 1:
        project = root.resolve().name.replace("-", "_")
        inner = [folder for folder in inner if folder.name == project]
    return inner[0] if len(inner) == 1 else root


def project_dir(app_dir: str | Path) -> Path:
    """The folder with ``LICENSE`` and ``README.md``: that of ``pyproject.toml``."""
    package = package_dir(app_dir)
    outer = package.resolve().parent
    if not (package / "pyproject.toml").exists() and (outer / "pyproject.toml").is_file():
        return outer
    return package


def validate_structure(app_dir: str | Path) -> list[str]:
    """Check that required files exist."""
    errors = []
    root = Path(app_dir)

    if not root.exists():
        return [f"App directory does not exist: {root}"]

    project = project_dir(root)
    root = package_dir(root)
    is_embedded = _is_embedded_package(root)
    frontend_type = _get_frontend_type(root)

    # Core files always required
    always_required = ["views.py", "urls.py", "manifest.json"]
    # Standalone-only files (embedded packages have these at package root)
    standalone_required = {"apps.py": [root]}
    # They describe the project, and the package may lie one folder below it.
    standalone_required |= dict.fromkeys(["LICENSE", "README.md"], [root, project])

    for required in always_required:
        if not (root / required).exists():
            errors.append(f"Missing required file: {required}")

    if not is_embedded:
        for required, folders in standalone_required.items():
            if not any((folder / required).exists() for folder in folders):
                errors.append(f"Missing required file: {required}")

    # Check template pattern (skip for React/bridge apps and embedded packages)
    app_name = _get_app_name(root)
    if app_name and not is_embedded and frontend_type != "react":
        partial = root / "templates" / app_name / "index_partial.html"
        if not partial.exists():
            errors.append(f"Missing template: templates/{app_name}/index_partial.html")

    # Check agents config (skip for embedded packages)
    if not is_embedded:
        agents_paths = [
            root / ".agents" / "agents.json",
            root / ".agents" / "README.md",
        ]
        if not any(p.exists() for p in agents_paths):
            errors.append(
                "Missing agents config: .agents/agents.json or .agents/README.md"
            )

    return errors


def _is_embedded_package(root: Path) -> bool:
    """Return True if the app is embedded inside a Python package.

    Detection: manifest declares ``embedded_package: true``, OR the
    directory name starts with ``_`` (e.g. ``_django``).
    """
    # Convention: _django/ is a private package directory
    if root.name.startswith("_"):
        return True
    manifest_path = root / "manifest.json"
    if manifest_path.exists():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            return bool(data.get("embedded_package", False))
        except (json.JSONDecodeError, OSError):
            pass
    return False


def _get_frontend_type(root: Path) -> str:
    """Return frontend_type from manifest, or empty string."""
    manifest_path = root / "manifest.json"
    if manifest_path.exists():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            return data.get("frontend_type", "")
        except (json.JSONDecodeError, OSError):
            pass
    return ""


def _get_app_name(root: Path) -> str:
    """Derive app name from manifest or directory name."""
    manifest_path = root / "manifest.json"
    if manifest_path.exists():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            return data.get("name", "")
        except (json.JSONDecodeError, OSError):
            pass
    return root.name


# EOF
