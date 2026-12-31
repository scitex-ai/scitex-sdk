"""Exercise the release proof against an actual Git history."""

import os
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOW = (
    Path(__file__).resolve().parents[1]
    / ".github/workflows/pypi-publish-and-github-release-on-tag.yml"
)
TAG = "v0.5.43"
CHILD_DEADLINE_SECONDS = 300


def git(repository, *args):
    return subprocess.check_output(
        ["git", *args], cwd=repository, text=True, timeout=CHILD_DEADLINE_SECONDS
    ).strip()


@pytest.fixture
def tagged_main(tmp_path):
    git(tmp_path, "init", "--quiet")
    git(tmp_path, "config", "user.name", "Release test")
    git(tmp_path, "config", "user.email", "release-test@example.invalid")
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "0.5.43"\n')
    (tmp_path / "CHANGELOG.md").write_text(
        "## [0.5.43]\n\n- Release notes.\n\n## [0.5.42]\n\n- Previous notes.\n"
    )
    git(tmp_path, "add", "pyproject.toml", "CHANGELOG.md")
    git(tmp_path, "commit", "--quiet", "-m", "Qualified source")
    commit = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "update-ref", "refs/remotes/origin/main", commit)
    git(tmp_path, "tag", "-a", TAG, "-m", "Qualified source")
    return tmp_path, commit


def prove(repository, tag=TAG):
    steps = yaml.safe_load(WORKFLOW.read_text())["jobs"]["prove"]["steps"]
    script = next(step["run"] for step in steps if step.get("id") == "commit")
    output = repository / "github-output"
    env = dict(os.environ, TAG=tag, RUNNER_TEMP=str(repository), GITHUB_OUTPUT=str(output))
    result = subprocess.run(
        ["bash", "-c", script],
        cwd=repository,
        env=env,
        capture_output=True,
        timeout=CHILD_DEADLINE_SECONDS,
    )
    return result.returncode, output.read_text() if output.exists() else None


def test_release_proves_a_tag_on_main_history(tagged_main):
    # Arrange
    repository, tagged_commit = tagged_main
    git(repository, "commit", "--quiet", "--allow-empty", "-m", "Advance main")
    git(repository, "update-ref", "refs/remotes/origin/main", git(repository, "rev-parse", "HEAD"))
    git(repository, "checkout", "--quiet", "--detach", TAG)
    # Act
    result = prove(repository)
    # Assert
    assert result == (0, f"commit={tagged_commit}\n")


def test_release_rejects_a_tag_off_main_first_parent_history(tagged_main):
    # Arrange
    repository, main = tagged_main
    git(repository, "commit", "--quiet", "--allow-empty", "-m", "Topic commit")
    topic = git(repository, "rev-parse", "HEAD")
    git(repository, "tag", "--force", TAG, topic)
    git(repository, "checkout", "--quiet", "--detach", main)
    git(repository, "merge", "--quiet", "--no-ff", "-m", "Merge topic", topic)
    git(repository, "update-ref", "refs/remotes/origin/main", git(repository, "rev-parse", "HEAD"))
    git(repository, "checkout", "--quiet", "--detach", TAG)
    # Act
    returncode, output = prove(repository)
    # Assert
    assert (returncode != 0, output) == (True, None)


def test_release_rejects_a_tag_that_disagrees_with_package_version(tagged_main):
    # Arrange
    repository, _ = tagged_main
    git(repository, "tag", "v0.5.44", "HEAD")
    # Act
    returncode, output = prove(repository, "v0.5.44")
    # Assert
    assert (returncode != 0, output) == (True, None)


def test_release_rejects_a_tag_without_notes(tagged_main):
    # Arrange
    repository, _ = tagged_main
    (repository / "CHANGELOG.md").write_text("## [0.5.42]\n\n- Previous notes.\n")
    git(repository, "commit", "--quiet", "-am", "No notes for the tag")
    commit = git(repository, "rev-parse", "HEAD")
    git(repository, "update-ref", "refs/remotes/origin/main", commit)
    git(repository, "tag", "--force", TAG, commit)
    # Act
    returncode, output = prove(repository)
    # Assert
    assert (returncode != 0, output) == (True, None)
