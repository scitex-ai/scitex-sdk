"""An operation can say which places of the project it reads."""

import pytest

from scitex_sdk.app.api_mount import dump_inert_descriptor, parse_inert_descriptor
from scitex_sdk.app.api_ops import ApiOperation, build_plugin, operations
from scitex_sdk.app.api_plugin import ApiPluginContractError, ApiRoute, RateLimit

OUTSIDE = ["/etc", "~/notes", "../other", "data/../..", "data/*.csv", "C:\\data", "", " "]


def _operation(**more):
    return ApiOperation(
        "calc", "sums", "run", "calc.api:run", "Add", item=False, project_scoped=True, **more
    )


def _there_and_back(**more):
    """The operation as a host reads it from the descriptor of an installed app."""
    plugin = build_plugin("calc", "Calc", "1.0.0", [_operation(**more)])
    return operations(parse_inert_descriptor(dump_inert_descriptor(plugin)))[0]


def test_an_operation_that_does_not_say_what_it_reads_has_none():
    # Arrange
    operation = _operation()
    # Act
    reads = operation.reads
    # Assert
    assert reads is None


@pytest.mark.parametrize("reads", [None, (), ("data/surveys", ".scitex/calc/runs"), (".",)])
def test_a_host_reads_the_same_places_from_the_descriptor(reads):
    # Arrange
    declared = {"reads": reads}
    # Act
    found = _there_and_back(**declared)
    # Assert
    assert found.reads == reads


def test_a_descriptor_of_an_operation_that_does_not_say_names_no_reads():
    # Arrange
    plugin = build_plugin("calc", "Calc", "1.0.0", [_operation()])
    # Act
    text = dump_inert_descriptor(plugin)
    # Assert
    assert '"reads"' not in text


@pytest.mark.parametrize("place", OUTSIDE)
def test_an_operation_refuses_a_place_outside_the_project(place):
    # Arrange
    reads = ("data/surveys", place)
    # Act
    declare = lambda: _operation(reads=reads)  # noqa: E731
    # Assert
    with pytest.raises(ApiPluginContractError):
        declare()


@pytest.mark.parametrize("reads", ["data/surveys", (1,), {"data": 1}])
def test_an_operation_refuses_reads_that_are_not_a_list_of_paths(reads):
    # Arrange
    wrong = reads
    # Act
    declare = lambda: _operation(reads=wrong)  # noqa: E731
    # Assert
    with pytest.raises(ApiPluginContractError):
        declare()


def test_a_route_refuses_a_place_outside_the_project():
    # Arrange
    rate = RateLimit("standard", "light")
    # Act
    declare = lambda: ApiRoute("sums", ("GET",), rate, reads=("../other",))  # noqa: E731
    # Assert
    with pytest.raises(ApiPluginContractError):
        declare()
