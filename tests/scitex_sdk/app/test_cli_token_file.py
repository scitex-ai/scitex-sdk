"""The app CLI reads a token from a file, so it need not be typed."""

import click

from scitex_sdk.app._cli._app import _resolve_token, app


def test_token_file_supplies_the_token(tmp_path):
    # Arrange
    path = tmp_path / "token"
    path.write_text("scitex_" + "b" * 64 + "\n", encoding="utf-8")
    # Act
    with click.Context(click.Command("probe")):
        token = _resolve_token(None, str(path))
    # Assert
    assert token == "scitex_" + "b" * 64


def test_token_file_wins_over_a_typed_token(tmp_path):
    # Arrange
    path = tmp_path / "token"
    path.write_text("from-file\n", encoding="utf-8")
    # Act
    with click.Context(click.Command("probe")):
        token = _resolve_token("typed", str(path))
    # Assert
    assert token == "from-file"


def test_submit_and_install_dev_offer_token_file():
    # Arrange
    commands = [app.commands["submit"], app.commands["install-dev"]]
    # Act
    offered = [
        any(p.name == "token_file" for p in command.params) for command in commands
    ]
    # Assert
    assert offered == [True, True]
