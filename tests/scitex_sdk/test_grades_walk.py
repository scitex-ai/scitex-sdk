"""Names, unreadable folders and links: cases in which a stated grade must not be missed."""

import json
import os
import unicodedata

import pytest

from scitex_sdk import grades
from scitex_sdk.grades import Place

PLACES = (Place("data/surveys", "confidential"),)
CONFIDENTIAL = '{"confidentiality": "confidential"}'


@pytest.fixture
def project(tmp_path):
    for name in ("data/surveys/x.csv", "data/public/report.csv", "data/notes.md"):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("words", encoding="utf-8")
    return tmp_path


def _rules(root, *pairs):
    (root / ".scitex").mkdir(exist_ok=True)
    rules = [{"path": path, "grade": grade} for path, grade in pairs]
    (root / grades.GRADES_FILE).write_text(json.dumps({"grades": rules}), encoding="utf-8")


@pytest.mark.parametrize("written", ["./talks/", "talks//", "/talks", "talks/."])
def test_a_rule_counts_however_its_path_is_written(project, written):
    # Arrange
    (project / "talks").mkdir()
    (project / "talks/a.txt").write_text("words", encoding="utf-8")
    _rules(project, ("*", "public"), (written, "confidential"))
    # Act
    answers = [grades.check(project, path, "internal") for path in ("talks/a.txt", "talks")]
    # Assert
    assert all(answer and answer.grade == "confidential" for answer in answers)


@pytest.mark.parametrize("on_disk, in_rule", [("NFD", "NFC"), ("NFC", "NFD")])
def test_a_name_is_the_same_composed_or_decomposed(project, on_disk, in_rule):
    """A name typed by a person, and the same name on a file that came from a Mac."""
    # Arrange
    disk, typed = (unicodedata.normalize(form, "データ") for form in (on_disk, in_rule))
    (project / disk).mkdir()
    (project / disk / "a.txt").write_text("words", encoding="utf-8")
    _rules(project, ("*", "public"), (f"{typed}/", "confidential"))
    # Act
    by_rule = [grades.check(project, path, "internal") for path in (f"{disk}/a.txt", disk)]
    _rules(project, ("notes.md", "public"))
    by_place = grades.check(project, f"{disk}/a.txt", "internal", places=(Place(typed, "confidential"),))
    # Assert
    assert disk != typed and all(by_rule) and by_place.grade == "confidential"


def test_a_graded_file_with_brackets_in_its_name_keeps_its_grade(project):
    # Arrange
    (project / "report[1].pdf").write_text("words", encoding="utf-8")
    _rules(project, ("*", "public"))
    # Act
    answered = grades.set_grade(project, "report[1].pdf", "confidential")
    # Assert
    assert answered == "confidential" and grades.check(project, "report[1].pdf", "internal") is not None


def test_opening_a_file_with_brackets_opens_no_other_file(project):
    # Arrange
    names = ("report[1].pdf", "report1.pdf", "notes?.md", "notes1.md")
    for name in names:
        (project / name).write_text("words", encoding="utf-8")
    # Act
    for name in ("report[1].pdf", "notes?.md"):
        grades.set_grade(project, name, "public")
    leaving = [name for name in names if grades.check(project, name, "public") is None]
    # Assert
    assert leaving == ["report[1].pdf", "notes?.md"]


def test_grading_a_file_keeps_a_pattern_written_with_the_same_text(project):
    # Arrange
    for name in ("report[1].pdf", "report1.pdf"):
        (project / name).write_text("words", encoding="utf-8")
    _rules(project, ("*", "public"), ("report[1].pdf", "confidential"))  # by hand: a pattern, for report1.pdf
    # Act
    grades.set_grade(project, "report[1].pdf", "public")
    answers = [grades.check(project, name, "public") for name in ("report[1].pdf", "report1.pdf")]
    # Assert
    assert answers[0] is None and answers[1].grade == "confidential"


