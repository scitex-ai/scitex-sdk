#!/usr/bin/env python3
"""scitex_sdk.app.i18n: settings, catalog placement, compile, untranslated report, extraction."""

import shutil
import sys
from pathlib import Path

import pytest
from django.http import HttpResponse
from django.template import engines
from django.template.response import SimpleTemplateResponse
from django.test import Client, override_settings
from django.urls import path
from django.utils.translation import get_language, override

from scitex_sdk.app.i18n import (
    LOCALE_MIDDLEWARE,
    SUPPORTED_LANGUAGES,
    _host_language,
    app_locale_dir,
    check_app_locales,
    compile_catalogs,
    i18n_settings,
    localized,
    make_messages,
    misplaced_locale_dirs,
    uncompiled_catalogs,
    untranslated_msgids,
    with_locale_middleware,
)

FIXTURE_LEAF = Path(__file__).parent / "i18n_fixture" / "leaf"
FIXTURE_APP = "tests.scitex_sdk.app.i18n_fixture.leaf._django"


@localized(cookie_name="demo_language")
def _localized_page(request):
    return HttpResponse(get_language())


@localized()
def _localized_template(request):
    template = engines["django"].from_string(
        "{% load i18n %}{% get_current_language as language %}{{ language }}"
    )
    return SimpleTemplateResponse(template)


urlpatterns = [
    path("localized/", _localized_page),
    path("template/", _localized_template),
]


@pytest.fixture
def language_client():
    with override_settings(ROOT_URLCONF=__name__):
        yield Client()


def test_localized_view_defaults_to_english(language_client):
    # Arrange
    path = "/localized/"
    # Act
    response = language_client.get(path, headers={"Accept-Language": "ja"})
    # Assert
    assert response.content == b"en"


def test_localized_view_uses_saved_language_without_a_query(language_client):
    # Arrange
    language_client.get("/localized/?lang=ja")
    # Act
    response = language_client.get("/localized/")
    # Assert
    assert response.content == b"ja"


def test_localized_view_explicit_choice_overrides_saved_language(language_client):
    # Arrange
    language_client.cookies["demo_language"] = "ja"
    # Act
    response = language_client.get("/localized/?lang=en")
    # Assert
    assert response.cookies["demo_language"].value == "en"


def test_localized_view_ignores_an_unsupported_query(language_client):
    # Arrange
    language_client.cookies["demo_language"] = "ja"
    # Act
    response = language_client.get("/localized/?lang=invalid")
    # Assert
    assert response.headers["Content-Language"] == "ja"


def test_localized_view_does_not_save_an_unsupported_value(language_client):
    # Arrange
    language_client.cookies["demo_language"] = "invalid"
    # Act
    response = language_client.get("/localized/?lang=invalid")
    # Assert
    assert "demo_language" not in response.cookies


def test_localized_view_varies_cache_by_cookie(language_client):
    # Arrange
    path = "/localized/"
    # Act
    response = language_client.get(path)
    # Assert
    assert "Cookie" in response.headers["Vary"]


def test_localized_template_renders_inside_translation_scope(language_client):
    # Arrange
    with override("en"):
        # Act
        response = language_client.get("/template/?lang=ja")
    # Assert
    assert response.content == b"ja"


def test_localized_view_uses_configured_cookie_name(language_client):
    # Arrange
    with override_settings(LANGUAGE_COOKIE_NAME="host_language"):
        # Act
        response = language_client.get("/template/?lang=ja")
    # Assert
    assert response.cookies["host_language"].value == "ja"


def test_localized_view_follows_the_host_language_without_a_cookie(language_client):
    # Arrange: the hub activated its deployment default for this request
    with override("ja"):
        # Act
        response = language_client.get("/localized/")
    # Assert
    assert response.content == b"ja"


def test_localized_view_normalises_a_regional_host_language(language_client):
    # Arrange
    with override("ja-jp"):
        # Act
        response = language_client.get("/localized/")
    # Assert
    assert response.headers["Content-Language"] == "ja"


def test_localized_view_saved_language_wins_over_the_host_language(language_client):
    # Arrange
    language_client.cookies["demo_language"] = "en"
    with override("ja"):
        # Act
        response = language_client.get("/localized/")
    # Assert
    assert response.content == b"en"


def test_localized_view_query_wins_over_saved_and_host_language(language_client):
    # Arrange
    language_client.cookies["demo_language"] = "ja"
    with override("ja"):
        # Act
        response = language_client.get("/localized/?lang=en")
    # Assert
    assert response.content == b"en"


def test_localized_view_unsupported_host_language_falls_back_to_default(
    language_client,
):
    # Arrange
    with override("de"):
        # Act
        response = language_client.get("/localized/")
    # Assert
    assert response.content == b"en"


def test_host_language_reads_the_request_language_code():
    # Arrange
    request = type("Request", (), {"LANGUAGE_CODE": "ja-JP"})()
    # Act
    with override("en"):
        language = _host_language(request, dict(SUPPORTED_LANGUAGES))
    # Assert
    assert language == "ja"


def test_host_language_is_none_without_django(monkeypatch):
    # Arrange: importing django.utils.translation fails
    monkeypatch.setitem(sys.modules, "django.utils.translation", None)
    request = object()
    # Act
    language = _host_language(request, dict(SUPPORTED_LANGUAGES))
    # Assert
    assert language is None

