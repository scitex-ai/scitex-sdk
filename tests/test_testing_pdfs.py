"""The guard for an app's test suite, tried on a small app that is right or wrong."""

import types

import pytest

pymupdf = pytest.importorskip("pymupdf")

from scitex_sdk import turns
from scitex_sdk.testing.pdfs import pdfs_only_in_turn

APP = """
import pymupdf
from pymupdf import open as open_pdf
from scitex_sdk import turns

def in_turn():
    with turns.pdf():
        pymupdf.open().close()
    return "read"

def outside():
    pymupdf.open().close()

def by_another_name():
    open_pdf().close()

def outside_and_silent():
    try:
        pymupdf.Document()
    except BaseException:
        pass
"""


@pytest.fixture
def app():
    module = types.ModuleType("my_app.reader")
    exec(compile(APP, "my_app/reader.py", "exec"), module.__dict__)
    return module


def test_an_app_that_takes_the_turn_passes(app):
    # Arrange
    guard = pdfs_only_in_turn("my_app")
    # Act
    with guard:
        answer = app.in_turn()
    # Assert
    assert answer == "read"


@pytest.mark.parametrize("name", ["outside", "by_another_name", "outside_and_silent"])
def test_an_app_that_opens_a_pdf_without_the_turn_fails(app, name):
    # Arrange
    read = getattr(app, name)
    # Act
    guard = pdfs_only_in_turn("my_app")
    # Assert
    with pytest.raises(AssertionError, match=rf"my_app/reader\.py:\d+ \({name}\)"):
        with guard:
            read()


def test_the_test_itself_and_other_packages_may_open_pdfs(app):
    # Arrange
    guard = pdfs_only_in_turn("my_app_two", "my")
    # Act
    with guard:
        app.outside()
        pages = pymupdf.open().page_count
    # Assert
    assert pages == 0


def test_the_guard_leaves_pymupdf_as_it_was(app):
    # Arrange
    before = pymupdf.Document.__init__
    # Act
    with pdfs_only_in_turn("my_app"), turns.pdf():
        app.outside()
    # Assert
    assert pymupdf.Document.__init__ is before
