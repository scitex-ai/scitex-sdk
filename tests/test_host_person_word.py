"""The word a page keeps one account's unsaved text under."""

from types import SimpleNamespace

import pytest
from django.test import override_settings
from django.utils.crypto import salted_hmac

from scitex_sdk.host import person_word


def _word(key):
    return person_word(SimpleNamespace(pk=key))


@override_settings(SCITEX_APP_MODE="hub")
def test_one_account_has_the_same_word_on_every_visit():
    # Arrange
    first = _word(41)
    # Act
    second = _word(41)
    # Assert
    assert second == first


@override_settings(SCITEX_APP_MODE="hub")
def test_two_accounts_have_different_words():
    # Arrange
    first = _word(41)
    # Act
    second = _word(42)
    # Assert
    assert second != first


@override_settings(SCITEX_APP_MODE="hub")
def test_the_word_stays_what_browsers_already_keep_texts_under():
    # Arrange
    known = salted_hmac("scitex_writer.unsaved-text", "41").hexdigest()
    # Act
    word = _word(41)
    # Assert
    assert word == known


@override_settings(SCITEX_APP_MODE="hub")
def test_the_word_does_not_tell_the_account():
    # Arrange
    key = "account-4711"
    # Act
    word = _word(key)
    # Assert
    assert len(word) >= 32 and key not in word


@override_settings(SCITEX_APP_MODE="hub")
@pytest.mark.parametrize("visitor", [None, SimpleNamespace(), SimpleNamespace(pk=None)])
def test_a_visitor_without_an_account_has_none(visitor):
    # Arrange
    # Act
    word = person_word(visitor)
    # Assert
    assert word == ""


@override_settings(SCITEX_APP_MODE="standalone")
def test_the_app_alone_has_one_local_person():
    # Arrange
    nobody = None
    # Act
    word = person_word(nobody)
    # Assert
    assert word == "local"
