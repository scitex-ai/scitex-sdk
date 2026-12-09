"""Exercise the release resolver against an actual Git history."""

import os
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOW = (
    Path(__file__).resolve().parents[1]
    / ".github/workflows/pypi-publish-and-github-release-on-tag.yml"
)
TAG = "v0.5.15"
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
    git(tmp_path, "commit", "--quiet", "--allow-empty", "-m", "Qualified source")
    commit = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "update-ref", "refs/remotes/origin/main", commit)
    git(tmp_path, "tag", "-a", TAG, "-m", "Qualified source")
    return tmp_path, commit


def resolve(repository, event, ref, workflow_sha, tag=TAG):
    steps = yaml.safe_load(WORKFLOW.read_text())["jobs"]["resolve"]["steps"]
    script = next(step["run"] for step in steps if step.get("id") == "source")
    output = repository / "github-output"
    env = dict(
        os.environ,
        GITHUB_EVENT_NAME=event,
        GITHUB_REF=ref,
        GITHUB_SHA=workflow_sha,
        RELEASE_TAG=tag,
        GITHUB_OUTPUT=str(output),
    )
    result = subprocess.run(
        ["bash", "-c", script],
        cwd=repository,
        env=env,
        capture_output=True,
        timeout=CHILD_DEADLINE_SECONDS,
    )
    return result.returncode, output.read_text() if output.exists() else None


@pytest.mark.parametrize("event", ["push", "workflow_dispatch"])
def test_release_uses_the_exact_main_commit(tagged_main, event):
    # Arrange
    repository, commit = tagged_main
    ref = f"refs/tags/{TAG}" if event == "push" else "refs/heads/main"
    workflow_sha = git(repository, "rev-parse", ref) if event == "push" else commit
    # Act
    result = resolve(repository, event, ref, workflow_sha)
    # Assert
    assert result == (0, f"version={TAG}\ncommit={commit}\n")


@pytest.mark.parametrize(
    ("event", "ref", "tag"),
    [
        ("workflow_dispatch", "refs/heads/develop", TAG),
        ("workflow_dispatch", "refs/heads/main", "main"),
        ("workflow_dispatch", "refs/heads/main", "v0.5.15rc1"),
        ("push", "refs/tags/v0.5.14", TAG),
    ],
)
def test_release_rejects_an_unqualified_ref_or_version(tagged_main, event, ref, tag):
    # Arrange
    repository, commit = tagged_main
    # Act
    returncode, output = resolve(repository, event, ref, commit, tag)
    # Assert
    assert (returncode != 0, output) == (True, None)


def test_release_rejects_a_tag_behind_main(tagged_main):
    # Arrange
    repository, commit = tagged_main
    git(repository, "commit", "--quiet", "--allow-empty", "-m", "Advance main")
    git(repository, "update-ref", "refs/remotes/origin/main", git(repository, "rev-parse", "HEAD"))
    # Act
    returncode, output = resolve(repository, "workflow_dispatch", "refs/heads/main", commit)
    # Assert
    assert (returncode != 0, output) == (True, None)
