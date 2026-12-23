"""Files below one folder: real folders, real links, real changes meanwhile."""

import os
import stat
import threading

import pytest

from scitex_sdk import files_below
from scitex_sdk.files_below import (
    append_below,
    exists_below,
    make_folder_below,
    read_below,
    remove_below,
    write_below,
)
from scitex_sdk.host import AccessError

ACTIONS = {
    "read": read_below,
    "write": lambda root, name: write_below(root, name, b"new", parents=True),
    "append": lambda root, name: append_below(root, name, "new", parents=True),
    "exists": exists_below,
    "remove": remove_below,
}
every_action = pytest.mark.parametrize("action", ACTIONS.values(), ids=ACTIONS)


@pytest.fixture
def places(tmp_path):
    root, other = tmp_path / "project", tmp_path / "other"
    root.mkdir()
    other.mkdir()
    (other / "a.txt").write_bytes(b"other")
    return root, other


def refused(action, root, name):
    with pytest.raises(AccessError) as caught:
        action(root, name)
    return caught.value.status


@every_action
@pytest.mark.parametrize(
    "name",
    [
        "",
        " ",
        ".",
        "/etc/hostname",
        "../other/a.txt",
        "x/../../other/a.txt",
        "a\0b",
        None,
    ],
)
def test_a_name_outside_is_refused(places, action, name):
    # Arrange
    root, _ = places
    # Act
    status = refused(action, root, name)
    # Assert
    assert status == 403


@every_action
def test_a_linked_file_is_refused_and_untouched(places, action):
    # Arrange
    root, other = places
    (root / "a.txt").symlink_to(other / "a.txt")
    # Act
    status = refused(action, root, "a.txt")
    # Assert
    assert (status, (other / "a.txt").read_bytes(), (root / "a.txt").is_symlink()) == (
        403,
        b"other",
        True,
    )


@every_action
def test_a_linked_folder_on_the_way_is_refused(places, action):
    # Arrange
    root, other = places
    (root / "deep").mkdir()
    (root / "deep/way").symlink_to(other, target_is_directory=True)
    # Act
    status = refused(action, root, "deep/way/a.txt")
    # Assert
    assert (status, sorted(os.listdir(other))) == (403, ["a.txt"])


@every_action
def test_a_link_that_stays_inside_is_refused_too(places, action):
    # Arrange
    root, _ = places
    (root / "real.txt").write_bytes(b"mine")
    (root / "a.txt").symlink_to("real.txt")
    # Act
    status = refused(action, root, "a.txt")
    # Assert
    assert (status, (root / "real.txt").read_bytes()) == (403, b"mine")


@every_action
def test_a_dangling_link_is_refused(places, action):
    # Arrange
    root, other = places
    (root / "a.txt").symlink_to(other / "new.txt")
    # Act
    status = refused(action, root, "a.txt")
    # Assert
    assert (status, (other / "new.txt").exists()) == (403, False)


@every_action
def test_a_root_that_became_a_link_is_refused(tmp_path, places, action):
    # Arrange
    _, other = places
    (tmp_path / "root").symlink_to(other, target_is_directory=True)
    # Act
    status = refused(action, tmp_path / "root", "a.txt")
    # Assert
    assert (status, (other / "a.txt").read_bytes()) == (403, b"other")


@pytest.mark.parametrize("action", ["read", "write", "append", "remove"])
@pytest.mark.parametrize("make", [os.mkdir, os.mkfifo])
def test_only_regular_files_are_used(places, action, make):
    # Arrange
    root, _ = places
    make(root / "a.txt")
    # Act
    status = refused(ACTIONS[action], root, "a.txt")
    # Assert
    assert status == 403


def test_what_is_written_is_read_back(places):
    # Arrange
    root, _ = places
    # Act
    write_below(root, "paper/fig/a.bin", b"\0\xff", parents=True)
    # Assert
    assert read_below(root, "paper/./fig//a.bin") == b"\0\xff"


def test_missing_folders_are_made_only_when_asked(places):
    # Arrange
    root, _ = places
    # Act
    missing = pytest.raises(FileNotFoundError)
    # Assert
    with missing:
        write_below(root, "paper/a.txt", b"x")


