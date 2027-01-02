"""The shared Django error page applies only to browser navigation."""

import pytest
from django.conf import settings
from django.http import HttpResponse
from django.test import Client, override_settings
from django.urls import path

_MESSAGE = "This run does not exist."


def missing(request):
    return HttpResponse(_MESSAGE, status=404)


def json_missing(request):
    return HttpResponse(
        '{"error":"missing"}', status=404, content_type="application/json"
    )


def existing_page(request):
    return HttpResponse("<h1>Custom error</h1>", status=403)


def failed(request):
    return HttpResponse("private exception detail", status=500)


urlpatterns = [
    path("missing/", missing),
    path("json/", json_missing),
    path("branded/", existing_page),
    path("failed/", failed),
]

_NAVIGATION = {"HTTP_ACCEPT": "text/html", "HTTP_SEC_FETCH_MODE": "navigate"}


@pytest.mark.parametrize(
    ("url", "headers", "status", "expected"),
    [
        (
            "/missing/",
            _NAVIGATION,
            404,
            (b"Assay workspace", b"Go back", _MESSAGE.encode()),
        ),
        (
            "/missing/",
            {"HTTP_ACCEPT": "text/html", "HTTP_SEC_FETCH_MODE": "cors"},
            404,
            (_MESSAGE.encode(),),
        ),
        ("/missing/", {"HTTP_ACCEPT": "*/*"}, 404, (_MESSAGE.encode(),)),
        ("/json/", _NAVIGATION, 404, (b'{"error":"missing"}',)),
        ("/branded/", _NAVIGATION, 403, (b"<h1>Custom error</h1>",)),
        ("/failed/", _NAVIGATION, 500, (b"Assay workspace", b"Go back")),
    ],
)
def test_browser_navigation_formats_plain_error_responses(
    url, headers, status, expected
):
    # Arrange
    client = Client()
    checks = (
        b"Assay workspace",
        b"Go back",
        _MESSAGE.encode(),
        b'{"error":"missing"}',
        b"<h1>Custom error</h1>",
        b"private exception detail",
    )
    # Act
    with override_settings(
        MIDDLEWARE=["scitex_sdk.ui.middleware.BrowserErrorPageMiddleware"],
        ROOT_URLCONF=__name__,
        SCITEX_ERROR_PAGE_TITLE="Assay workspace",
    ):
        response = client.get(url, **headers)
    # Assert
    assert (
        response.status_code,
        tuple(text for text in checks if text in response.content),
    ) == (status, expected)


def test_browser_error_page_uses_the_app_header_and_home(tmp_path):
    # Arrange
    header = tmp_path / "app_header.html"
    header.write_text("<header>Assay tools</header>", encoding="utf-8")
    template_settings = [dict(settings.TEMPLATES[0], DIRS=[str(tmp_path)])]
    # Act
    with override_settings(
        MIDDLEWARE=["scitex_sdk.ui.middleware.BrowserErrorPageMiddleware"],
        ROOT_URLCONF=__name__,
        TEMPLATES=template_settings,
        SCITEX_ERROR_PAGE_HEADER=header.name,
        SCITEX_ERROR_PAGE_HOME="/assay/",
    ):
        body = Client().get("/missing/", **_NAVIGATION).content
    # Assert
    assert (b"<header>Assay tools</header>" in body, b'href="/assay/"' in body) == (
        True,
        True,
    )
