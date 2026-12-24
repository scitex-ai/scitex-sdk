"""Two people save the same file: the second save must be refused.

An app says how it opens a file and how it saves one; the rest is the same for
every app::

    from scitex_sdk.testing.saving import assert_second_save_is_refused

    def test_a_save_on_an_outdated_version_is_refused(client, project):
        address = "/apps/notes/api/file/main.tex"
        assert_second_save_is_refused(
            open_file=lambda: client.get(address).json(),
            save=lambda opened, text: client.post(
                address,
                {"content": text, "version": opened["version"]},
                content_type="application/json",
            ),
            stored=project / "main.tex",
        )

Whatever ``open_file`` returns is handed to ``save`` untouched, so ``save``
sends the version it was given, as the app's page does.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, Union

from scitex_sdk.file_versions import FileChanged

from ._folder import state_of


def _body(response) -> dict:
    try:
        body = json.loads(response.content)
    except (AttributeError, ValueError):
        return {}
    return body if isinstance(body, dict) else {}


def assert_second_save_is_refused(
    *,
    open_file: Callable[[], Any],
    save: Callable[[Any, Any], Any],
    stored: str | Path,
    texts: tuple = ("the first person's text", "the second person's text"),
    raises: bool = False,
) -> None:
    """Open twice, save twice; fail unless the second save changes nothing.

    ``stored`` is the file, or the folder of a thing made of several files.
    ``texts`` are the two contents passed to ``save``; both must differ from
    what is stored. The refusal must be a response with status 409 and the code
    ``file_changed``. ``raises=True`` is for a function that is no address: it
    must raise :class:`~scitex_sdk.file_versions.FileChanged` instead.
    """
    first, second = open_file(), open_file()
    before = state_of(stored)
    answer = save(first, texts[0])
    status = getattr(answer, "status_code", 200)
    if status >= 400 or _body(answer).get("success") is False:
        raise AssertionError(
            f"the first save was refused ({status}), nothing is proven"
        )
    after_first = state_of(stored)
    if after_first == before:
        raise AssertionError(f"the first save changed nothing in {stored}")

    try:
        answer = save(second, texts[1])
    except FileChanged:
        if not raises:
            raise AssertionError(
                "the address let FileChanged out, which is a server error for the "
                "page: answer 409 with file_changed_body(), or pass raises=True "
                "when this is no address"
            ) from None
        refusal = ""
    else:
        status = getattr(answer, "status_code", None)
        code = _body(answer).get("code")
        if raises:
            refusal = "it did not raise FileChanged"
        elif status != 409 or code != "file_changed":
            refusal = (
                f"it answered {status} with the code {code!r}, not 409 file_changed"
            )
        else:
            refusal = ""
    if state_of(stored) != after_first:
        raise AssertionError(
            "the second save, on an outdated version, overwrote the first one"
        )
    if refusal:
        raise AssertionError(f"the second save was not refused: {refusal}")


__all__ = ["assert_second_save_is_refused"]
