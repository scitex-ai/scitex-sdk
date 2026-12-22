"""Places an app declares, links, and folders: what keeps a material in where names alone would not."""

import json

import pytest

from scitex_sdk import grades
from scitex_sdk.grades import Place

PLACES = (Place("data/surveys", "confidential"), Place("data/interviews/", "confidential"))


@pytest.fixture
def project(tmp_path):
    for name in ("data/surveys/q1/x.csv", "data/interviews/a/talk.txt", "data/public/report.csv", "data/notes.md"):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("words", encoding="utf-8")
    return tmp_path


def _rules(root, *pairs):
    (root / ".scitex").mkdir(exist_ok=True)
    (root / grades.GRADES_FILE).write_text(json.dumps({"grades": [{"path": p, "grade": g} for p, g in pairs]}), encoding="utf-8")


@pytest.mark.parametrize("path", ["data/surveys/q1/x.csv", "data/interviews/a/talk.txt", "data/surveys", "data", ""])
def test_a_declared_place_stays_in_whichever_operation_names_it(project, path):
    # Arrange
    outside = "public"
    # Act
    refusal = grades.check(project, path, outside, "outside AI", places=PLACES)
    # Assert
    assert refusal is not None and refusal.grade == "confidential"


def test_only_the_public_file_goes_to_an_outside_ai(project):
    # Arrange
    grades.set_grade(project, "data/public", "public", places=PLACES)
    record = project / "data/marked"
    record.mkdir()
    (record / "page.txt").write_text("words", encoding="utf-8")
    (record / "source.json").write_text('{"confidentiality": "confidential"}', encoding="utf-8")
    files = ("data/surveys/q1/x.csv", "data/interviews/a/talk.txt", "data/marked/page.txt", "data/public/report.csv")
    # Act
    allowed = [path for path in files if grades.check(project, path, "public", places=PLACES) is None]
    # Assert
    assert allowed == ["data/public/report.csv"]


@pytest.mark.parametrize("rule, grade", [
    ("data/surveys/q1/x.csv", "public"),  # names the file inside the place: a decision about it
    ("data/surveys/", "public"),
    ("*.csv", "confidential"),  # broader than the place: no decision about it
    ("data/", "confidential"),
    ("data/surveys*", "confidential"),
])
def test_a_rule_opens_a_place_only_when_it_names_it(project, rule, grade):
    # Arrange
    _rules(project, (rule, "public"))
    # Act
    found = grades.grade_of(project, "data/surveys/q1/x.csv", places=PLACES)
    # Assert
    assert found == grade


def test_a_broader_rule_after_the_one_for_the_place_closes_it_again(project):
    # Arrange
    _rules(project, ("data/surveys/", "public"), ("data/", "internal"))
    # Act
    found = grades.grade_of(project, "data/surveys/q1/x.csv", places=PLACES)
    # Assert
    assert found == "confidential"


def test_a_record_never_loosens(project):
    # Arrange
    (project / "data/surveys/q1/source.json").write_text('{"confidentiality": "public"}', encoding="utf-8")
    (project / "data/source.json").write_text('{"confidentiality": "public"}', encoding="utf-8")
    # Act
    answers = [grades.check(project, path, "public", places=PLACES).grade for path in ("data/surveys/q1/x.csv", "data/notes.md")]
    # Assert
    assert answers == ["confidential", "internal"]


@pytest.mark.parametrize("link, target, grade", [
    ("data/public/copy.csv", "data/surveys/q1/x.csv", "confidential"),  # leads to an answer
    ("data/surveys/q1/report.csv", "data/public/report.csv", "confidential"),  # lies among the answers
    ("data/public/folder", "data/surveys", "confidential"),
])
def test_a_link_counts_by_both_ends(project, link, target, grade):
    # Arrange
    _rules(project, ("data/public/", "public"))
    (project / link).symlink_to(project / target)
    # Act
    answers = [grades.check(project, path, "internal", places=PLACES) for path in (link, str(link).rsplit("/", 1)[0])]
    # Assert
    assert [answer.grade for answer in answers] == [grade, grade]


