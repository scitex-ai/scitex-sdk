"""CPU workflows respect organization admission and host quarantine labels."""
from pathlib import Path

import pytest
import yaml


WORKFLOWS = Path(__file__).resolve().parents[1] / '.github' / 'workflows'
ADMISSION = 'scitex-ai/.github/.github/workflows/runner-admission.yml@d7d96c34d68cdfbb5503a933591f7748b5aa30ee'
DESTINATION = " ".join('''${{ needs.runner-admission.outputs.native_authorized == 'true'
    && fromJSON('{"group":"Organization","labels":["self-hosted","Linux","X64","scitex-org-cpu"]}')
    || fromJSON('["ubuntu-latest"]') }}'''.split())
POOL = '["self-hosted","Linux","X64","scitex-org-cpu"]'
# The regular checks can select their runner pool through CI_CHECKS_RUNS_ON.
REQUESTS = {
    'python-package.yml': "${{ vars.CI_CHECKS_RUNS_ON || '" + POOL + "' }}",
    'frontend.yml': "${{ (!inputs.ref && vars.CI_CHECKS_RUNS_ON) || '" + POOL + "' }}",
}
CPU_JOBS = [
    ('python-package.yml', 'package'),
    ('frontend.yml', 'typecheck'),
    ('frontend.yml', 'lint'),
    ('frontend.yml', 'vitest'),
    ('frontend.yml', 'header-browser'),
    ('app-ui-retirement.yml', 'published-consumer-graphs'),
]


@pytest.mark.parametrize('filename,job_name', CPU_JOBS)
def test_cpu_jobs_require_admission_and_the_quarantine_aware_pool(filename, job_name):
    # Arrange
    jobs = yaml.safe_load((WORKFLOWS / filename).read_text())['jobs']
    job = jobs[job_name]
    # Act
    contract = (jobs.get('runner-admission'), job.get('needs'),
                ' '.join(str(job['runs-on']).split()))
    # Assert
    assert (contract[0], 'runner-admission' in contract[1], contract[2]) == (
        {'uses': ADMISSION, 'permissions': {}, 'with': {
            'runs_on': REQUESTS.get(filename, POOL)}},
        True, DESTINATION)


def test_tag_push_publishes_after_the_exact_source_and_tests_pass():
    # Arrange
    path = WORKFLOWS / "pypi-publish-and-github-release-on-tag.yml"
    # Act
    jobs = yaml.safe_load(path.read_text())["jobs"]
    # Assert
    assert (
        jobs["prove"]["if"],
        jobs["build"]["needs"],
        jobs["inspect"]["needs"],
        jobs["install"]["needs"],
        jobs["publish"]["needs"],
        jobs["github-release"]["needs"],
        jobs["publish"].get("if"),
        jobs["publish"]["environment"]["name"],
        jobs["publish"]["permissions"],
        {job["runs-on"] for job in jobs.values()},
    ) == (
        "github.event_name == 'push' || github.ref == 'refs/heads/main'",
        "prove",
        "build",
        ["build", "inspect"],
        ["prove", "build", "inspect", "install"],
        ["prove", "build", "inspect", "publish"],
        None,
        "pypi",
        {"contents": "read", "id-token": "write"},
        {"ubuntu-24.04"},
    )
