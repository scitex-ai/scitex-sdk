"""The turn for PDFs: real threads, real PDFs, real forks."""

import asyncio
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from scitex_sdk import turns
from scitex_sdk.host import AccessError

#: Generous: a busy machine starts threads slowly.
PATIENCE = 60
PEOPLE = 24


def small_pdf(text="page"):
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open() as document:
        document.new_page(width=200, height=200).insert_text((20, 40), text)
        return document.tobytes()


class Inside:
    """Counts how many are inside at once."""

    def __init__(self):
        self._lock = threading.Lock()
        self._now = 0
        self.most = 0

    def __enter__(self):
        with self._lock:
            self._now += 1
            self.most = max(self.most, self._now)

    def __exit__(self, *error):
        with self._lock:
            self._now -= 1


@pytest.fixture
def holder():
    """Another thread that has the turn until the test ends."""
    taken, over = threading.Event(), threading.Event()

    def hold():
        with turns.pdf(wait=PATIENCE):
            taken.set()
            over.wait(PATIENCE)

    thread = threading.Thread(target=hold)
    thread.start()
    assert taken.wait(PATIENCE)
    yield over
    over.set()
    thread.join(PATIENCE)


def raised(kind, action):
    """The exception of ``kind`` that ``action`` ends with."""
    with pytest.raises(kind) as caught:
        action()
    return caught.value


def is_free():
    """Whether another thread gets the turn at once."""

    def ask():
        try:
            with turns.pdf(wait=0):
                return True
        except turns.PdfBusy:
            return False

    with ThreadPoolExecutor(1) as one:
        return one.submit(ask).result(PATIENCE)


# ------------------------------------------------------------- one at a time


def _read(data, inside):
    import pymupdf

    with inside, pymupdf.open(stream=data, filetype="pdf") as document:
        page = document[0]
        return page.get_text().strip(), page.get_pixmap().tobytes("png")[:4]


def test_many_threads_read_and_render_pdfs_one_at_a_time():
    # Arrange
    papers = [small_pdf(f"paper {number}") for number in range(PEOPLE)]
    inside = Inside()

    def read(data):
        with turns.pdf(wait=PATIENCE):
            return _read(data, inside)

    # Act
    with ThreadPoolExecutor(PEOPLE) as people:
        found = list(people.map(read, papers))
    # Assert
    assert (inside.most, found) == (
        1,
        [(f"paper {number}", b"\x89PNG") for number in range(PEOPLE)],
    )


def test_without_the_turn_two_threads_are_inside_at_once():
    # Arrange
    inside, both = Inside(), threading.Barrier(2)

    def work(_):
        with inside:
            both.wait(PATIENCE)  # passes only when the other one is inside too

    # Act
    with ThreadPoolExecutor(2) as people:
        list(people.map(work, range(2)))
    # Assert
    assert inside.most == 2


def test_the_same_work_with_the_turn_never_meets():
    # Arrange
    inside, both = Inside(), threading.Barrier(2)

    def work(_):
        with turns.pdf(wait=PATIENCE), inside:
            try:
                both.wait(0.2)
            except threading.BrokenBarrierError:
                return "alone"
            return "met"

    # Act
    with ThreadPoolExecutor(2) as people:
        found = list(people.map(work, range(2)))
    # Assert
    assert (inside.most, found) == (1, ["alone", "alone"])


def test_the_turn_is_given_in_the_order_of_arrival(holder):
    # Arrange
    served, waiting = [], turns._pdf_queue._waiting

    def ask(number):
        with turns.pdf(wait=PATIENCE):
            served.append(number)

    people = [threading.Thread(target=ask, args=(number,)) for number in range(8)]
    until = time.monotonic() + PATIENCE
    for number, person in enumerate(people):
        person.start()
        while len(waiting) <= number and time.monotonic() < until:
            time.sleep(0.001)
    # Act
    holder.set()
    for person in people:
        person.join(PATIENCE)
    # Assert
    assert served == list(range(8))


# ------------------------------------------------------ inside, errors, limits


def test_a_thread_that_has_the_turn_takes_it_again():
    # Arrange
    free = []
    # Act
    with turns.pdf():
        with turns.pdf(wait=0):
            free.append(is_free())
        free.append(is_free())  # the inner block did not give it back
    free.append(is_free())
    # Assert
    assert free == [False, False, True]


@pytest.mark.parametrize("kind", [ValueError, KeyboardInterrupt, SystemExit])
def test_an_error_gives_the_turn_back(kind):
    # Arrange
    def fail():
        with turns.pdf():
            raise kind("stop")

    # Act
    raised(kind, fail)
    # Assert
    assert is_free()


def _busy(**wait):
    before = time.monotonic()
    with pytest.raises(turns.PdfBusy) as caught:
        with turns.pdf(**wait):
            pass
    return caught.value, time.monotonic() - before


