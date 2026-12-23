"""Tests for scitex_sdk.mobile._create — the projects that are written."""

from __future__ import annotations

import contextlib
import plistlib
import xml.etree.ElementTree as ET

import pytest

from scitex_sdk.mobile import MobileConfig, MobileConfigError, create_projects

RES = "android/app/src/main/res"
MANIFEST = "android/app/src/main/AndroidManifest.xml"
ANDROID = "{http://schemas.android.com/apk/res/android}"


def _config(**changes):
    values = dict(name="Demo", url="https://example.org/demo/", app_id="org.example.demo")
    return MobileConfig(**{**values, **changes})


def _android_permissions(root):
    found = ET.parse(root / MANIFEST).getroot().findall("uses-permission")
    return {item.get(f"{ANDROID}name").rpartition(".")[2] for item in found}


@pytest.fixture
def override(tmp_path):
    folder = tmp_path / "_mobile"
    (folder / "ios" / "App").mkdir(parents=True)
    (folder / "android").mkdir()
    return folder


@pytest.mark.parametrize(
    "name",
    [
        "ios/App.xcodeproj/project.pbxproj",
        "ios/App/WebViewController.swift",
        "ios/App/Assets.xcassets/AppIcon.appiconset/icon.png",
        "android/settings.gradle.kts",
        "android/app/src/main/kotlin/ai/scitex/shell/MainActivity.kt",
        f"{RES}/drawable-nodpi/icon.png",
    ],
)
def test_project_file_is_written(tmp_path, name):
    # Arrange
    output = tmp_path / "phone"
    # Act
    create_projects(_config(), output)
    # Assert
    assert (output / name).is_file()


def test_result_lists_exactly_the_written_files(tmp_path):
    # Arrange
    output = tmp_path / "phone"
    # Act
    result = create_projects(_config(), output)
    # Assert
    assert result["files"] == sorted(
        path.relative_to(output).as_posix()
        for path in output.rglob("*")
        if path.is_file()
    )


@pytest.mark.parametrize("name", ["ios/App.xcconfig", "android/app/build.gradle.kts"])
def test_app_id_is_in_both_projects(tmp_path, name):
    # Arrange
    create_projects(_config(), tmp_path / "phone")
    # Act
    text = (tmp_path / "phone" / name).read_text()
    # Assert
    assert "org.example.demo" in text


def test_no_placeholder_is_left(tmp_path):
    # Arrange
    output = tmp_path / "phone"
    # Act
    create_projects(_config(), output)
    # Assert
    assert [
        path
        for path in output.rglob("*")
        if path.is_file() and b"{{" in path.read_bytes()
    ] == []


def test_ios_info_holds_name_and_address(tmp_path):
    # Arrange
    create_projects(_config(name="A & <B>"), tmp_path)
    # Act
    info = plistlib.loads((tmp_path / "ios/Info.plist").read_bytes())
    # Assert
    assert (info["CFBundleDisplayName"], info["ShellURL"]) == (
        "A & <B>",
        "https://example.org/demo/",
    )


def test_ios_info_has_no_cleartext_exception(tmp_path):
    # Arrange
    create_projects(_config(), tmp_path)
    # Act
    info = plistlib.loads((tmp_path / "ios/Info.plist").read_bytes())
    # Assert
    assert "NSAppTransportSecurity" not in info


def test_android_refuses_cleartext(tmp_path):
    # Arrange
    create_projects(_config(), tmp_path)
    # Act
    application = ET.parse(tmp_path / MANIFEST).getroot().find("application")
    # Assert
    assert application.get(f"{ANDROID}usesCleartextTraffic") == "false"


def test_android_name_is_escaped(tmp_path):
    # Arrange
    create_projects(_config(name="""@It's "A" & <B>"""), tmp_path)
    # Act
    values = ET.parse(tmp_path / RES / "values/shell.xml").getroot()
    # Assert
    assert values.find("string[@name='app_name']").text == r'''"@It\'s \"A\" & <B>"'''


