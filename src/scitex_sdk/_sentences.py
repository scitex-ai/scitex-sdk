"""One sentence in the language of the person who reads it."""

from __future__ import annotations

from typing import Optional


def in_language(english: str, japanese: str, language: str | None = None) -> str:
    """The sentence in ``language``, else in the one active in Django, else English."""
    if language is None:
        from .app.i18n import SUPPORTED_LANGUAGES, _host_language

        language = _host_language(None, dict(SUPPORTED_LANGUAGES)) or "en"
    return japanese if language.lower().startswith("ja") else english
