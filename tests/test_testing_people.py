"""The two tests every app can run, tried on small apps that are right or wrong."""

import json
import types
from pathlib import Path

import pytest
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
from django.test import Client, override_settings
from django.urls import include, path, re_path

from scitex_sdk.file_versions import (
    FileChanged,
    file_changed_body,
    file_version,
    save_below,
    version_below,
)
from scitex_sdk.files_below import read_below, write_below
from scitex_sdk.testing.looking import assert_looking_changes_nothing
from scitex_sdk.testing.saving import assert_second_save_is_refused

NAME = "main.tex"


@pytest.fixture
def project(tmp_path):
    (tmp_path / NAME).write_text("start", encoding="utf-8")
    return tmp_path


def said_by(action, kind=AssertionError):
    with pytest.raises(kind) as caught:
        action()
    return str(caught.value)


def mounted(urlpatterns):
    """The addresses below ``/apps/notes/``, as a host mounts an app."""
    urls = types.ModuleType("notes_urls")
    urls.urlpatterns = [path("apps/notes/", include(list(urlpatterns)))]
    return override_settings(ROOT_URLCONF=urls, ALLOWED_HOSTS=["*"])


# -------------------------------------------------------- two people save


def _saving(project, save):
    def view(request):
        if request.method == "GET":
            data = read_below(project, NAME)
            return JsonResponse({"text": data.decode(), "version": file_version(data)})
        sent = json.loads(request.body)
        return save(sent["text"].encode(), sent["version"])

    return [path("file/", view)]


def _two_people(project, save):
    client = Client()
    address = "/apps/notes/file/"
    with mounted(_saving(project, save)):
        assert_second_save_is_refused(
            open_file=lambda: client.get(address).json(),
            save=lambda opened, text: client.post(
                address,
                {"text": text, "version": opened["version"]},
                content_type="application/json",
            ),
            stored=project / NAME,
        )


def test_an_app_that_compares_passes_and_keeps_the_first_text(project):
    # Arrange
    def save(data, version):
        try:
            return JsonResponse(
                {"version": save_below(project, NAME, data, expected=version)}
            )
        except FileChanged as changed:
            return JsonResponse(file_changed_body(changed), status=changed.status)

    # Act
    _two_people(project, save)
    # Assert
    assert read_below(project, NAME) == b"the first person's text"


def _overwrites(project, data, version):
    write_below(project, NAME, data)
    return JsonResponse({"success": True})


def _says_no_but_writes(project, data, version):
    outdated = version != version_below(project, NAME)
    write_below(project, NAME, data)
    return JsonResponse({"code": "file_changed"}, status=409 if outdated else 200)


def _does_nothing(project, data, version):
    return JsonResponse({"success": True})


def _refuses_all(project, data, version):
    return JsonResponse({"code": "file_changed"}, status=409)


def _answers_200(project, data, version):
    try:
        save_below(project, NAME, data, expected=version)
    except FileChanged:
        pass
    return JsonResponse({"success": True})


def _lets_it_out(project, data, version):
    save_below(project, NAME, data, expected=version)
    return JsonResponse({"success": True})


@pytest.mark.parametrize(
    "wrong, reason",
    [
        (_overwrites, "overwrote the first one"),
        (_says_no_but_writes, "overwrote the first one"),
        (_does_nothing, "the first save changed nothing"),
        (_refuses_all, "the first save was refused"),
        (_answers_200, "answered 200"),
        (_lets_it_out, "let FileChanged out"),
    ],
)
def test_an_app_that_loses_a_text_or_hides_it_fails(project, wrong, reason):
    # Arrange
    def save(data, version):
        return wrong(project, data, version)

    # Act
    message = said_by(lambda: _two_people(project, save))
    # Assert
    assert reason in message


def test_a_function_that_is_no_address_raises(project):
    # Arrange
    def save(version, text):
        return save_below(project, NAME, text.encode(), expected=version)

    # Act
    assert_second_save_is_refused(
        open_file=lambda: version_below(project, NAME),
        save=save,
        stored=project,
        raises=True,
    )
    # Assert
    assert read_below(project, NAME) == b"the first person's text"


# ------------------------------------------------- looking changes nothing


def _page(request, **_):
    return HttpResponse("page")


def _forbidden(request, **_):
    return HttpResponse(status=403)


def _right_app():
    return [
        path("", _page, name="index"),
        path("file/<path:name>", _page),
        path(
            "item/<int:pk>/",
            include(([path("save/", _forbidden, name="save")], "item")),
        ),
        re_path(r"^old/(?P<kind>[a-z]+)/(?:page-(?P<pk>\d+)/)?$", _page),
    ]


VALUES = {"name": ["a b.txt", "sub/c.txt"], "pk": 7, "kind": "figures"}


