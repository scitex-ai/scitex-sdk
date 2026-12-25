"""A host names the places of all its apps once, and an app that asks alone keeps them."""

from __future__ import annotations

import pytest

from scitex_sdk import grades
from scitex_sdk.grades import Place

SURVEYS = Place("data/surveys", "confidential")
INTERVIEWS = Place("data/interviews", "confidential")


@pytest.fixture
def project(tmp_path):
    for name in ("data/surveys/q1.csv", "data/interviews/a.txt", "notes.txt"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x")
    grades.set_grade(tmp_path, "notes.txt", "public")
    return tmp_path


@pytest.fixture
def host():
    """The host's part: ``host(provider)`` for one test."""
    yield grades.use_places
    grades.use_places(None)


def _fails():
    raise OSError("a folder cannot be read")


UNKNOWN = pytest.mark.parametrize("provider", [lambda: None, _fails], ids=["none", "error"])


def test_an_app_that_names_only_its_own_places_keeps_the_others(project, host):
    # Arrange
    host(lambda: (SURVEYS, INTERVIEWS))
    # Act
    refused = grades.check(project, "data/surveys/q1.csv", "internal", places=(INTERVIEWS,))
    # Assert
    assert refused.grade == "confidential"


def test_what_the_app_names_itself_still_counts(project, host):
    # Arrange
    host(lambda: ())
    # Act
    grade = grades.grade_of(project, "data/interviews/a.txt", places=(INTERVIEWS,))
    # Assert
    assert grade == "confidential"


def test_a_host_without_places_closes_nothing(project, host):
    # Arrange
    host(lambda: ())
    # Act
    refused = grades.check(project, "notes.txt", "public")
    # Assert
    assert refused is None


def test_without_a_host_only_the_named_places_count(project):
    # Arrange
    path = "data/surveys/q1.csv"
    # Act
    grade = grades.grade_of(project, path)
    # Assert
    assert grade == grades.unmarked()


@UNKNOWN
@pytest.mark.parametrize("folder", [False, True])
def test_while_the_host_does_not_know_everything_is_the_highest(project, host, provider, folder):
    # Arrange
    host(provider)
    # Act
    grade = grades.grade_of(project, "notes.txt", folder=folder)
    # Assert
    assert grade == grades.highest()


@UNKNOWN
def test_while_the_host_does_not_know_a_public_file_stays_in(project, host, provider):
    # Arrange
    host(provider)
    # Act
    refused = grades.check(project, "notes.txt", "internal")
    # Assert
    assert refused.grade == grades.highest()


@UNKNOWN
def test_while_the_host_does_not_know_no_project_is_public(tmp_path, host, provider):
    # Arrange
    (tmp_path / "a.txt").write_text("x")
    grades.set_grade(tmp_path, "a.txt", "public")
    grades.set_grade(tmp_path, ".scitex", "public")
    host(provider)
    # Act
    public = grades.all_public(tmp_path)
    # Assert
    assert public is False


@UNKNOWN
def test_while_the_host_does_not_know_no_grade_is_written(project, host, provider):
    # Arrange
    before = (project / grades.GRADES_FILE).read_bytes()
    host(provider)
    # Act
    try:
        grades.set_grade(project, "data/surveys/q1.csv", "public")
    except grades.GradesFileError:
        pass
    # Assert
    assert (project / grades.GRADES_FILE).read_bytes() == before


def test_an_app_does_not_open_a_file_in_a_place_of_another(project, host):
    # Arrange
    host(lambda: (SURVEYS,))
    # Act
    opened = grades.set_grade(project, "data/surveys/q1.csv", "public", only_if_ungraded=True)
    # Assert
    assert opened is None


# EOF
