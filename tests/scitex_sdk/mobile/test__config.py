"""Tests for scitex_sdk.mobile._config — flags, manifest and refusals."""

from __future__ import annotations

import json
import struct

import pytest

from scitex_sdk.mobile import MobileConfigError, load_config, manifest_errors
from scitex_sdk.mobile._create import _plain_icon

GOOD = dict(name="Demo", url="https://example.org/demo/", app_id="org.example.demo")


def _app(tmp_path, **manifest):
    folder = tmp_path / "demo_app"
    (folder / "_django").mkdir(parents=True)
    (folder / "_django" / "manifest.json").write_text(json.dumps(manifest))
    return folder


def _png(path, width=1024, height=1024, color_type=2):
    head = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + head)
    return path


@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://example.org/",
        "example.org",
        "https://",
        "https://user:secret@example.org/",
        "https://example.org/#part",
        "https://example.org:bad/",
        "https://example.org/a b",
        "javascript:alert(1)",
        "file:///etc/hosts",
    ],
)
def test_url_that_is_not_plain_https_is_refused(url):
    # Arrange
    flags = {**GOOD, "url": url}
    # Act
    refused = pytest.raises(MobileConfigError, match="https")
    # Assert
    with refused:
        load_config(**flags)


@pytest.mark.parametrize(
    "app_id",
    [
        "",
        "demo",
        "org.example.my-app",
        "org.example.my_app",
        "Org.Example",
        "org.1a",
        "org.a\n",
    ],
)
def test_app_id_that_a_store_refuses_is_refused(app_id):
    # Arrange
    flags = {**GOOD, "app_id": app_id}
    # Act
    refused = pytest.raises(MobileConfigError, match="app id")
    # Assert
    with refused:
        load_config(**flags)


@pytest.mark.parametrize("name", ["", "  ", "a" * 31, "two\nlines"])
def test_bad_name_is_refused(name):
    # Arrange
    flags = {**GOOD, "name": name}
    # Act
    refused = pytest.raises(MobileConfigError, match="name")
    # Assert
    with refused:
        load_config(**flags)


def test_accent_colour_that_is_not_hex_is_refused():
    # Arrange
    flags = {**GOOD, "accent_color": "navy"}
    # Act
    refused = pytest.raises(MobileConfigError, match="accent")
    # Assert
    with refused:
        load_config(**flags)


@pytest.mark.parametrize("permissions", [{"contacts": "why"}, {"camera": ""}])
def test_bad_permission_is_refused(permissions):
    # Arrange
    flags = {**GOOD, "permissions": permissions}
    # Act
    refused = pytest.raises(MobileConfigError, match="permission")
    # Assert
    with refused:
        load_config(**flags)


def test_every_error_is_reported_at_once():
    # Arrange
    flags = {**GOOD, "url": "http://x", "app_id": "x"}
    # Act
    refused = pytest.raises(MobileConfigError, match="https.*; app id")
    # Assert
    with refused:
        load_config(**flags)


def test_icon_of_another_size_is_refused(tmp_path):
    # Arrange
    icon = _png(tmp_path / "icon.png", width=512, height=512)
    # Act
    refused = pytest.raises(MobileConfigError, match="1024x1024")
    # Assert
    with refused:
        load_config(**GOOD, icon=icon)


def test_transparent_icon_is_refused(tmp_path):
    # Arrange
    icon = _png(tmp_path / "icon.png", color_type=6)
    # Act
    refused = pytest.raises(MobileConfigError, match="transparent")
    # Assert
    with refused:
        load_config(**GOOD, icon=icon)


def test_icon_that_is_not_png_is_refused(tmp_path):
    # Arrange
    icon = tmp_path / "icon.png"
    icon.write_text("not a picture, but long enough to hold a header")
    # Act
    refused = pytest.raises(MobileConfigError, match="PNG")
    # Assert
    with refused:
        load_config(**GOOD, icon=icon)


def test_manifest_gives_every_value(tmp_path):
    # Arrange
    app = _app(
        tmp_path,
        label="Demo",
        accent_color="#112233",
        mobile={
            "url": GOOD["url"],
            "app_id": GOOD["app_id"],
            "permissions": {"camera": "To scan."},
        },
    )
    # Act
    config = load_config(app)
    # Assert
    assert (
        config.name,
        config.url,
        config.app_id,
        config.accent_color,
        config.permissions,
    ) == (
        "Demo",
        GOOD["url"],
        GOOD["app_id"],
        "#112233",
        {"camera": "To scan."},
    )


def test_flag_wins_over_manifest(tmp_path):
    # Arrange
    app = _app(
        tmp_path, label="Demo", mobile={"url": GOOD["url"], "app_id": GOOD["app_id"]}
    )
    # Act
    config = load_config(app, name="Other")
    # Assert
    assert config.name == "Other"


def test_palette_name_in_manifest_is_not_taken_as_colour(tmp_path):
    # Arrange
    app = _app(tmp_path, label="Demo", accent_color="store")
    # Act
    config = load_config(app, url=GOOD["url"], app_id=GOOD["app_id"])
    # Assert
    assert config.accent_color == "#1a2a40"


def test_icon_beside_the_overrides_is_used(tmp_path):
    # Arrange
    app = _app(tmp_path, label="Demo")
    (app / "_mobile").mkdir()
    (app / "_mobile" / "icon.png").write_bytes(_plain_icon("#112233"))
    # Act
    config = load_config(app, url=GOOD["url"], app_id=GOOD["app_id"])
    # Assert
    assert config.icon == app / "_mobile" / "icon.png"


def test_app_folder_without_manifest_is_refused(tmp_path):
    # Arrange
    folder = tmp_path
    # Act
    refused = pytest.raises(MobileConfigError, match="no manifest.json")
    # Assert
    with refused:
        load_config(folder, **GOOD)


def test_manifest_without_mobile_block_has_no_errors():
    # Arrange
    manifest = {"name": "demo_app"}
    # Act
    errors = manifest_errors(manifest)
    # Assert
    assert errors == []


@pytest.mark.parametrize(
    "block", ["yes", {"adress": "x"}, {"url": "http://x"}, {"url": 3}]
)
def test_bad_mobile_block_has_one_error(block):
    # Arrange
    manifest = {"mobile": block}
    # Act
    errors = manifest_errors(manifest)
    # Assert
    assert len(errors) == 1
