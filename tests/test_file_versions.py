"""Versions, saves on a version, and the lock: real files, real processes."""

import hashlib
import json
import multiprocessing
import os
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone

import pytest
from django.http import JsonResponse
from django.test import RequestFactory

from scitex_sdk import grades
from scitex_sdk.app.i18n import localized
from scitex_sdk.file_versions import (
    NO_FILE,
    FileBusy,
    FileChanged,
    combined_version,
    file_busy_body,
    file_changed_body,
    file_version,
    save_below,
    update_below,
    version_below,
)
from scitex_sdk.files_below import open_folder_below, read_below, write_below
from scitex_sdk.host import AccessError

PEOPLE = 6
ROUNDS = 5
#: Generous: a busy machine starts processes slowly.
PATIENCE = 120
SPAWN = multiprocessing.get_context("spawn")


@pytest.fixture
def root(tmp_path):
    (tmp_path / "paper").mkdir()
    (tmp_path / "paper/main.tex").write_bytes(b"first\r\n")
    return tmp_path


def raised(kind, action):
    """The exception of ``kind`` that ``action`` ends with."""
    with pytest.raises(kind) as caught:
        action()
    return caught.value


def refusal(root, name, data, expected):
    with pytest.raises(FileChanged) as caught:
        save_below(root, name, data, expected=expected)
    return caught.value


# ---------------------------------------------------------------- versions


def test_the_version_is_the_fingerprint_of_the_bytes(root):
    # Arrange
    expected = "sha256:" + hashlib.sha256(b"first\r\n").hexdigest()
    # Act
    found = [
        file_version(root / "paper/main.tex"),
        file_version(str(root / "paper/main.tex")),
        file_version(b"first\r\n"),
        version_below(root, "paper/main.tex"),
    ]
    # Assert
    assert found == [expected] * 4


def test_without_a_file_the_version_is_none(root):
    # Arrange
    names = ("paper/other.tex", "nowhere/main.tex")
    # Act
    found = [
        f(n)
        for n in names
        for f in (lambda n: file_version(root / n), lambda n: version_below(root, n))
    ]
    # Assert
    assert found == [NO_FILE] * 4


@pytest.mark.parametrize("name", ["paper", "link.tex"])
def test_a_folder_or_a_link_has_no_version(root, name):
    # Arrange
    (root / "link.tex").symlink_to(root / "paper/main.tex")
    # Act
    refused = raised(AccessError, lambda: file_version(root / name))
    # Assert
    assert refused.status == 403


def test_a_combined_version_does_not_depend_on_the_order():
    # Arrange
    versions = {"a.yaml": file_version(b"a"), "a.style": NO_FILE}
    # Act
    turned = combined_version(dict(reversed(versions.items())))
    # Assert
    assert turned == combined_version(versions)


@pytest.mark.parametrize(
    "other",
    [
        {"a": file_version(b"a"), "b": file_version(b"b")},
        {"a": file_version(b"b"), "b": NO_FILE},
        {"a": NO_FILE, "b": file_version(b"a")},
    ],
)
def test_a_combined_version_changes_with_every_file(other):
    # Arrange
    before = combined_version({"a": file_version(b"a"), "b": NO_FILE})
    # Act
    after = combined_version(other)
    # Assert
    assert after != before


def test_a_thing_of_which_no_file_is_there_has_the_version_none():
    # Arrange
    versions = {"a": NO_FILE, "b": NO_FILE}
    # Act
    found = combined_version(versions)
    # Assert
    assert found == NO_FILE


# ------------------------------------------------------------------ saving


def test_a_save_on_the_current_version_gives_the_new_one(root):
    # Arrange
    opened = version_below(root, "paper/main.tex")
    # Act
    saved = save_below(root, "paper/main.tex", b"second", expected=opened)
    # Assert
    assert (saved, read_below(root, "paper/main.tex")) == (
        file_version(b"second"),
        b"second",
    )