def test_a_linked_folder_counts_with_what_it_holds(project):
    # Arrange
    _rules(project, ("shown/", "public"), ("data/public/", "public"), ("*.csv", "confidential"))
    (project / "shown").mkdir()
    (project / "shown/reports").symlink_to(project / "data/public")
    # Act
    answers = [grades.check(project, path, "internal") for path in ("shown/reports", "shown")]
    # Assert
    assert [answer and answer.grade for answer in answers] == ["confidential", "confidential"]


def test_links_that_lead_in_a_circle_end(project):
    # Arrange
    _rules(project, ("data/public/", "public"))
    (project / "data/public/again").symlink_to(project / "data/public")
    # Act
    answer = grades.check(project, "data/public", "public")
    # Assert
    assert answer is None


def test_a_link_out_of_the_project_is_confidential(project, tmp_path_factory):
    # Arrange
    outside = tmp_path_factory.mktemp("elsewhere") / "secret.txt"
    outside.write_text("words", encoding="utf-8")
    _rules(project, ("data/public/", "public"))
    (project / "data/public/out.txt").symlink_to(outside)
    # Act
    answers = [grades.check(project, path, "internal").grade for path in ("data/public/out.txt", "data/public")]
    # Assert
    assert answers == ["confidential", "confidential"]


def test_a_folder_holds_what_a_wildcard_rule_keeps_in(project):
    """``*.csv`` names no folder; an operation on the folder would still read the file."""
    # Arrange
    _rules(project, ("data/public/", "public"), ("*.csv", "confidential"))
    # Act
    answer = grades.check(project, "data/public", "internal")
    # Assert
    assert answer is not None and answer.grade == "confidential"


def test_a_broken_grades_file_closes_everything(project):
    # Arrange
    (project / ".scitex").mkdir()
    (project / grades.GRADES_FILE).write_text("grades: [", encoding="utf-8")
    # Act
    answer = grades.check(project, "data/public/report.csv", "internal", places=PLACES)
    # Assert
    assert answer.grade == "confidential"


@pytest.mark.parametrize("path, grade", [("", "confidential"), ("/", "confidential"), ("../x", "confidential"), ("data/*", "confidential"), ("data", "secret")])
def test_a_place_is_a_plain_path_with_a_known_grade(path, grade):
    # Arrange
    make = Place
    # Act
    with pytest.raises(ValueError) as refused:
        make(path, grade)
    # Assert
    assert refused.value.args


def test_an_installed_apps_declaration_carries_its_places():
    """A host reads the declaration from the installed package, without importing the app."""
    # Arrange
    from scitex_sdk.app.api_mount import dump_inert_descriptor, parse_inert_descriptor
    from scitex_sdk.app.api_ops import ApiOperation, build_plugin

    operation = ApiOperation("lab", "forms", "summary", "lab.ops:forms_summary", summary="Count the forms.", item=False)
    # Act
    read_back = parse_inert_descriptor(dump_inert_descriptor(build_plugin("lab", "Lab", "1", [operation], places=PLACES)))
    without = dump_inert_descriptor(build_plugin("lab", "Lab", "1", [operation]))
    # Assert
    assert tuple(read_back.places) == PLACES and "places" not in without


def test_a_declaration_with_a_bad_place_is_refused():
    # Arrange
    from scitex_sdk.app.api_mount import AdmissionDenied, dump_inert_descriptor, parse_inert_descriptor
    from scitex_sdk.app.api_ops import ApiOperation, build_plugin

    operation = ApiOperation("lab", "forms", "summary", "lab.ops:forms_summary", summary="Count the forms.", item=False)
    text = dump_inert_descriptor(build_plugin("lab", "Lab", "1", [operation], places=PLACES)).replace("data/surveys", "../other")
    # Act
    with pytest.raises(AdmissionDenied) as refused:
        parse_inert_descriptor(text)
    # Assert
    assert "place" in str(refused.value)


def test_an_app_declares_its_places_beside_its_operations():
    # Arrange
    from scitex_sdk.app.api_ops import ApiOperation, build_plugin

    operation = ApiOperation("lab", "forms", "summary", "lab.ops:forms_summary", summary="Count the forms.", item=False)
    # Act
    plugin = build_plugin("lab", "Lab", "1", [operation], places=PLACES)
    # Assert
    assert plugin.places == PLACES and build_plugin("lab", "Lab", "1", [operation]).places == ()
