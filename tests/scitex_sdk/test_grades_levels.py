"""One scale of eight steps for confidentiality; a host names the steps it uses."""

import json

import pytest

from scitex_sdk import grades
from scitex_sdk.grades import Level, LevelsError, Place

FOUR = [
    {"id": "open", "level": 1, "names": {"en": "Open", "ja": "公開"}},
    {"id": "members", "level": 3, "names": {"en": "Members", "ja": "会員まで"}},
    {"id": "staff", "level": 5, "names": {"en": "Staff", "ja": "職員まで"}},
    {"id": "board", "level": 8, "names": {"en": "Board", "ja": "役員まで"}},
]


@pytest.fixture
def three():
    grades.use_levels()
    yield grades
    grades.use_levels()


@pytest.fixture
def four():
    grades.use_levels(FOUR)
    yield grades
    grades.use_levels()


@pytest.fixture
def project(tmp_path):
    (tmp_path / ".scitex").mkdir()
    (tmp_path / "note.txt").write_text("x", encoding="utf-8")
    return tmp_path


def write_rule(project, path, grade):
    text = f"grades:\n  - path: {path}\n    grade: {grade}\n"
    (project / grades.GRADES_FILE).write_text(text, encoding="utf-8")


def test_without_a_word_from_the_host_there_are_the_three_of_old(three):
    # Arrange
    ids = ("public", "internal", "confidential")
    # Act
    found = tuple(level.id for level in three.levels())
    # Assert
    assert found == ids


def test_the_hosts_levels_have_its_roles(four):
    # Arrange
    roles = (four.lowest, four.unmarked, four.highest)
    # Act
    found = tuple(role() for role in roles)
    # Assert
    assert found == ("open", "members", "board")


def test_the_old_names_follow_the_host(four):
    # Arrange
    names = ("GRADES", "DEFAULT_GRADE", "FAIL_CLOSED_GRADE")
    # Act
    found = tuple(getattr(four, name) for name in names)
    # Assert
    assert found == (("open", "members", "staff", "board"), "members", "board")


def test_the_host_names_the_level_of_unmarked_material(four):
    # Arrange
    four.use_levels(FOUR, unmarked="staff")
    # Act
    found = four.unmarked()
    # Assert
    assert found == "staff"


def test_a_definition_may_come_from_json(four):
    # Arrange
    text = json.dumps(FOUR)
    # Act
    found = four.use_levels(json.loads(text))
    # Assert
    assert found[3] == Level("board", 8, {"en": "Board", "ja": "役員まで"})


@pytest.mark.parametrize(
    "definition, unmarked, reason",
    [
        ([], None, "at least two"),
        (FOUR[:1], None, "at least two"),
        ([FOUR[0], {**FOUR[1], "id": "open"}], None, "twice"),
        ([FOUR[0], FOUR[0]], None, "does not come after"),
        ([FOUR[0], FOUR[2], FOUR[1]], None, "does not come after"),
        (FOUR[1:], None, "may go to anyone"),
        ([FOUR[0], {**FOUR[3], "level": 9}], None, "from 1 to 8"),
        ([{**FOUR[0], "level": 0}, FOUR[1]], None, "from 1 to 8"),
        ([{**FOUR[0], "level": True}, FOUR[1]], None, "from 1 to 8"),
        ([FOUR[0], {**FOUR[1], "level": "3"}], None, "from 1 to 8"),
        ("open,staff", None, "expected a list"),
        ({"open": 1}, None, "expected a list"),
        ([{"id": "open"}, FOUR[1]], None, "needs exactly"),
        ([{"id": "open", "level": 1, "names": {}}, FOUR[1]], None, "needs a name"),
        ([{"id": "open", "level": 1, "names": {"en": " "}}, FOUR[1]], None, "needs a name"),
        ([{"id": "Open!", "level": 1, "names": {"en": "Open"}}, FOUR[1]], None, "lower-case"),
        ([{"id": 1, "level": 1, "names": {"en": "Open"}}, FOUR[1]], None, "lower-case"),
        ([FOUR[0], {**FOUR[1], "id": "staff-only"}], None, "joined by single _"),
        ([FOUR[0], {**FOUR[1], "id": "staff_"}], None, "joined by single _"),
        ([FOUR[0], {**FOUR[1], "id": "3"}], None, "taken for a step"),
        ([FOUR[0], {**FOUR[1], "id": "1_2"}], None, "taken for a step"),
        (FOUR, "secret", "not one of"),
        (FOUR, "open", "any AI may receive"),
        (None, "staff", "needs the levels"),
    ],
)
def test_a_bad_definition_is_refused(three, definition, unmarked, reason):
    # Arrange
    call = three.use_levels
    # Act
    with pytest.raises(LevelsError) as refused:
        call(definition, unmarked=unmarked)
    # Assert
    assert reason in str(refused.value)


@pytest.mark.parametrize("name", ["staff", "staff_only", "l3", "3rd", "staff-only", "a__b", "_a", "a_", "Staff"])
def test_an_id_is_taken_exactly_when_an_api_may_carry_it(three, name):
    # Arrange
    from scitex_sdk.app.api_plugin import ApiField
    from scitex_sdk.app.api_rules import _field_violations

    refused_by_api = bool(list(_field_violations([ApiField("grade", enum=(name,))], "body")))
    # Act
    try:
        three.use_levels([FOUR[0], {**FOUR[1], "id": name}])
        refused = False
    except LevelsError:
        refused = True
    # Assert
    assert refused is refused_by_api