def test_exact_is_true_or_false(project):
    # Arrange
    text = 'grades: [{path: a, grade: public, exact: "yes"}]'
    # Act
    with pytest.raises(grades.GradesFileError) as refused:
        grades.parse(text)
    # Assert
    assert "exact" in str(refused.value)


def test_a_rule_is_brought_into_its_compared_form_once(project, monkeypatch):
    """One rule for each source: thousands of files against hundreds of rules."""
    # Arrange
    _rules(project, *((f"sources/s{number}/", "public") for number in range(200)))
    folder = project / "many"
    folder.mkdir()
    for number in range(100):
        (folder / f"{number}.txt").write_text("words", encoding="utf-8")
    calls, key = [], grades._key
    monkeypatch.setattr(grades, "_key", lambda path: calls.append(path) or key(path))
    # Act
    grades.check(project, "many", "internal")
    # Assert
    assert len(calls) < 1_000  # 200 rules + a few per file, not 200 x 100


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads everything")
def test_a_folder_that_cannot_be_read_closes_the_folder_above(project):
    # Arrange
    hidden = project / "data/public/hidden"
    hidden.mkdir()
    (hidden / "source.json").write_text(CONFIDENTIAL, encoding="utf-8")
    _rules(project, ("*", "public"))
    hidden.chmod(0)
    # Act
    try:
        answer = grades.check(project, "data/public", "internal")
        recorded = grades.recorded_grade(project, "data/public")
    finally:
        hidden.chmod(0o755)
    # Assert
    assert answer is not None and recorded == "confidential"


def test_a_project_is_all_public_only_with_its_records_places_and_links(project, tmp_path_factory):
    # Arrange
    _rules(project, ("*", "public"))
    (project / ".git").mkdir()
    (project / ".git/source.json").write_text(CONFIDENTIAL, encoding="utf-8")
    # Act
    plain, with_places = grades.all_public(project), grades.all_public(project, places=PLACES)
    link = project / "data/out"
    link.symlink_to(tmp_path_factory.mktemp("elsewhere"))
    with_link = grades.all_public(project)
    link.unlink()
    (project / "data/public/source.json").write_text(CONFIDENTIAL, encoding="utf-8")
    with_record = grades.all_public(project)
    # Assert
    assert (plain, with_places, with_link, with_record) == (True, False, False, False)


def test_folders_linked_to_each_other_are_each_looked_into_once(project, monkeypatch):
    """A chain of folders with three links each to the next: 3 to the 29th ways, 30 folders."""
    # Arrange
    _rules(project, ("*", "public"))
    for number in range(30):
        (project / f"c{number}").mkdir()
    for number in range(29):
        for link in range(3):
            (project / f"c{number}/l{link}").symlink_to(project / f"c{number + 1}")
    looked_into, scandir = [], os.scandir
    monkeypatch.setattr(grades.os, "scandir", lambda folder: looked_into.append(str(folder)) or scandir(folder))
    # Act
    answer = grades.check(project, "c0", "public")
    # Assert
    assert answer is None and len(looked_into) == len(set(looked_into)) == 30


def test_one_count_covers_everything_an_answer_reaches(project, monkeypatch):
    # Arrange
    _rules(project, ("*", "public"))
    for folder in ("m0", "m1"):
        (project / folder).mkdir()
        for number in range(6):
            (project / folder / f"{number}.txt").write_text("words", encoding="utf-8")
    (project / "m0/next").symlink_to(project / "m1")
    monkeypatch.setattr(grades, "MAX_RECORD_ENTRIES", 10)
    # Act
    alone, together = (grades.check(project, folder, "public") for folder in ("m1", "m0"))
    # Assert
    assert alone is None and together.grade == "confidential"


def test_a_wildcard_rule_for_names_under_a_link_counts(project):
    # Arrange
    _rules(project, ("*", "public"), ("shown/*.csv", "confidential"))
    (project / "shown").mkdir()
    (project / "shown/reports").symlink_to(project / "data/public")
    # Act
    answer = grades.check(project, "shown/reports", "internal")
    # Assert
    assert answer is not None
