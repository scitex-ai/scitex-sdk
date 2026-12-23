"""Write ready-to-build iOS and Android projects for one web app."""

from __future__ import annotations

import json
import plistlib
import struct
import zlib
from pathlib import Path
from xml.sax.saxutils import escape

from ._config import ICON_SIZE, MobileConfig, MobileConfigError

PLATFORMS = ("ios", "android")
_SHELLS = Path(__file__).resolve().parent / "_shells"
_ASSETS = "ios/App/Assets.xcassets"
_RES = "android/app/src/main/res"
_IOS_REASON = {
    "camera": "NSCameraUsageDescription",
    "microphone": "NSMicrophoneUsageDescription",
    "location": "NSLocationWhenInUseUsageDescription",
}
_ANDROID_PERMISSION = {
    "camera": ("CAMERA",),
    "microphone": ("RECORD_AUDIO", "MODIFY_AUDIO_SETTINGS"),
    "location": ("ACCESS_COARSE_LOCATION",),
}


def create_projects(
    config: MobileConfig, output_dir: str | Path, *, dry_run: bool = False
) -> dict[str, object]:
    """Write ``ios/`` and ``android/`` into ``output_dir`` and say what was written.

    Refuses a folder that already holds something. With ``dry_run`` every check
    is made and nothing is written.
    """
    output = Path(output_dir)
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise MobileConfigError(f"{output} is not an empty folder; nothing was written")
    overrides = _override_files(config.overrides)
    files = {**_shared_files(config), **overrides}
    if not dry_run:
        for name, content in files.items():
            target = output / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
    return {  # stx-allow: STX-SAC001
        "output": str(output),
        "name": config.name,
        "url": config.url,
        "app_id": config.app_id,
        "accent_color": config.accent_color,
        "icon": str(config.icon) if config.icon else "placeholder",
        "permissions": sorted(config.permissions),
        "files": sorted(files),
        "overrides": sorted(overrides),
        "written": not dry_run,
    }


def _shared_files(config: MobileConfig) -> dict[str, bytes]:
    files = {name: path.read_bytes() for name, path in _walk(_SHELLS)}
    app_id = config.app_id.encode()
    for name in ("ios/App.xcconfig", "android/app/build.gradle.kts"):
        files[name] = files[name].replace(b"{{APP_ID}}", app_id)

    info = plistlib.loads(files["ios/Info.plist"])
    info["CFBundleDisplayName"] = config.name
    info["ShellURL"] = config.url
    info["ShellPermissions"] = sorted(config.permissions)
    info.update({_IOS_REASON[key]: why for key, why in config.permissions.items()})
    files["ios/Info.plist"] = plistlib.dumps(info)

    lines = [
        f'<uses-permission android:name="android.permission.{name}" />'
        for key in sorted(config.permissions)
        for name in _ANDROID_PERMISSION[key]
    ]
    if "camera" in config.permissions:
        lines.append(
            '<uses-feature android:name="android.hardware.camera" android:required="false" />'
        )
    manifest = "android/app/src/main/AndroidManifest.xml"
    files[manifest] = files[manifest].replace(
        b"    <!-- {{PERMISSIONS}} -->\n",
        "".join(f"    {line}\n" for line in lines).encode(),
    )
    files[f"{_RES}/values/shell.xml"] = _android_values(config)

    icon = config.icon.read_bytes() if config.icon else _plain_icon(config.accent_color)
    files[f"{_ASSETS}/AppIcon.appiconset/icon.png"] = icon
    files[f"{_RES}/drawable-nodpi/icon.png"] = icon
    files[f"{_ASSETS}/Contents.json"] = _asset()
    files[f"{_ASSETS}/AppIcon.appiconset/Contents.json"] = _asset(
        images=[
            {
                "filename": "icon.png",
                "idiom": "universal",
                "platform": "ios",
                "size": f"{ICON_SIZE}x{ICON_SIZE}",
            }
        ]
    )
    red, green, blue = (f"0x{part:02X}" for part in _rgb(config.accent_color))
    files[f"{_ASSETS}/AccentColor.colorset/Contents.json"] = _asset(
        colors=[
            {
                "idiom": "universal",
                "color": {
                    "color-space": "srgb",
                    "components": {
                        "red": red,
                        "green": green,
                        "blue": blue,
                        "alpha": "1.000",
                    },
                },
            }
        ]
    )
    return files


def _override_files(folder: Path | None) -> dict[str, bytes]:
    """The app's own files under ``_mobile/ios`` and ``_mobile/android``."""
    if folder is None:
        return {}
    return {
        f"{platform}/{name}": path.read_bytes()
        for platform in PLATFORMS
        for name, path in _walk(folder / platform)
    }


def _walk(folder: Path) -> list[tuple[str, Path]]:
    found = []
    for path in sorted(folder.rglob("*")):
        if path.is_symlink():
            raise MobileConfigError(f"{path} is a link; put the file itself there")
        if path.is_file() and path.name != ".DS_Store":
            found.append((path.relative_to(folder).as_posix(), path))
    return found


def _android_values(config: MobileConfig) -> bytes:
    items = "".join(
        f"        <item>{name}</item>\n" for name in sorted(config.permissions)
    )
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<!-- Written by `scitex-sdk mobile create`. -->\n"
        "<resources>\n"
        f'    <string name="app_name" translatable="false">{_android_text(config.name)}</string>\n'
        f'    <string name="shell_url" translatable="false">{_android_text(config.url)}</string>\n'
        f'    <color name="accent">{config.accent_color}</color>\n'
        f'    <string-array name="shell_permissions" translatable="false">\n{items}    </string-array>\n'
        "</resources>\n"
    ).encode()


def _android_text(value: str) -> str:
    """Quoted for an Android string resource; the quotes also keep "@" and "?" plain."""
    value = value.replace("\\", "\\\\").replace('"', '\\"').replace("'", "\\'")
    return f'"{escape(value)}"'


def _asset(**content: object) -> bytes:
    return json.dumps(
        {**content, "info": {"author": "xcode", "version": 1}}, indent=2
    ).encode()


def _rgb(color: str) -> bytes:
    return bytes.fromhex(color[1:])


def _plain_icon(color: str) -> bytes:
    """A one-colour PNG, for an app that has no icon yet."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data))
        )

    rows = (b"\0" + _rgb(color) * ICON_SIZE) * ICON_SIZE
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", ICON_SIZE, ICON_SIZE, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows, 9))
        + chunk(b"IEND", b"")
    )
