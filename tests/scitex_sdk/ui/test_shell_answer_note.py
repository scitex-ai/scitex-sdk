"""The app shell says at the chat input that an AI's answer may contain errors."""

from pathlib import Path

import scitex_sdk.ui

SHELL = Path(scitex_sdk.ui.__file__).parent / (
    "templates/scitex_sdk/ui/standalone_shell.html"
)


def test_the_note_stands_after_the_chat_input():
    # Arrange
    page = SHELL.read_text(encoding="utf-8")
    # Act
    after = page[page.index('id="stx-shell-ai-input"') :]
    # Assert
    assert after.count('class="stx-shell-ai-answer-note"') == 1
