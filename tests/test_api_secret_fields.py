"""One-time secrets in an answer are never kept in a stored replay (API-I001)."""

import json
from pathlib import Path

import pytest
from django.test import Client, override_settings

from scitex_sdk.app.api_ops import operations
from tests import _api_ops_secret as leaf

HOOKS = dict(
    ROOT_URLCONF="tests._api_ops_secret",
    SCITEX_API_CALLER="tests._api_ops_secret.caller",
    SCITEX_API_IDEMPOTENCY_STORE=leaf.STORE,
)


@pytest.fixture(autouse=True)
def _hooks():
    with override_settings(**HOOKS):
        yield


def _mint(key):
    return Client().post(
        "/api/v1/vault/keys",
        json.dumps({"name": "ci"}),
        content_type="application/json",
        HTTP_AUTHORIZATION="Bearer owner",
        HTTP_IDEMPOTENCY_KEY=key,
    )


def test_the_first_answer_carries_the_secret():
    # Arrange
    key = "first-answer"
    # Act
    response = _mint(key)
    # Assert
    assert response.json()["data"]["token"].startswith("secret-")


def test_a_replay_withholds_the_secret_and_says_so():
    # Arrange
    _mint("replayed")
    # Act
    replay = _mint("replayed")
    # Assert
    assert (
        replay["Idempotent-Replayed"],
        replay.json()["data"]["token"],
        replay.json()["data"]["token_redacted"],
    ) == ("true", None, True)


def test_a_replay_keeps_the_other_fields():
    # Arrange
    first = _mint("kept").json()["data"]
    # Act
    replay = _mint("kept").json()["data"]
    # Assert
    assert (replay["id"], replay["name"]) == (first["id"], first["name"])


def test_the_secret_fields_survive_the_route_round_trip():
    # Arrange
    plugin = leaf.PLUGIN
    # Act
    op = operations(plugin)[0]
    # Assert
    assert tuple(op.secret_fields) == ("token",)


def test_the_secret_fields_are_in_openapi():
    # Arrange
    fragment = leaf.PLUGIN.openapi_fragment()
    # Act
    found = [
        op.get("x-scitex-secret-fields")
        for item in fragment["paths"].values()
        for op in item.values()
        if isinstance(op, dict) and "operationId" in op
    ]
    # Assert
    assert found == [["token"]]


FIXTURE = Path(__file__).parent / "fixtures" / "descriptor_0_5_0_calc.json"


def test_a_descriptor_without_secrets_is_byte_identical_to_0_5_0():
    # Arrange
    from scitex_sdk.app.api_mount import dump_inert_descriptor
    from tests import _api_ops_tier as calc

    expected = FIXTURE.read_text()
    # Act
    written = dump_inert_descriptor(calc.PLUGIN) + "\n"
    # Assert
    assert written == expected


def test_a_descriptor_with_secrets_round_trips():
    # Arrange
    from scitex_sdk.app.api_mount import dump_inert_descriptor, parse_inert_descriptor

    text = dump_inert_descriptor(leaf.PLUGIN)
    # Act
    parsed = parse_inert_descriptor(text)
    # Assert
    assert tuple(operations(parsed)[0].secret_fields) == ("token",)
