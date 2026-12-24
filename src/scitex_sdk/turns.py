"""One at a time in this process, for libraries that do not support threads.

A site often runs as one process with a thread per request. PyMuPDF does not
support threads: two requests that open PDFs at the same moment can end the
process, and the site with it. So everything that uses it takes a turn::

    from scitex_sdk import turns

    def page_image(data: bytes, number: int) -> bytes:
        with turns.pdf():
            return _page_image(data, number)

    def _page_image(data, number):
        import pymupdf

        with pymupdf.open(stream=data, filetype="pdf") as document:
            return document[number].get_pixmap().tobytes("png")

There is one queue per process, for all apps in it, served in the order of
arrival. A thread that has the turn can take it again. Whoever does not get it
within :data:`MAX_WAIT_SECONDS` gets :class:`PdfBusy`, a 503::

    except turns.PdfBusy as busy:
        return JsonResponse(turns.pdf_busy_body(busy), status=busy.status)

What belongs inside
    Everything from opening the document to its last object: pages, text,
    pixmaps, tables, rectangles. NO OBJECT MAY LEAVE THE BLOCK, only bytes,
    numbers, text and plain lists. Python frees an object where its last name
    ends, and freeing is work of the library too. A name set in the block still
    exists after it, so do the work in a function of its own, as above: its
    names end when it returns, inside the turn. When the work raises, the turn
    clears the names of the functions that the error came through.

What does not
    Whatever others would wait for without need: reading or fetching the file,
    building the answer, and above all a model or the network. NEVER HOLD THE
    TURN WHILE WAITING FOR A MODEL OR THE NETWORK: nobody else on the site could
    read a PDF for that long. Take one turn per page and open the document
    again in each, which costs little::

        for number in range(pages):
            with turns.pdf():
                image = _page_image(data, number)
            answers.append(ask_the_model(image))    # the turn is free here

    A turn that was held longer than :data:`LONG_TURN_SECONDS` leaves a warning
    in the log that names the line which took it.

With FigRecipe
    FigRecipe has a turn of its own for drawing, which can take much longer.
    Best take them one after the other: pictures from the PDF first, as bytes,
    then the drawing. If one must be inside the other, the order is DRAWING
    OUTSIDE, PDF INSIDE. Never ask for the drawing turn inside ``pdf()``: two
    threads that take the two in different orders wait for each other.

In async code
    ``pdf()`` waits in its thread. On the event loop that would stop every
    request, so move the whole function, turn included, to a worker thread::

        await asyncio.to_thread(page_image, data, 3)
        await sync_to_async(page_image, thread_sensitive=False)(data, 3)

    Never ``await`` inside the block: other tasks of the loop run in the same
    thread, and for them the turn would count as theirs.

Limits
    The turn holds between those who take it: code that uses the library without
    it is not stopped. It says nothing about other processes, which do not need
    it. A child process made with ``fork`` starts with a free turn, but with a
    copy of a library that may have been at work: use ``spawn`` for children
    that read PDFs, and do not fork inside the block.
"""

from __future__ import annotations

import logging
import os
import sys
import threading
import time
import traceback
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from typing import Optional

from ._sentences import in_language
from .host import AccessError

#: How long one waits for the turn unless the caller says otherwise.
MAX_WAIT_SECONDS = 10.0
#: A turn held longer than this is named in the log.
LONG_TURN_SECONDS = 5.0

logger = logging.getLogger(__name__)


class PdfBusy(AccessError):
    """The turn for PDFs was not free in time; nothing was done."""

    code = "pdf_busy"

    def __init__(self):
        super().__init__(
            "Other PDFs are being read right now. Please try again in a moment.", 503
        )


def pdf_busy_body(busy: PdfBusy, *, language: str | None = None) -> dict:
    """The body of the 503 answer, in ``language`` or the one active in Django."""
    japanese = "ほかのPDFを処理しています。少し待ってから、もう一度お試しください。"
    return {
        "success": False,
        "code": busy.code,
        "error": in_language(str(busy), japanese, language),
    }


class _Queue:
    """Who has the turn, and who waits for it, in the order of arrival."""

    def __init__(self):
        self._changed = threading.Condition()
        self._waiting = deque()
        self._owner = None

    def is_mine(self) -> bool:
        return self._owner == threading.get_ident()

    def take(self, wait: float) -> bool:
        ticket = object()
        with self._changed:
            self._waiting.append(ticket)
            try:
                if not self._changed.wait_for(
                    lambda: self._owner is None and self._waiting[0] is ticket, wait
                ):
                    return False
                self._owner = threading.get_ident()
                return True
            finally:
                self._waiting.remove(ticket)
                self._changed.notify_all()

    def give_back(self) -> None:
        """Free the turn; nothing when this thread does not have it."""
        with self._changed:
            if self.is_mine():
                self._owner = None
                self._changed.notify_all()


def _forget_objects(error: BaseException | None) -> None:
    """Free what the functions an error came through still name.

    An error keeps them alive until somebody handled it, after the turn.
    """
    seen = set()
    left = [error]
    while left:
        error = left.pop()
        if error is None or id(error) in seen:
            continue
        seen.add(id(error))
        traceback.clear_frames(error.__traceback__)
        left += [error.__cause__, error.__context__]


_pdf_queue = _Queue()


def _start_free() -> None:
    """In a forked child: a queue of its own. The threads that had the old one,
    or its inner lock, do not exist here and could never free it."""
    global _pdf_queue
    _pdf_queue = _Queue()


with suppress(AttributeError):  # a system without fork
    os.register_at_fork(after_in_child=_start_free)


@contextmanager
def pdf(*, wait: float | None = None) -> Iterator[None]:
    """Hold the turn for PDFs (PyMuPDF) for the block; see the module's text.

    ``wait`` is how many seconds to wait for it, :data:`MAX_WAIT_SECONDS` when
    not given. Inside a turn of the same thread this does nothing.

    Raises:
        PdfBusy: the turn was not free in time (an ``AccessError``, 503).
    """
    queue = _pdf_queue
    if queue.is_mine():
        yield
        return
    frame = sys._getframe(2)  # past contextlib: the line with the ``with``
    caller = f"{frame.f_code.co_filename}:{frame.f_lineno} ({frame.f_code.co_name})"
    del frame
    taken = None
    try:
        if not queue.take(MAX_WAIT_SECONDS if wait is None else wait):
            raise PdfBusy()
        taken = time.monotonic()
        try:
            yield
        except BaseException as error:
            _forget_objects(error)
            raise
    finally:
        if queue is _pdf_queue:  # not when the block was forked away from it
            queue.give_back()
        held = 0.0 if taken is None else time.monotonic() - taken
        if held > LONG_TURN_SECONDS:
            logger.warning(
                "The turn for PDFs was held for %.1f s by %s. Others wait meanwhile: "
                "take it page by page, and never while waiting for a model or the "
                "network.",
                held,
                caller,
            )


__all__ = ["LONG_TURN_SECONDS", "MAX_WAIT_SECONDS", "PdfBusy", "pdf", "pdf_busy_body"]