def test_a_save_on_an_outdated_version_says_what_is_there_now(root):
    # Arrange
    opened = version_below(root, "paper/main.tex")
    write_below(root, "paper/main.tex", b"theirs")
    # Act
    changed = refusal(root, "paper/main.tex", b"mine", opened)
    # Assert
    assert (changed.current, changed.expected, changed.path, changed.status) == (
        file_version(b"theirs"),
        opened,
        "paper/main.tex",
        409,
    )


def test_a_refused_save_writes_nothing(root):
    # Arrange
    write_below(root, "paper/main.tex", b"theirs")
    # Act
    refusal(root, "paper/main.tex", b"mine", file_version(b"first\r\n"))
    # Assert
    assert [(p.name, p.read_bytes()) for p in (root / "paper").iterdir()] == [
        ("main.tex", b"theirs")
    ]


@pytest.mark.parametrize("gone", ["paper/main.tex", "paper"])
def test_a_save_after_the_file_or_its_folder_went_away_is_refused(root, gone):
    # Arrange
    opened = version_below(root, "paper/main.tex")
    (root / gone).rename(root / "elsewhere")
    # Act
    changed = refusal(root, "paper/main.tex", b"mine", opened)
    # Assert
    assert (changed.current, (root / "paper/main.tex").exists()) == (NO_FILE, False)


def test_a_new_file_does_not_replace_one_that_is_there(root):
    # Arrange
    name = "paper/main.tex"
    # Act
    changed = refusal(root, name, b"", NO_FILE)
    # Assert
    assert (changed.current, read_below(root, name)) == (
        file_version(b"first\r\n"),
        b"first\r\n",
    )


def test_a_new_file_is_made_with_its_folders(root):
    # Arrange
    name = "new/below/a.txt"
    # Act
    save_below(root, name, b"new", expected=NO_FILE, parents=True)
    # Assert
    assert read_below(root, name) == b"new"


@pytest.mark.parametrize("missing", [None, ""])
def test_a_save_that_names_no_version_is_a_mistake_of_the_caller(root, missing):
    # Arrange
    name = "paper/main.tex"
    # Act
    mistake = raised(
        TypeError, lambda: save_below(root, name, b"mine", expected=missing)
    )
    # Assert
    assert "expected" in str(mistake)


@pytest.mark.parametrize("name", ["../main.tex", "linked/main.tex", "link.tex"])
def test_a_save_follows_no_link_and_stays_below_the_root(root, name):
    # Arrange
    (root / "linked").symlink_to(root / "paper")
    (root / "link.tex").symlink_to(root / "paper/main.tex")
    # Act
    opened = file_version(b"first\r\n")
    refused = raised(
        AccessError, lambda: save_below(root, name, b"mine", expected=opened)
    )
    # Assert
    assert (refused.status, read_below(root, "paper/main.tex")) == (
        403,
        b"first\r\n",
    )


def test_an_update_gets_none_when_there_is_no_file(root):
    # Arrange
    seen = []
    # Act
    update_below(
        root, "list/a.txt", lambda old: seen.append(old) or b"new", parents=True
    )
    # Assert
    assert (seen, read_below(root, "list/a.txt")) == ([None], b"new")


def test_an_update_that_raises_writes_nothing(root):
    # Arrange
    def compare_and_refuse(old):
        raise FileChanged(file_version(old), path="recipe")

    # Act
    raised(
        FileChanged, lambda: update_below(root, "paper/main.tex", compare_and_refuse)
    )
    # Assert
    assert [(p.name, p.read_bytes()) for p in (root / "paper").iterdir()] == [
        ("main.tex", b"first\r\n")
    ]


# ---------------------------------------------------------------- the lock


def _save_in_rounds(root, me, start, end, answers):
    for number in range(ROUNDS):
        opened = version_below(root, "a.txt")
        start.wait(PATIENCE)
        try:
            save_below(root, "a.txt", f"{number} by {me}".encode(), expected=opened)
            answers.put((number, "saved"))
        except FileChanged:
            answers.put((number, "refused"))
        except FileBusy:
            answers.put((number, "busy"))
        end.wait(PATIENCE)