def test_a_replaced_file_keeps_its_rights(places):
    # Arrange
    root, _ = places
    (root / "run.sh").write_bytes(b"old")
    (root / "run.sh").chmod(0o750)
    # Act
    write_below(root, "run.sh", b"new")
    # Assert
    assert stat.S_IMODE((root / "run.sh").stat().st_mode) == 0o750


def test_a_new_file_has_the_rights_of_any_new_file(places):
    # Arrange
    root, _ = places
    (root / "plain").write_bytes(b"")
    # Act
    write_below(root, "a.txt", b"x")
    append_below(root, "b.txt", "x")
    # Assert
    assert {(root / name).stat().st_mode for name in ("plain", "a.txt", "b.txt")} == {
        (root / "plain").stat().st_mode
    }


def test_a_failed_write_leaves_the_old_file_and_nothing_else(places):
    # Arrange
    root, _ = places
    (root / "a.txt").write_bytes(b"old")
    # Act
    try:
        write_below(root, "a.txt", "text, not bytes")
    except TypeError:
        pass
    # Assert
    assert ((root / "a.txt").read_bytes(), os.listdir(root)) == (b"old", ["a.txt"])


def test_text_is_added_at_the_end(places):
    # Arrange
    root, _ = places
    # Act
    append_below(root, "log.txt", "一\n")
    append_below(root, "log.txt", "二\n")
    # Assert
    assert (root / "log.txt").read_text("utf-8") == "一\n二\n"


def test_exists_and_remove(places):
    # Arrange
    root, _ = places
    write_below(root, "a.txt", b"x")
    before = exists_below(root, "a.txt")
    # Act
    remove_below(root, "a.txt")
    # Assert
    assert (before, exists_below(root, "a.txt"), exists_below(root, "no/a.txt")) == (
        True,
        False,
        False,
    )


def test_removing_a_missing_file_says_so(places):
    # Arrange
    root, _ = places
    # Act
    missing = pytest.raises(FileNotFoundError)
    # Assert
    with missing:
        remove_below(root, "a.txt")


def test_a_new_folder_needs_a_free_name(places):
    # Arrange
    root, _ = places
    make_folder_below(root, "app")
    # Act
    taken = pytest.raises(FileExistsError)
    # Assert
    with taken:
        make_folder_below(root, "app")


def test_an_open_folder_stays_the_one_that_was_checked(places):
    # Arrange
    root, other = places
    (root / "app").mkdir()
    # Act
    with files_below.open_folder_below(root, "app") as folder:
        (root / "app").rename(root / "moved")
        (root / "app").symlink_to(other, target_is_directory=True)
        write_below(folder, "a.txt", b"mine")
    # Assert
    assert ((root / "moved/a.txt").read_bytes(), (other / "a.txt").read_bytes()) == (
        b"mine",
        b"other",
    )


@pytest.mark.parametrize("swapped", ["way", "way/a.txt"])
def test_a_place_that_keeps_changing_never_leads_out(places, swapped):
    """Another thread turns the folder (or file) into a link and back."""
    # Arrange
    root, other = places
    (root / "way").mkdir()
    (root / "way/a.txt").write_bytes(b"mine")
    place, kept = root / swapped, root / "kept"
    target = other if swapped == "way" else other / "a.txt"
    done = threading.Event()

    def swap():
        while not done.is_set():
            try:
                place.rename(kept)
                place.symlink_to(target)
                place.unlink()
                kept.rename(place)
            except OSError:  # a write came in between; start again
                pass

    swapper = threading.Thread(target=swap)
    swapper.start()
    seen = set()
    # Act
    try:
        for turn in range(1_500):
            try:
                seen.add(read_below(root, "way/a.txt"))
                write_below(root, "way/a.txt", b"mine")
                append_below(root, "way/a.txt", "")
                if turn % 10 == 0:
                    remove_below(root, "way/a.txt")
                    write_below(root, "way/a.txt", b"mine")
            except (AccessError, FileNotFoundError):
                pass
    finally:
        done.set()
        swapper.join()
    # Assert
    assert (
        seen - {b"mine", b""},
        (other / "a.txt").read_bytes(),
        os.listdir(other),
    ) == (set(), b"other", ["a.txt"])
