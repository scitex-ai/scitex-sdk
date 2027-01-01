"""The selected endpoint needs an explicit decision for the selected project."""

import pytest
from django.test import RequestFactory, override_settings

from scitex_sdk import grades
from scitex_sdk.host import AccessError
from scitex_sdk.local import LocalProjectStorage


@pytest.fixture
def clearance_setup(tmp_path):
    project_root = tmp_path / "projects"
    (project_root / "assay").mkdir(parents=True)
    (project_root / "control").mkdir()
    policy_dir = tmp_path / "server"
    policy_dir.mkdir()
    limits = {"lab": "confidential"}
    with override_settings(
        SCITEX_APP_MODE="standalone",
        SCITEX_LOCAL_PROJECT_ROOT=project_root,
        SCITEX_PROJECT_PROVIDER="scitex_sdk.local.LocalProjectProvider",
        SCITEX_PROJECT_STORAGE="scitex_sdk.local.LocalProjectStorage",
        SCITEX_ENDPOINT_CLEARANCE_DIR=policy_dir,
        SCITEX_ENDPOINT_CLEARANCE_LIMIT=limits.get,
        SCITEX_ENDPOINT_CLEARANCE_ACTOR=lambda request: "person-42",
    ):
        yield RequestFactory(), limits


def test_unset_policy_refuses_public(clearance_setup):
    # Arrange
    factory, _ = clearance_setup
    request = factory.get("/")
    # Act
    allowed = grades.endpoint_may_receive(request, "assay", "lab", "public")
    # Assert
    assert allowed is False


@pytest.mark.parametrize(
    "project,grade,limit,allowed",
    [
        ("assay", "internal", "confidential", True),
        ("assay", "confidential", "confidential", False),
        ("assay", "internal", "public", False),
        ("assay", "public", None, False),
        ("control", "public", "confidential", False),
    ],
)
def test_both_ceilings_apply(clearance_setup, project, grade, limit, allowed):
    # Arrange
    factory, limits = clearance_setup
    grades.set_endpoint_clearance(factory.get("/"), "assay", "lab", "internal")
    limits["lab"] = limit
    request = factory.get("/")
    # Act
    result = grades.endpoint_may_receive(request, project, "lab", grade)
    # Assert
    assert result is allowed


def test_revocation_remains_visible_in_settings(clearance_setup):
    # Arrange
    factory, _ = clearance_setup
    request = factory.get("/")
    grades.set_endpoint_clearance(request, "assay", "lab", "internal")
    decision = grades.set_endpoint_clearance(request, "assay", "lab", None)
    # Act
    saved = grades.endpoint_clearances(request, "assay")
    # Assert
    assert saved == {"lab": decision}


def test_actor_must_be_verified(clearance_setup):
    # Arrange
    factory, _ = clearance_setup
    request = factory.get("/")
    # Act
    with override_settings(SCITEX_ENDPOINT_CLEARANCE_ACTOR=lambda request: None):
        # Assert
        with pytest.raises(AccessError, match="verified human"):
            grades.set_endpoint_clearance(request, "assay", "lab", "public")



class _ReadOnlyProjectStorage(LocalProjectStorage):
    def can_write(self, project_id, request):
        return False


def test_verified_person_with_read_access_cannot_write_policy(clearance_setup):
    # Arrange
    factory, _ = clearance_setup
    request = factory.get("/")
    # Act
    with override_settings(SCITEX_PROJECT_STORAGE=_ReadOnlyProjectStorage):
        # Assert
        with pytest.raises(AccessError, match="Write access required"):
            grades.set_endpoint_clearance(request, "assay", "lab", "public")


def test_revoked_endpoint_cannot_receive_public(clearance_setup):
    # Arrange
    factory, _ = clearance_setup
    request = factory.get("/")
    grades.set_endpoint_clearance(request, "assay", "lab", "internal")
    grades.set_endpoint_clearance(request, "assay", "lab", None)
    # Act
    allowed = grades.endpoint_may_receive(request, "assay", "lab", "public")
    # Assert
    assert allowed is False


@pytest.mark.parametrize(
    "path,allowed",
    [
        ("readme.txt", True),
        ("readme.txt ", False),
        ("private", False),
        ("../assay/readme.txt", False),
    ],
)
def test_path_check_uses_the_actual_file_and_folder_grades(
    tmp_path, clearance_setup, path, allowed
):
    # Arrange
    factory, _ = clearance_setup
    root = tmp_path / "projects" / "assay"
    (root / "readme.txt").write_text("Demo information")
    (root / "readme.txt ").write_text("A differently named file")
    (root / "private").mkdir()
    (root / "private" / "notes.txt").write_text("A synthetic private note")
    grades.set_grade(root, "readme.txt", "public")
    grades.set_grade(root, "private/notes.txt", "confidential")
    request = factory.get("/")
    grades.set_endpoint_clearance(request, "assay", "lab", "internal")
    # Act
    result = grades.endpoint_may_receive_path(request, "assay", "lab", path)
    # Assert
    assert result is allowed