def _look(project, urlpatterns, **changed):
    given = {
        "client": Client(),
        "folder": project,
        "values": VALUES,
        "effects": (),
        "prefix": "/apps/notes/",
        **changed,
    }
    with mounted(urlpatterns):
        return assert_looking_changes_nothing(urlpatterns, **given)


def test_every_address_is_visited_with_every_method_and_value(project):
    # Arrange
    urls = [
        "",
        "file/a%20b.txt",
        "file/sub/c.txt",
        "item/7/save/",
        "old/figures/",
        "old/figures/page-7/",
    ]
    # Act
    visits = _look(project, _right_app(), effects=["item:save"])
    # Assert
    assert sorted((v.method, v.url) for v in visits) == sorted(
        (method, f"/apps/notes/{url}")
        for url in urls
        for method in ("GET", "POST", "PUT", "DELETE")
    )


def test_an_address_with_an_effect_can_be_named_by_its_route(project):
    # Arrange
    route = "item/<int:pk>/save/"
    # Act
    visits = _look(project, _right_app(), effects=[route], refused=(403,))
    # Assert
    assert {v.status for v in visits if v.route == route} == {403}


def test_an_unknown_parameter_fails(project):
    # Arrange
    urlpatterns = [*_right_app(), path("new/<str:chapter>/", _page)]
    # Act
    message = said_by(lambda: _look(project, urlpatterns))
    # Assert
    assert "'new/<str:chapter>/': no value for the parameter chapter" in message


def test_a_name_in_effects_that_no_address_has_fails(project):
    # Arrange
    effects = ["item:svae"]
    # Act
    message = said_by(lambda: _look(project, _right_app(), effects=effects))
    # Assert
    assert "no address is called 'item:svae'" in message


def _adds(project):
    (project / "cache").mkdir(exist_ok=True)
    return HttpResponse("page")


def _changes(project):
    (project / NAME).write_text("other", encoding="utf-8")
    return HttpResponse(status=403)


def _removes(project):
    (project / NAME).unlink(missing_ok=True)
    return HttpResponse("page")


def _streams(project):
    def lines():
        yield b"one"
        (project / NAME).write_text("other", encoding="utf-8")

    return StreamingHttpResponse(lines())


@pytest.mark.parametrize(
    "effect, said",
    [
        (_adds, "added cache"),
        (_changes, f"changed {NAME}"),
        (_removes, f"removed {NAME}"),
        (_streams, f"changed {NAME}"),
    ],
)
def test_a_page_that_changes_the_folder_fails_whatever_it_answers(
    project, effect, said
):
    # Arrange
    urlpatterns = [path("", _page), path("page/", lambda request: effect(project))]
    # Act
    message = said_by(lambda: _look(project, urlpatterns))
    # Assert
    assert f"GET /apps/notes/page/: {said}" in message


def test_an_effect_outside_the_folder_fails(project):
    # Arrange
    calls = []

    def ask(request):
        if request.method == "POST":
            calls.append("the question")
        return HttpResponse("page")

    # Act
    message = said_by(
        lambda: _look(
            project,
            [path("ask/", ask)],
            unchanged={"calls of the model": lambda: len(calls)},
        )
    )
    # Assert
    assert "POST /apps/notes/ask/: calls of the model: 0 became 1" in message


@pytest.mark.parametrize("status", [200, 302, 400, 401])
def test_an_effect_that_is_not_refused_exactly_fails(project, status):
    # Arrange
    urlpatterns = [
        path("", _page),
        path("save/", lambda request: HttpResponse(status=status)),
    ]
    # Act
    message = said_by(lambda: _look(project, urlpatterns, effects=["save/"]))
    # Assert
    assert (
        f"POST /apps/notes/save/: has an effect and answered {status}, not 403 or 404"
        in message
    )


def test_an_effect_that_answers_405_only_proves_nothing(project):
    # Arrange
    def nothing(request):
        return HttpResponse(status=200 if request.method == "GET" else 405)

    # Act
    message = said_by(
        lambda: _look(project, [path("save/", nothing)], effects=["save/"])
    )
    # Assert
    assert "no method was refused" in message


def test_a_view_that_breaks_fails(project):
    # Arrange
    def breaks(request):
        return HttpResponse(json.loads(request.body)["text"])

    # Act
    message = said_by(lambda: _look(project, [path("", _page), path("save/", breaks)]))
    # Assert
    assert "POST /apps/notes/save/: raised KeyError" in message


def test_the_body_of_an_address_is_sent(project):
    # Arrange
    def needs_text(request):
        given = request.method == "GET" or json.loads(request.body)["text"]
        return HttpResponse(status=200 if given else 400)

    # Act
    visits = _look(
        project, [path("check/", needs_text)], bodies={"check/": {"text": "words"}}
    )
    # Assert
    assert {v.status for v in visits} == {200}