JAPANESE_PO = """msgid ""
msgstr ""
"Language: ja\\n"
"Content-Type: text/plain; charset=UTF-8\\n"

msgid "Save"
msgstr "保存"

msgid "Undo"
msgstr ""

#, fuzzy
msgid "Export"
msgstr "エクスポート"
"""


def _write_catalog(root: Path, text: str = JAPANESE_PO) -> Path:
    po_path = root / "ja" / "LC_MESSAGES" / "djangojs.po"
    po_path.parent.mkdir(parents=True)
    po_path.write_text(text, encoding="utf-8")
    return po_path


def test_i18n_settings_default_to_english():
    # Arrange
    expected = "en"
    # Act
    settings = i18n_settings()
    # Assert
    assert settings["LANGUAGE_CODE"] == expected


def test_i18n_settings_offer_japanese():
    # Arrange
    expected = "ja"
    # Act
    settings = i18n_settings()
    # Assert
    assert expected in dict(settings["LANGUAGES"])


def test_with_locale_middleware_inserts_before_common_middleware():
    # Arrange
    middleware = [
        "django.contrib.sessions.middleware.SessionMiddleware",
        "django.middleware.common.CommonMiddleware",
    ]
    # Act
    stack = with_locale_middleware(middleware)
    # Assert
    assert stack.index(LOCALE_MIDDLEWARE) == 1


def test_with_locale_middleware_does_not_duplicate_the_entry():
    # Arrange
    middleware = [LOCALE_MIDDLEWARE, "django.middleware.common.CommonMiddleware"]
    # Act
    stack = with_locale_middleware(middleware)
    # Assert
    assert stack.count(LOCALE_MIDDLEWARE) == 1


def test_app_locale_dir_is_inside_the_django_app_package():
    # Arrange
    app_module = FIXTURE_APP
    # Act
    locale_dir = app_locale_dir(app_module)
    # Assert
    assert locale_dir == FIXTURE_LEAF / "_django" / "locale"


def test_misplaced_locale_dirs_finds_catalogs_in_the_parent_package():
    # Arrange
    app_module = FIXTURE_APP
    # Act
    misplaced = misplaced_locale_dirs(app_module)
    # Assert
    assert misplaced == [FIXTURE_LEAF / "locale"]


def test_check_app_locales_warns_about_misplaced_catalogs():
    # Arrange
    from scitex_sdk.app._django import ScitexAppConfig
    from tests.scitex_sdk.app.i18n_fixture.leaf import _django as leaf_module

    config = ScitexAppConfig(FIXTURE_APP, leaf_module)
    # Act
    messages = check_app_locales([config])
    # Assert
    assert [message.id for message in messages] == ["scitex_sdk.app.W001"]


def test_uncompiled_catalogs_lists_a_po_without_mo(tmp_path):
    # Arrange
    po_path = _write_catalog(tmp_path)
    # Act
    uncompiled = uncompiled_catalogs(tmp_path)
    # Assert
    assert uncompiled == [po_path]


def test_compile_catalogs_writes_the_mo_beside_the_po(tmp_path):
    # Arrange
    po_path = _write_catalog(tmp_path)
    # Act
    compile_catalogs(tmp_path)
    # Assert
    assert po_path.with_suffix(".mo").is_file()


def test_untranslated_msgids_reports_empty_and_fuzzy_entries(tmp_path):
    # Arrange
    po_path = _write_catalog(tmp_path)
    # Act
    missing = untranslated_msgids(po_path)
    # Assert
    assert missing == ["Undo", "Export"]


def test_untranslated_msgids_accepts_a_single_japanese_plural_form(tmp_path):
    # Arrange
    po_path = _write_catalog(
        tmp_path,
        '"Plural-Forms: nplurals=1; plural=0;\\n"\n\n'
        'msgid "%s figure"\nmsgid_plural "%s figures"\nmsgstr[0] "%s 個の図"\n',
    )
    # Act
    missing = untranslated_msgids(po_path)
    # Assert
    assert missing == []


@pytest.mark.skipif(shutil.which("xgettext") is None, reason="GNU gettext not installed")
def test_make_messages_extracts_tsx_strings_into_djangojs(tmp_path):
    # Arrange
    app_dir = tmp_path / "_django"
    shutil.copytree(FIXTURE_LEAF / "_django", app_dir)
    make_messages(app_dir, ["ja"])
    # Act
    catalog = (app_dir / "locale" / "ja" / "LC_MESSAGES" / "djangojs.po").read_text()
    # Assert
    assert 'msgid "Saving…"' in catalog


@pytest.mark.skipif(shutil.which("xgettext") is None, reason="GNU gettext not installed")
def test_make_messages_extracts_template_strings_into_django(tmp_path):
    # Arrange
    app_dir = tmp_path / "_django"
    shutil.copytree(FIXTURE_LEAF / "_django", app_dir)
    make_messages(app_dir, ["ja"])
    # Act
    catalog = (app_dir / "locale" / "ja" / "LC_MESSAGES" / "django.po").read_text()
    # Assert
    assert 'msgid "Gallery"' in catalog