def test_of_several_processes_saving_from_one_version_exactly_one_succeeds(tmp_path):
    # Arrange
    (tmp_path / "a.txt").write_bytes(b"base")
    start, end, answers = SPAWN.Barrier(PEOPLE), SPAWN.Barrier(PEOPLE), SPAWN.Queue()
    people = [
        SPAWN.Process(target=_save_in_rounds, args=(tmp_path, me, start, end, answers))
        for me in range(PEOPLE)
    ]
    # Act
    for person in people:
        person.start()
    said = [answers.get(timeout=PATIENCE) for _ in range(PEOPLE * ROUNDS)]
    for person in people:
        person.join(PATIENCE)
    # Assert
    assert [said.count((number, "saved")) for number in range(ROUNDS)] == [1] * ROUNDS


def _patiently(action):
    """A busy answer is right under load; the caller tries again."""
    until = time.monotonic() + PATIENCE
    while True:
        try:
            return action()
        except FileBusy:
            if time.monotonic() > until:
                raise


def _add_lines(root, me, start):
    start.wait(PATIENCE)
    for number in range(ROUNDS):
        line = f"{me}-{number}\n".encode()
        _patiently(
            lambda: update_below(root, "list.txt", lambda old: (old or b"") + line)
        )


def _grade_files(root, me, start):
    start.wait(PATIENCE)
    for number in range(ROUNDS):
        _patiently(lambda: grades.set_grade(root, f"{me}-{number}.txt", "confidential"))


def _together(work, root):
    start = SPAWN.Barrier(PEOPLE)
    people = [
        SPAWN.Process(target=work, args=(root, me, start)) for me in range(PEOPLE)
    ]
    for person in people:
        person.start()
    for person in people:
        person.join(PATIENCE)
    return [person.exitcode for person in people]


ALL = sorted(f"{me}-{number}" for me in range(PEOPLE) for number in range(ROUNDS))


def test_additions_of_several_processes_are_all_kept(tmp_path):
    # Arrange
    work = _add_lines
    # Act
    ended = _together(work, tmp_path)
    # Assert
    assert (ended, sorted(read_below(tmp_path, "list.txt").decode().split())) == (
        [0] * PEOPLE,
        ALL,
    )


def test_grades_that_several_processes_set_are_all_kept(tmp_path):
    # Arrange
    work = _grade_files
    # Act
    ended = _together(work, tmp_path)
    # Assert
    rules = sorted((rule.path, rule.grade) for rule in grades.rules_of(tmp_path))
    assert (ended, rules) == (
        [0] * PEOPLE,
        [(f"{name}.txt", "confidential") for name in ALL],
    )


HOLD = """
import sys, time
from scitex_sdk.file_versions import update_below

def hold(old):
    print("locked", flush=True)
    time.sleep(600)

update_below(sys.argv[1], sys.argv[2], hold, parents=True)
"""


@pytest.fixture
def holder():
    """Starts a process that locks a file's folder and does not let go."""
    started = []

    def start(root, name):
        process = subprocess.Popen(
            [sys.executable, "-c", HOLD, str(root), name],
            stdout=subprocess.PIPE,
            text=True,
        )
        started.append(process)
        assert process.stdout.readline() == "locked\n"
        return process

    yield start
    for process in started:
        process.kill()
        process.wait(PATIENCE)
        process.stdout.close()


def test_a_held_lock_leads_to_busy_after_two_seconds(root, holder):
    # Arrange
    holder(root, "paper/main.tex")
    opened = file_version(b"first\r\n")
    before = time.monotonic()
    # Act
    raised(
        FileBusy, lambda: save_below(root, "paper/main.tex", b"mine", expected=opened)
    )
    waited = time.monotonic() - before
    # Assert
    assert 1.9 <= waited < 7


def test_a_held_lock_does_not_stop_a_save_in_another_folder(root, holder):
    # Arrange
    holder(root, "paper/main.tex")
    # Act
    save_below(root, "a.txt", b"mine", expected=NO_FILE)
    # Assert
    assert read_below(root, "a.txt") == b"mine"