def test_whoever_waits_too_long_gets_a_503(holder):
    # Arrange
    limit = 0.5
    # Act
    busy, waited = _busy(wait=limit)
    # Assert
    assert (isinstance(busy, AccessError), busy.status, limit <= waited < 10) == (
        True,
        503,
        True,
    )


def test_somebody_who_gave_up_does_not_keep_the_next_one_waiting(holder):
    # Arrange
    _busy(wait=0.05)
    # Act
    holder.set()
    with turns.pdf(wait=PATIENCE):
        waiting = len(turns._pdf_queue._waiting)
    # Assert
    assert waiting == 0


@pytest.mark.parametrize(
    "language, word", [("en", "try again"), ("ja", "もう一度"), (None, "try again")]
)
def test_the_answer_is_in_the_language_of_the_person(language, word):
    # Arrange
    busy = turns.PdfBusy()
    # Act
    body = turns.pdf_busy_body(busy, language=language)
    # Assert
    assert (body["success"], body["code"], word in body["error"]) == (
        False,
        "pdf_busy",
        True,
    )


def _asks_a_model_inside(seconds):
    with turns.pdf():
        time.sleep(seconds)


@pytest.fixture
def short_limit():
    """The limit as a setting of the module, put back afterwards."""
    before, turns.LONG_TURN_SECONDS = turns.LONG_TURN_SECONDS, 0.2
    yield
    turns.LONG_TURN_SECONDS = before


def test_a_turn_held_for_long_is_named_in_the_log(short_limit, caplog):
    # Arrange
    line = _asks_a_model_inside.__code__.co_firstlineno + 1
    # Act
    _asks_a_model_inside(0.3)
    # Assert
    assert f"{__file__}:{line} (_asks_a_model_inside)" in caplog.text


def test_a_turn_per_page_leaves_room_and_no_warning(caplog):
    # Arrange
    free_between = []
    # Act
    for _ in range(3):
        with turns.pdf():
            pass
        free_between.append(is_free())  # here the model would be asked
    # Assert
    assert (free_between, caplog.text) == ([True] * 3, "")


# ------------------------------------------------------ nothing leaves the block


class Thing:
    """Notes whether the turn was held when it was freed."""

    freed = []

    def __del__(self):
        Thing.freed.append(turns._pdf_queue.is_mine())


def _work(fail):
    thing = Thing()
    try:
        if fail:
            raise ValueError("inner")
    except ValueError as inner:
        raise RuntimeError("outer") from inner
    return id(thing)


def test_what_a_function_names_is_freed_inside_the_turn():
    # Arrange
    Thing.freed.clear()
    # Act
    with turns.pdf():
        _work(fail=False)
    # Assert
    assert Thing.freed == [True]


def test_what_a_failed_function_names_is_freed_inside_the_turn_too():
    # Arrange
    Thing.freed.clear()

    def fail():
        with turns.pdf():
            _work(fail=True)

    # Act
    kept = raised(RuntimeError, fail)  # kept: it still has its traceback
    # Assert
    assert (Thing.freed, str(kept)) == ([True], "outer")


# ----------------------------------------------------------------- fork, async

FORK = """
import os, sys, threading
from scitex_sdk import turns

taken, over = threading.Event(), threading.Event()

def hold():
    with turns.pdf():
        taken.set()
        over.wait(60)

def child(work):
    pid = os.fork()
    if pid == 0:
        code = 1
        try:
            work()
            code = 0
        finally:
            os._exit(code)
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])

def take():
    with turns.pdf(wait=0):
        pass

def take_in_a_thread():
    done = []
    thread = threading.Thread(target=lambda: (take(), done.append(1)))
    thread.start()
    thread.join(30)
    assert done

thread = threading.Thread(target=hold)
thread.start()
taken.wait(60)
answers = [child(take)]                # another thread of the parent has the turn
over.set()
thread.join()
with turns.pdf():
    answers.append(child(take_in_a_thread))    # the forking thread itself has it
answers.append(child(take))
take()                                 # and the parent's turn works as before
print(answers)
"""


@pytest.mark.skipif(not hasattr(os, "fork"), reason="this system cannot fork")
def test_a_forked_child_starts_with_a_free_turn():
    # Arrange
    command = [sys.executable, "-W", "ignore", "-c", FORK]
    # Act
    done = subprocess.run(command, capture_output=True, text=True, timeout=PATIENCE)
    # Assert
    assert done.stdout == "[0, 0, 0]\n", done.stderr


def test_the_event_loop_goes_on_while_a_worker_thread_waits(holder):
    # Arrange
    def work():
        with turns.pdf(wait=PATIENCE):
            return "done"

    async def site():
        waiting = asyncio.create_task(asyncio.to_thread(work))
        steps = 0
        for _ in range(20):
            await asyncio.sleep(0.005)
            steps += 1
        was_waiting = not waiting.done()
        holder.set()
        return steps, was_waiting, await waiting

    # Act
    answer = asyncio.run(site())
    # Assert
    assert answer == (20, True, "done")