def test_no_android_permission_but_internet_by_default(tmp_path):
    # Arrange
    create_projects(_config(), tmp_path)
    # Act
    permissions = _android_permissions(tmp_path)
    # Assert
    assert permissions == {"INTERNET"}


def test_asked_permission_reaches_the_android_manifest(tmp_path):
    # Arrange
    create_projects(_config(permissions={"camera": "To scan."}), tmp_path)
    # Act
    permissions = _android_permissions(tmp_path)
    # Assert
    assert permissions == {"INTERNET", "CAMERA"}


def test_no_page_permission_on_ios_by_default(tmp_path):
    # Arrange
    create_projects(_config(), tmp_path)
    # Act
    info = plistlib.loads((tmp_path / "ios/Info.plist").read_bytes())
    # Assert
    assert (
        info["ShellPermissions"],
        "NSLocationWhenInUseUsageDescription" in info,
    ) == ([], False)


def test_asked_permission_shows_its_reason_on_ios(tmp_path):
    # Arrange
    create_projects(_config(permissions={"location": "To find the site."}), tmp_path)
    # Act
    info = plistlib.loads((tmp_path / "ios/Info.plist").read_bytes())
    # Assert
    assert info["NSLocationWhenInUseUsageDescription"] == "To find the site."


@pytest.mark.parametrize(
    "word",
    [
        "addJavascriptInterface",
        "setWebContentsDebuggingEnabled",
        "WKScriptMessageHandler",
    ],
)
def test_shells_have_no_bridge_and_no_debug_switch(tmp_path, word):
    # Arrange
    create_projects(_config(), tmp_path)
    # Act
    sources = [*tmp_path.rglob("*.kt"), *tmp_path.rglob("*.swift")]
    # Assert
    assert [path for path in sources if word in path.read_text()] == []


def test_override_replaces_a_shared_file(tmp_path, override):
    # Arrange
    (override / "ios/App/OfflineView.swift").write_text("// mine\n")
    # Act
    create_projects(_config(overrides=override), tmp_path / "phone")
    # Assert
    assert (tmp_path / "phone/ios/App/OfflineView.swift").read_text() == "// mine\n"


def test_override_adds_a_file(tmp_path, override):
    # Arrange
    (override / "android/notes.txt").write_text("mine\n")
    # Act
    create_projects(_config(overrides=override), tmp_path / "phone")
    # Assert
    assert (tmp_path / "phone/android/notes.txt").read_text() == "mine\n"


def test_override_leaves_the_other_shared_files(tmp_path, override):
    # Arrange
    (override / "ios/App/OfflineView.swift").write_text("// mine\n")
    # Act
    create_projects(_config(overrides=override), tmp_path / "phone")
    # Assert
    assert (tmp_path / "phone/ios/App/Shell.swift").is_file()


def test_linked_override_is_refused(tmp_path, override):
    # Arrange
    (override / "ios/App/Secret.swift").symlink_to(__file__)
    # Act
    refused = pytest.raises(MobileConfigError, match="is a link")
    # Assert
    with refused:
        create_projects(_config(overrides=override), tmp_path / "phone")


def test_folder_that_holds_something_is_refused(tmp_path):
    # Arrange
    (tmp_path / "mine.txt").write_text("keep")
    # Act
    refused = pytest.raises(MobileConfigError, match="not an empty folder")
    # Assert
    with refused:
        create_projects(_config(), tmp_path)


def test_refusal_leaves_the_folder_as_it_was(tmp_path):
    # Arrange
    (tmp_path / "mine.txt").write_text("keep")
    # Act
    with contextlib.suppress(MobileConfigError):
        create_projects(_config(), tmp_path)
    # Assert
    assert [path.name for path in tmp_path.iterdir()] == ["mine.txt"]


def test_dry_run_writes_nothing(tmp_path):
    # Arrange
    output = tmp_path / "phone"
    # Act
    create_projects(_config(), output, dry_run=True)
    # Assert
    assert not output.exists()