def test_the_lock_is_free_when_its_process_dies(root, holder):
    # Arrange
    process = holder(root, "paper/main.tex")
    os.kill(process.pid, signal.SIGKILL)
    process.wait(PATIENCE)
    # Act
    save_below(root, "paper/main.tex", b"mine", expected=file_version(b"first\r\n"))
    # Assert
    assert read_below(root, "paper/main.tex") == b"mine"


def test_two_saves_through_one_open_folder_are_kept_apart_too(root):
    # Arrange
    def save_again(old):
        return save_below(
            folder, "main.tex", b"inner", expected=file_version(old)
        ).encode()

    # Act
    with open_folder_below(root, "paper") as folder:
        raised(FileBusy, lambda: update_below(folder, "main.tex", save_again))
    # Assert
    assert read_below(root, "paper/main.tex") == b"first\r\n"


def test_a_grade_that_cannot_be_locked_fails_and_keeps_the_rules(tmp_path, holder):
    # Arrange
    grades.set_grade(tmp_path, "a.txt", "confidential")
    holder(tmp_path, grades.GRADES_FILE)
    # Act
    raised(FileBusy, lambda: grades.set_grade(tmp_path, "b.txt", "public"))
    # Assert
    assert [rule.path for rule in grades.rules_of(tmp_path)] == ["a.txt"]


def test_a_grade_is_not_written_through_a_linked_grades_file(tmp_path):
    # Arrange
    (tmp_path / ".scitex").mkdir()
    (tmp_path / "elsewhere.yaml").write_text("grades: []\n", encoding="utf-8")
    (tmp_path / grades.GRADES_FILE).symlink_to(tmp_path / "elsewhere.yaml")
    # Act
    raised(AccessError, lambda: grades.set_grade(tmp_path, "a.txt", "public"))
    # Assert
    assert (tmp_path / grades.GRADES_FILE).is_symlink()


# ------------------------------------------- a grade only where there is none


PERSON = """
import sys
from scitex_sdk import grades
from scitex_sdk.file_versions import update_below

def decide(old):
    print("locked", flush=True)
    sys.stdin.readline()
    return grades.render([grades.Rule("a.pdf", "confidential")]).encode()

update_below(sys.argv[1], grades.GRADES_FILE, decide, parents=True)
"""


