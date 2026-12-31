"""A number that a field cannot hold is refused; it is never changed without a word."""

import json

import pytest

from scitex_sdk.app.api_exec import ApiProblem, validate_params
from scitex_sdk.app.api_ops import ApiField, ApiOperation

OPERATION = ApiOperation(
    package="demo",
    resource="samples",
    verb="run",
    handler="demo:run",
    item=False,
    read_only=True,
    params=(ApiField("n", "integer", False), ApiField("effect", "number", False)),
)


def _refusal(raw):
    with pytest.raises(ApiProblem) as caught:
        validate_params(OPERATION, raw)
    return caught.value


@pytest.mark.parametrize("sent, kept", [(10, 10), (10.0, 10), ("10", 10), (-3, -3), (10**30, 10**30)])
def test_a_whole_number_is_kept(sent, kept):
    # Arrange
    raw = {"n": sent}
    # Act
    params = validate_params(OPERATION, raw)
    # Assert
    assert (params["n"], type(params["n"])) == (kept, int)


@pytest.mark.parametrize(
    "body",
    [
        '{"n": 10.7}', '{"n": -0.5}', '{"n": "10.7"}', '{"n": "ten"}', '{"n": 1e400}', '{"n": -1e400}',
        '{"n": Infinity}', '{"n": NaN}', '{"n": true}', '{"n": false}', '{"n": [10]}', '{"n": {}}',
    ],
)
def test_what_is_not_a_whole_number_is_refused(body):
    # Arrange
    raw = json.loads(body)
    # Act
    problem = _refusal(raw)
    # Assert
    assert (problem.status, problem.code) == (400, "api.invalid_parameter")


@pytest.mark.parametrize(
    "body", ['{"effect": 1e400}', '{"effect": NaN}', '{"effect": "inf"}', '{"effect": 1' + "0" * 400 + "}", '{"effect": true}']
)
def test_a_number_that_is_not_finite_is_refused(body):
    # Arrange
    raw = json.loads(body)
    # Act
    problem = _refusal(raw)
    # Assert
    assert (problem.status, problem.code) == (400, "api.invalid_parameter")


def test_a_decimal_number_is_kept_where_one_is_declared():
    # Arrange
    raw = {"effect": 10.7}
    # Act
    params = validate_params(OPERATION, raw)
    # Assert
    assert params["effect"] == 10.7


@pytest.mark.parametrize("part", ["'n'", "10.7", "a whole number"])
def test_the_answer_names_the_field_the_value_and_what_is_expected(part):
    # Arrange
    raw = {"n": 10.7}
    # Act
    problem = _refusal(raw)
    # Assert
    assert part in str(problem.detail)


def test_the_answer_shortens_a_long_value():
    # Arrange
    raw = {"n": "x" * 10_000}
    # Act
    problem = _refusal(raw)
    # Assert
    assert len(str(problem.detail)) < 200
