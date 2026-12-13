#!/usr/bin/env python3
"""The immersive contract: `data-stx-immersive` on <html> hides the app header.

An app that needs the whole screen (Live Paper's full-screen view, or a phone
reader scrolling the paper down) sets the attribute; the SDK's header steps
aside until the app clears it. The contract is documented in
``docs/ui/immersive-contract.md``, which the host (the hub) follows for its
own chrome.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
HEADER = REPO / "src/scitex_sdk/ui/static/scitex_sdk/ui/css/app/app-header.css"
DOC = REPO / "docs/ui/immersive-contract.md"


def _immersive_hidden() -> set[str]:
    css = re.sub(r"/\*.*?\*/", "", HEADER.read_text(encoding="utf-8"), flags=re.DOTALL)
    hidden = set()
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if not re.search(r"display:\s*none\s*!important", body):
            continue
        for part in selectors.split(","):
            part = part.strip()
            if part.startswith(":root[data-stx-immersive]"):
                hidden.add(part.removeprefix(":root[data-stx-immersive]").strip())
    return hidden


def test_immersive_hides_the_app_header():
    # Arrange
    header = {"[data-stx-app-header]", ".stx-app-header"}
    # Act
    hidden = _immersive_hidden()
    # Assert
    assert header <= hidden


def test_the_contract_is_documented_with_its_attribute():
    # Arrange
    attribute = "data-stx-immersive"
    # Act
    doc = DOC.read_text(encoding="utf-8")
    # Assert
    assert attribute in doc