def test_an_address_hidden_by_another_one_fails(project):
    # Arrange
    urlpatterns = [path("<path:name>", _page), path("save/", _forbidden)]
    # Act
    message = said_by(lambda: _look(project, urlpatterns))
    # Assert
    assert "does not reach the address 'save/'" in message


def test_a_person_who_can_open_nothing_proves_nothing(project):
    # Arrange
    urlpatterns = [path("", _forbidden)]
    # Act
    message = said_by(lambda: _look(project, urlpatterns))
    # Assert
    assert "no page could be opened" in message


def test_a_client_whose_csrf_check_would_hide_the_answer_is_refused(project):
    # Arrange
    client = Client(enforce_csrf_checks=True)
    # Act
    message = said_by(lambda: _look(project, _right_app(), client=client), ValueError)
    # Assert
    assert "CSRF" in message


def test_the_stored_folder_is_compared_without_following_links(project):
    # Arrange
    (project / "loop").symlink_to(Path("."))
    # Act
    visits = _look(project, [path("", _page)])
    # Assert
    assert len(visits) == 4


# ------------------------------- hosts, actions, and refusals of their own


def _needs_a_project(request):
    if request.GET.get("project") != "owner/slug":
        return HttpResponse(status=404)
    return HttpResponse(status=200 if request.method == "GET" else 403)


def test_the_query_is_added_to_every_address(project):
    # Arrange
    query = {"project": "owner/slug"}
    # Act
    visits = _look(
        project,
        [path("save/", _needs_a_project)],
        query=query,
        effects=["save/"],
        refused=403,
    )
    # Assert
    assert {(v.url, v.status) for v in visits} == {
        ("/apps/notes/save/?project=owner%2Fslug", 200),
        ("/apps/notes/save/?project=owner%2Fslug", 403),
    }


def test_a_forgotten_query_fails_although_404_is_a_refusal(project):
    # Arrange
    urlpatterns = [path("save/", _needs_a_project)]
    # Act
    message = said_by(lambda: _look(project, urlpatterns, effects=["save/"]))
    # Assert
    assert "every answer to POST is 404: the prefix, the query or the" in message


def _runs(deleting):
    """One address, several actions: listing is allowed, deleting is not."""

    def run(request):
        if request.method != "POST":
            return HttpResponse(status=200 if request.method == "GET" else 405)
        action = json.loads(request.body)["action"]
        return HttpResponse(status=200 if action == "list" else deleting)

    return [path("run/", run)]


def _look_at_actions(project, deleting, **changed):
    given = {
        "bodies": {"run/": [{"action": "list"}, {"action": "delete"}]},
        "effect_of": lambda address, method, parameters: (
            address.route == "run/"
            and method == "POST"
            and parameters["action"] == "delete"
        ),
        **changed,
    }
    return _look(project, _runs(deleting), **given)


def test_a_function_tells_the_actions_of_one_address_apart(project):
    # Arrange
    refused = 403
    # Act
    visits = _look_at_actions(project, refused)
    # Assert
    assert [(v.parameters["action"], v.status) for v in visits if v.method == "POST"] == [
        ("list", 200),
        ("delete", 403),
    ]


@pytest.mark.parametrize("answered", [200, 405])
def test_an_action_the_function_names_must_be_refused(project, answered):
    # Arrange
    what = "POST /apps/notes/run/ with {'action': 'delete'}"
    # Act
    message = said_by(lambda: _look_at_actions(project, answered))
    # Assert
    assert f"{what}: has an effect and answered {answered}, not 403 or 404" in message


def test_a_function_can_ask_for_one_status(project):
    # Arrange
    def effect_of(address, method, parameters):
        return 403 if parameters.get("action") == "delete" else None

    # Act
    message = said_by(lambda: _look_at_actions(project, 404, effect_of=effect_of))
    # Assert
    assert "answered 404, not 403" in message


def test_a_function_that_names_no_request_fails(project):
    # Arrange
    def effect_of(address, method, parameters):
        return parameters.get("action") == "remove"

    # Act
    message = said_by(lambda: _look_at_actions(project, 403, effect_of=effect_of))
    # Assert
    assert "effect_of named no request" in message


def _two_refusals():
    def missing(request):
        return HttpResponse(status=404)

    return [path("", _page), path("save/", missing), path("ask/", missing, name="ask")]


def test_each_address_can_have_its_own_refusal(project):
    # Arrange
    effects = {"save/": 403, "ask": (403, 404)}
    # Act
    message = said_by(lambda: _look(project, _two_refusals(), effects=effects))
    # Assert
    assert [line.split(":")[0].strip() for line in message.splitlines()[1:]] == [
        "POST /apps/notes/save/",
        "PUT /apps/notes/save/",
        "DELETE /apps/notes/save/",
        "/apps/notes/save/",
    ]
