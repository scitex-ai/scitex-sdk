"""Keep all Python gates while bounding cold-install disk fan-out."""

from pathlib import Path

import yaml


def test_python_matrix_keeps_all_versions_and_one_inflight_leg():
    # Arrange
    root = Path(__file__).resolve().parents[1]
    workflow = yaml.safe_load(
        (root / ".github/workflows/python-package.yml").read_text()
    )
    configured = workflow["jobs"]["package"]
    strategy = configured["strategy"]
    # Act
    observation = (
        strategy["max-parallel"],
        set(strategy["matrix"]["python-version"]),
        strategy["fail-fast"],
        any("-m pytest tests/" in step.get("run", "") for step in configured["steps"]),
    )
    # Assert
    assert observation == (1, {"3.11", "3.12", "3.13"}, False, True)
