"""A collection action stays reachable next to the resource's item route."""

import json

from django.test import Client, override_settings

HOST = dict(
    ROOT_URLCONF="tests._api_ops_collection_action",
    SCITEX_API_CALLER="tests._api_ops_collection_action.caller",
)


def test_a_collection_action_declared_after_get_is_reachable():
    # Arrange
    body = json.dumps({"name": "crate"})
    # Act
    with override_settings(**HOST):
        response = Client().post(
            "/api/v1/boxes/boxes/validate", body, content_type="application/json"
        )
    # Assert
    assert (response.status_code, response.json()["data"]["available"]) == (200, True)


def test_the_item_route_still_answers_beside_the_action():
    # Arrange
    url = "/api/v1/boxes/boxes/b1"
    # Act
    with override_settings(**HOST):
        response = Client().get(url)
    # Assert
    assert (response.status_code, response.json()["data"]["id"]) == (200, "b1")
