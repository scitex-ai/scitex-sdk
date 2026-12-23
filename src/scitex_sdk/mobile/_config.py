"""What a mobile shell needs to know, from flags or from the app's manifest."""

from __future__ import annotations

import json
import re
import struct
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

DEFAULT_ACCENT = "#1a2a40"  # --color-primary of the light theme
ICON_SIZE = 1024
PERMISSIONS = ("camera", "microphone", "location")
MANIFEST_KEYS = ("url", "app_id", "name", "accent_color", "permissions")

_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
# What both stores accept: iOS has no "_", Android has no "-".
_APP_ID = re.compile(r"[a-z][a-z0-9]*(\.[a-z][a-z0-9]*)+")
_HOST = re.compile(r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?", re.IGNORECASE)


class MobileConfigError(ValueError):
    """The input cannot make a mobile app; the message names every reason."""


@dataclass(frozen=True)
class MobileConfig:
    """One app: checked when it is made, so a value in here is a good one."""

    name: str
    url: str
    app_id: str
    accent_color: str = DEFAULT_ACCENT
    icon: Path | None = None
    # permission -> the reason that the system shows to the user
    permissions: Mapping[str, str] = field(default_factory=dict)
    overrides: Path | None = None

    def __post_init__(self) -> None:
        errors = [
            *_name_errors(self.name),
            *_url_errors(self.url),
            *_app_id_errors(self.app_id),
            *_color_errors(self.accent_color),
            *_permission_errors(self.permissions),
            *(_icon_errors(self.icon) if self.icon else []),
        ]
        if errors:
            raise MobileConfigError("; ".join(errors))


def load_config(app_dir: str | Path | None = None, **flags: Any) -> MobileConfig:
    """Combine flags with the app's manifest. A flag that is set wins.

    ``app_dir`` holds ``_django/manifest.json`` (or ``manifest.json``) and may
    hold ``_mobile``. Order for each value: flag, the manifest's ``mobile``
    block, the manifest's ``label`` and ``accent_color``, the default.
    """
    values: dict[str, Any] = {}
    if app_dir is not None:
        app_dir = Path(app_dir)
        values = _from_manifest(app_dir)
        if (app_dir / "_mobile").is_dir():
            values["overrides"] = app_dir / "_mobile"
            if (app_dir / "_mobile" / "icon.png").is_file():
                values["icon"] = app_dir / "_mobile" / "icon.png"
    values.update({key: value for key, value in flags.items() if value})
    if values.get("icon"):
        values["icon"] = Path(values["icon"])
    for key in ("name", "url", "app_id"):
        values.setdefault(key, "")
    return MobileConfig(**values)


def manifest_errors(manifest: Mapping[str, Any]) -> list[str]:
    """Errors of the optional ``mobile`` block of a manifest.json."""
    if "mobile" not in manifest:
        return []
    block = manifest["mobile"]
    if not isinstance(block, dict):
        return ["manifest.json 'mobile' must be an object"]
    checks = {  # stx-allow: STX-SAC001
        "url": _url_errors,
        "app_id": _app_id_errors,
        "name": _name_errors,
        "accent_color": _color_errors,
        "permissions": _permission_errors,
    }
    errors = [
        f"unknown key {key!r} (use: {', '.join(MANIFEST_KEYS)})"
        for key in sorted(set(block) - set(MANIFEST_KEYS))
    ]
    for key, check in checks.items():
        if key in block:
            errors += check(block[key])
    return [f"manifest.json 'mobile': {error}" for error in errors]


def _from_manifest(app_dir: Path) -> dict[str, Any]:
    candidates = [app_dir / "_django" / "manifest.json", app_dir / "manifest.json"]
    path = next((path for path in candidates if path.is_file()), None)
    if path is None:
        raise MobileConfigError(
            f"no manifest.json in {app_dir / '_django'} or {app_dir}"
        )
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise MobileConfigError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(manifest, dict):
        raise MobileConfigError(f"{path} must hold an object")
    errors = manifest_errors(manifest)
    if errors:
        raise MobileConfigError("; ".join(errors))
    values: dict[str, Any] = {}
    if manifest.get("label"):
        values["name"] = manifest["label"]
    # Most manifests name a host's palette entry here; a phone needs the colour.
    if _HEX_COLOR.fullmatch(str(manifest.get("accent_color", ""))):
        values["accent_color"] = manifest["accent_color"]
    return {**values, **manifest.get("mobile", {})}


def _name_errors(name: Any) -> list[str]:
    if (
        isinstance(name, str)
        and name.strip()
        and name.isprintable()
        and len(name) <= 30
    ):
        return []
    return ["name must be 1 to 30 printable characters"]


def _url_errors(url: Any) -> list[str]:
    message = "url must be an https address without user, password or fragment"
    if not isinstance(url, str) or not url.isascii() or re.search(r"[\s\\\"<>]", url):
        return [message]
    try:
        parts = urlsplit(url)
        parts.port  # noqa: B018 - raises on a bad port
    except ValueError:
        return [message]
    good = (
        parts.scheme == "https"
        and _HOST.fullmatch(parts.hostname or "")
        and "@" not in parts.netloc
        and not parts.fragment
    )
    return [] if good else [message]


def _app_id_errors(app_id: Any) -> list[str]:
    if isinstance(app_id, str) and _APP_ID.fullmatch(app_id):
        return []
    return ["app id must look like org.example.app (small letters and digits)"]


def _color_errors(color: Any) -> list[str]:
    if isinstance(color, str) and _HEX_COLOR.fullmatch(color):
        return []
    return ["accent colour must look like #1a2a40"]


def _permission_errors(permissions: Any) -> list[str]:
    if not isinstance(permissions, Mapping):
        return ["permissions must map a permission to the reason shown to the user"]
    errors = [
        f"unknown permission {name!r} (use: {', '.join(PERMISSIONS)})"
        for name in permissions
        if name not in PERMISSIONS
    ]
    errors += [
        f"permission {name!r} needs a reason that the user can read"
        for name, reason in permissions.items()
        if not isinstance(reason, str) or not reason.strip()
    ]
    return errors


def _icon_errors(icon: Path) -> list[str]:
    try:
        with icon.open("rb") as file:
            head = file.read(26)
    except OSError as exc:
        return [f"icon cannot be read: {exc}"]
    if len(head) < 26 or not head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ["icon must be a PNG file"]
    width, height, _, color_type = struct.unpack(">IIBB", head[16:26])
    errors = []
    if (width, height) != (ICON_SIZE, ICON_SIZE):
        errors.append(
            f"icon must be {ICON_SIZE}x{ICON_SIZE} pixels, not {width}x{height}"
        )
    if color_type & 4:
        errors.append(
            "icon must not be transparent (the App Store refuses an alpha channel)"
        )
    return errors
