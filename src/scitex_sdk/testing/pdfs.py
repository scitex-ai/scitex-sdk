"""An app opens PDFs only while it holds the turn (:func:`scitex_sdk.turns.pdf`).

For the whole test suite of an app, in its ``conftest.py``::

    import pytest
    from scitex_sdk.testing.pdfs import pdfs_only_in_turn

    @pytest.fixture(autouse=True)
    def _pdfs_only_in_turn():
        with pdfs_only_in_turn("my_app"):
            yield

A test fails when code of ``my_app`` opens a document with PyMuPDF outside the
turn. The tests themselves may: they make their PDFs, and nobody else is there.
It looks at the opening only, not at what is done with a document afterwards.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from functools import wraps

from scitex_sdk import turns


def _opened_by() -> tuple[str, str]:
    """Module and place of the code that asked PyMuPDF for a document."""
    frame = sys._getframe(2)
    while frame.f_back and frame.f_globals.get("__name__", "").startswith("pymupdf"):
        frame = frame.f_back
    place = f"{frame.f_code.co_filename}:{frame.f_lineno} ({frame.f_code.co_name})"
    return frame.f_globals.get("__name__", ""), place


@contextmanager
def pdfs_only_in_turn(*packages: str) -> Iterator[None]:
    """Fail when code of ``packages`` opens a PDF without the turn.

    It fails at that line, and again at the end of the block in case the app
    caught the first error.
    """
    if not packages:
        raise TypeError("name the packages whose code must take the turn")
    import pymupdf

    original, found = pymupdf.Document.__init__, []

    @wraps(original)
    def opened(self, *args, **kwargs):
        module, place = _opened_by()
        inside = any(module == p or module.startswith(f"{p}.") for p in packages)
        if inside and not turns._pdf_queue.is_mine():
            found.append(place)
            raise AssertionError(f"PDF opened outside turns.pdf(): {place}")
        return original(self, *args, **kwargs)

    pymupdf.Document.__init__ = opened
    try:
        yield
    finally:
        pymupdf.Document.__init__ = original
    if found:
        raise AssertionError(f"PDFs opened outside turns.pdf(): {', '.join(found)}")


__all__ = ["pdfs_only_in_turn"]