def test_a_grade_a_person_sets_meanwhile_is_not_lowered(tmp_path):
    # Arrange
    person = subprocess.Popen(
        [sys.executable, "-c", PERSON, str(tmp_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    person.stdout.readline()  # the person's process has the lock
    seen_before = grades.rules_of(tmp_path)
    threading.Timer(0.5, lambda: person.communicate("go\n", PATIENCE)).start()
    # Act
    answer = _patiently(
        lambda: grades.set_grade(tmp_path, "a.pdf", "public", only_if_ungraded=True)
    )
    # Assert
    assert (seen_before, answer, grades.grade_of(tmp_path, "a.pdf")) == (
        (),
        None,
        "confidential",
    )


def test_an_ungraded_file_is_graded_and_the_answer_is_its_grade(tmp_path):
    # Arrange
    grades.set_grade(tmp_path, "other.pdf", "confidential")
    # Act
    answer = grades.set_grade(tmp_path, "a.pdf", "public", only_if_ungraded=True)
    # Assert
    assert (answer, grades.grade_of(tmp_path, "a.pdf")) == ("public", "public")


@pytest.mark.parametrize(
    "graded, asked",
    [
        ("data/", "data/a.pdf"),
        ("*.pdf", "data/a.pdf"),
        ("data/a.pdf", "data"),  # a rule for the folder, last, would override it
        ("*.pdf", "data"),
    ],
)
def test_a_rule_that_concerns_the_path_keeps_the_file_as_it_is(tmp_path, graded, asked):
    # Arrange
    (tmp_path / "data").mkdir()
    (tmp_path / ".scitex").mkdir()
    text = f'grades: [{{path: "{graded}", grade: confidential}}]  # by hand'
    (tmp_path / grades.GRADES_FILE).write_text(text, encoding="utf-8")
    # Act
    answer = grades.set_grade(tmp_path, asked, "public", only_if_ungraded=True)
    # Assert
    assert (answer, read_below(tmp_path, grades.GRADES_FILE).decode()) == (None, text)


def test_a_declared_place_counts_as_graded(tmp_path):
    # Arrange
    places = [grades.Place("data", "confidential")]
    # Act
    answer = grades.set_grade(
        tmp_path, "data/a.pdf", "public", places=places, only_if_ungraded=True
    )
    # Assert
    assert (answer, grades.rules_of(tmp_path)) == (None, ())


@pytest.mark.parametrize("kind", [FileBusy, FileChanged])
def test_a_refused_save_is_an_access_error_as_documented(kind):
    # Arrange
    others = (OSError, ValueError)
    # Act
    found = (issubclass(kind, AccessError), issubclass(kind, others))
    # Assert
    assert found == (True, False)


# ----------------------------------------------------------------- answers


def test_the_body_of_the_refusal_is_complete():
    # Arrange
    changed = FileChanged("sha256:b", expected="sha256:a", path="paper/main.tex")
    # Act
    body = file_changed_body(
        changed,
        changed_by={"kind": "person", "name": "Yamada"},
        changed_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
    )
    # Assert
    assert {**body, "changed_at": datetime.fromisoformat(body["changed_at"])} == {
        "success": False,
        "code": "file_changed",
        "error": "This file was changed after you opened it. Your version was not saved.",
        "path": "paper/main.tex",
        "your_version": "sha256:a",
        "current_version": "sha256:b",
        "changed_by": {"kind": "person", "name": "Yamada"},
        "changed_at": datetime(2026, 1, 2, tzinfo=timezone.utc),
    }


def test_who_changed_the_file_is_unknown_unless_told():
    # Arrange
    changed = FileChanged("sha256:b", expected="sha256:a")
    # Act
    body = file_changed_body(changed)
    # Assert
    assert (body["changed_by"], body["changed_at"]) == (
        {"kind": "unknown", "name": ""},
        None,
    )


@pytest.mark.parametrize(
    "current, expected, word",
    [
        ("sha256:b", "sha256:a", "変更されています"),
        (NO_FILE, "sha256:a", "削除"),
        ("sha256:b", NO_FILE, "同じ名前"),
    ],
)
def test_the_sentence_says_what_happened(current, expected, word):
    # Arrange
    changed = FileChanged(current, expected=expected)
    # Act
    sentence = file_changed_body(changed, language="ja")["error"]
    # Assert
    assert word in sentence


@pytest.mark.parametrize(
    "language, word", [("ja", "保存していません"), ("en", "not saved")]
)
def test_a_localized_view_answers_in_the_language_of_its_user(language, word):
    # Arrange
    @localized()
    def view(request):
        changed = FileChanged("sha256:b", expected="sha256:a")
        return JsonResponse(file_changed_body(changed), status=changed.status)

    # Act
    response = view(RequestFactory().post(f"/?lang={language}"))
    # Assert
    assert word in json.loads(response.content)["error"]


def test_a_busy_answer_has_a_sentence_too():
    # Arrange
    busy = FileBusy("a.txt")
    # Act
    body = file_busy_body(busy, language="ja-JP")
    # Assert
    assert (body["code"], "もう一度" in body["error"], busy.status) == (
        "file_busy",
        True,
        503,
    )


def test_the_core_works_without_django():
    # Arrange
    code = (
        "import sys; sys.modules['django'] = None\n"
        "from scitex_sdk.file_versions import *\n"
        "print(file_changed_body(FileChanged('none', expected='x'))['error'])"
    )
    # Act
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=PATIENCE
    )
    # Assert
    assert done.stdout.startswith("This file was deleted"), done.stderr