def test_a_refused_definition_changes_nothing(four):
    # Arrange
    before = four.levels()
    # Act
    with pytest.raises(LevelsError):
        four.use_levels(FOUR[:1])
    # Assert
    assert four.levels() == before


@pytest.mark.parametrize(
    "clearance, grade, allowed",
    [
        ("staff", "members", True),
        ("staff", "staff", True),
        ("members", "staff", False),
        ("confidential", "open", True),  # an unknown clearance is the lowest
        ("confidential", "members", False),
        ("board", "secret", True),  # an unknown grade is the highest
        ("staff", "public", False),
        ("", "members", False),
    ],
)
def test_an_unknown_level_opens_nothing(four, clearance, grade, allowed):
    # Arrange
    ask = four.may_receive
    # Act
    answer = ask(clearance, grade)
    # Assert
    assert answer is allowed


@pytest.mark.parametrize(
    "declared, found", [("public", "open"), ("internal", "staff"), ("confidential", "board"), ("members", "members")]
)
def test_an_apps_place_is_known_by_its_step_where_the_host_has_other_names(four, project, declared, found):
    # Arrange
    place = Place("answers", declared)
    # Act
    grade = four.grade_of(project, "answers/a.csv", places=[place])
    # Assert
    assert grade == found


def test_a_place_above_every_level_of_the_host_is_the_highest(three, project):
    # Arrange
    three.use_levels([{"id": "open", "level": 1, "names": {"en": "Open"}}, {"id": "staff", "level": 3, "names": {"en": "Staff"}}])
    # Act
    grade = three.grade_of(project, "answers/a.csv", places=[Place("answers", "confidential")])
    # Assert
    assert grade == "staff"


def test_unmarked_material_has_the_unmarked_level(four, project):
    # Arrange
    path = "note.txt"
    # Act
    found = four.grade_of(project, path)
    # Assert
    assert found == "members"


def test_a_file_read_before_the_levels_changed_is_judged_again(three, project):
    # Arrange
    write_rule(project, "note.txt", "public")
    before = three.grade_of(project, "note.txt")
    three.use_levels(FOUR)
    # Act
    after = three.grade_of(project, "note.txt")
    # Assert
    assert (before, after) == ("public", "board")


def test_a_record_with_a_level_the_host_lacks_is_the_highest(four):
    # Arrange
    text = '{"confidentiality": "public"}'
    # Act
    found = four.stated_grade(text)
    # Assert
    assert found == "board"


def test_a_person_can_set_a_level_of_the_host(four, project):
    # Arrange
    path = "note.txt"
    # Act
    found = four.set_grade(project, path, "open")
    # Assert
    assert found == "open"


def test_the_written_file_names_the_hosts_order(four, project):
    # Arrange
    four.set_grade(project, "note.txt", "staff")
    # Act
    text = (project / four.GRADES_FILE).read_text(encoding="utf-8")
    # Assert
    assert "open < members < staff < board" in text


@pytest.mark.parametrize("language, word", [("ja", "職員まで"), ("en", "Staff"), ("fr", "Staff")])
def test_a_refusal_uses_the_names_for_people(four, project, language, word):
    # Arrange
    write_rule(project, "note.txt", "staff")
    refused = four.check(project, "note.txt", "open", "Outside AI")
    # Act
    text = refused.message(language)
    # Assert
    assert word in text


def test_the_three_of_old_have_their_steps_on_the_scale(three):
    # Arrange
    ids = ("public", "internal", "confidential")
    # Act
    found = tuple(three.rank(grade) for grade in ids)
    # Assert
    assert found == (1, 4, 8)


def test_a_step_named_later_moves_no_other(four):
    # Arrange
    before = four.rank("staff")
    four.use_levels([*FOUR[:2], {"id": "team", "level": 4, "names": {"en": "Team"}}, *FOUR[2:]])
    # Act
    after = four.rank("staff")
    # Assert
    assert after == before


def test_eight_steps_can_all_be_named(four):
    # Arrange
    every = [{"id": f"l{n}", "level": n, "names": {"en": str(n)}} for n in four.SCALE]
    # Act
    found = four.use_levels(every)
    # Assert
    assert [level.level for level in found] == [1, 2, 3, 4, 5, 6, 7, 8]


@pytest.mark.parametrize(
    "step, grade", [(1, "public"), (3, "public"), (4, "internal"), (5, "internal"), (7, "internal"), (8, "confidential")]
)
def test_a_threshold_given_as_a_number_never_opens_more_than_it_says(three, step, grade):
    # Arrange
    find = three.level_at
    # Act
    found = find(step)
    # Assert
    assert found == grade


@pytest.mark.parametrize("step", [0, 9, -1, True, "4", 4.0, None])
def test_a_number_off_the_scale_is_refused(three, step):
    # Arrange
    find = three.level_at
    # Act
    with pytest.raises(ValueError) as refused:
        find(step)
    # Assert
    assert "from 1 to 8" in str(refused.value)
