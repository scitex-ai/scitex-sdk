"""A project-scoped operation names an unknown project: a specific problem.

The call goes through the real ``execute`` and the real host resolver
(``api_serve._project_resolver`` -> ``host.project_access`` ->
``project_context``), over a small in-memory project provider.
"""

from types import SimpleNamespace

import pytest
from django.conf import settings
from django.test import RequestFactory, override_settings

from scitex_sdk.app.api_exec import ApiCaller, execute
from scitex_sdk.app.api_serve import _project_resolver
from scitex_sdk.ui.project_scope import ProjectEntry
from tests._api_ops_leaf import OPERATIONS

if not settings.configured:
    settings.configure(DEFAULT_CHARSET="utf-8", DATABASES={}, INSTALLED_APPS=[])

CREATE = next(op for op in OPERATIONS if op.verb == "create")
FORMS = ("id (owner~slug)", "uid (prj_...)", "handle (owner/slug)")


class Projects:
    """Two accessible projects; ``a~lpha`` and ``prj_1`` name the first."""

    identifier_forms = FORMS

    def list_projects(self, request):
        return [ProjectEntry("a/lpha", "Alpha"), ProjectEntry("a/beta", "Beta")]

    def last_visited(self, request):
        return None

    def remember(self, request, project_id):
        pass

    def canonical_project_id(self, request, selector):
        return {"a~lpha": "a/lpha", "prj_1": "a/lpha"}.get(selector)


class Storage:
    def __init__(self, root):
        self.root = root

    def project_path(self, project_id, request):
        path = self.root / project_id.replace("/", "_")
        path.mkdir(exist_ok=True)
        return path

    def can_write(self, project_id, request):
        return True


_projects = Projects()


@pytest.fixture
def hosted(tmp_path):
    with override_settings(
        SCITEX_APP_MODE="hub",
        SCITEX_PROJECT_PROVIDER=__name__ + "._projects",
        SCITEX_PROJECT_STORAGE=Storage(tmp_path),
    ):
        yield


def _call(project, restricted_to=None):
    request = RequestFactory().get("/api/v1/notes/notes")
    request.user = SimpleNamespace(is_authenticated=True, username="a", pk="a")
    caller = ApiCaller(
        user=request.user, scopes=("*",), via="token", project=restricted_to
    )
    return execute(
        CREATE,
        caller,
        {"project": project, "title": "t"},
        resolve_project=_project_resolver(request),
        request=request,
    )


def test_an_unknown_project_is_a_specific_404_problem(hosted):
    # Arrange
    project = "a~nothing"
    # Act
    result = _call(project)
    # Assert
    assert (result.status, result.body["code"], result.body["parameter"]) == (
        404,
        "api.unknown_project",
        "project",
    )


def test_the_unknown_project_detail_names_the_value_and_the_accepted_forms(hosted):
    # Arrange
    project = "a~nothing"
    # Act
    body = _call(project).body
    # Assert
    assert (
        "'a~nothing'" in body["detail"],
        all(form in body["detail"] for form in FORMS),
        body["accepted_forms"],
    ) == (True, True, list(FORMS))


def test_an_alias_the_host_normalizes_reaches_the_project(hosted):
    # Arrange
    project = "prj_1"
    # Act
    result = _call(project)
    # Assert
    assert (result.status, result.body["data"]["project"]) == (201, "a/lpha")


def test_a_project_token_accepts_an_alias_of_its_own_project(hosted):
    # Arrange
    project = "a~lpha"
    # Act
    result = _call(project, restricted_to="a/lpha")
    # Assert
    assert (result.status, result.body["data"]["project"]) == (201, "a/lpha")


def test_a_project_token_still_refuses_another_project(hosted):
    # Arrange
    project = "a/beta"
    # Act
    result = _call(project, restricted_to="a/lpha")
    # Assert
    assert (result.status, result.body["code"]) == (403, "api.forbidden")


def test_a_project_token_naming_an_unknown_project_is_refused_not_unknown(hosted):
    # Arrange
    project = "a~nothing"
    # Act
    result = _call(project, restricted_to="a/lpha")
    # Assert
    assert (result.status, result.body["code"]) == (403, "api.forbidden")
