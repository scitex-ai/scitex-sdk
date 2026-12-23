"""What people type, written into generated source of another language.

Each function answers text that the target language reads back as exactly the
words that were typed.
"""

from __future__ import annotations

import html
import json
import re
import unicodedata

_MODULE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]*")


def literal(text: str) -> str:
    """A quoted string that Python, TOML, JSON and TypeScript read the same way."""
    return json.dumps(text, ensure_ascii=False).replace("\x7f", "\\u007f")


def docstring(text: str) -> str:
    """A Python docstring."""
    return f'""{literal(text)}""'


def one_line(text: str) -> str:
    """The words on one line, for a heading or a one-line field."""
    return " ".join(text.split())


def comment(text: str) -> str:
    """The words inside a ``/* ... */`` comment."""
    return one_line(text).replace("*/", "* /")


def markup(text: str) -> str:
    """Element content or a quoted attribute, in a Django template or in JSX."""
    return html.escape(text).replace("{", "&#123;").replace("}", "&#125;")


def class_prefix(label: str) -> str:
    """The letters of ``label`` that may start a class name."""
    words = unicodedata.normalize("NFKC", label)
    name = "".join(char for char in words if f"a{char}".isidentifier())
    return name if name.isidentifier() or not name else f"_{name}"


def module_name(name: str) -> str:
    """``name`` itself, when it can be a file name, a module and a CSS class."""
    if not isinstance(name, str) or not _MODULE_NAME.fullmatch(name):
        raise ValueError(
            f"App name {name!r}: use letters, digits, '_' and '-' only"
        )
    return name


def clean(text: str) -> str:
    """``text`` without what no UTF-8 file can hold (a lone surrogate)."""
    return str(text or "").encode("utf-8", "replace").decode("utf-8")
