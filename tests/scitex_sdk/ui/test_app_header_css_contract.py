#!/usr/bin/env python3
"""App header row contract: slot order and the one-row phone header.

The header is ONE flex row, ``[title] [version] [project selector] ... [actions]``.
Two stylesheets share that arrangement: ``app/project-selector.css`` owns the
selector slot (``order: 1`` + ``margin-right: auto``) and ``app/app-header.css``
owns the actions (``order: 2``). The pair is asserted as a RELATION, on desktop
and inside the phone media block, so neither half can move alone.

On phones (``max-width: 600px`` or a coarse pointer) the header used to wrap
into three rows (title, full-width selector, actions alone), which took ~190px
of an iPhone 13's ~660px visible height. It is now one row: no wrapping, the
selector shares the free space and truncates, the version badge is hidden, and
controls keep the 44px touch minimum. Layout is measured in a real browser by
``tests/browser/app-header.spec.ts``; this file pins the declarations.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
CSS = REPO / "src/scitex_sdk/ui/static/scitex_sdk/ui/css/app"
HEADER = CSS / "app-header.css"
SELECTOR = CSS / "project-selector.css"

PHONE_QUERY = "@media (max-width: 600px), (pointer: coarse)"
SLOT = ".stx-app-header__slot--project-selector"
ACTIONS = ".stx-app-header__actions"


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)


def _media_blocks(css: str, query: str) -> list[str]:
    """Return the bodies of every ``query { ... }`` block (brace-balanced)."""
    bodies = []
    start = css.find(query)
    while start != -1:
        open_at = css.index("{", start)
        depth = 0
        for index in range(open_at, len(css)):
            if css[index] == "{":
                depth += 1
            elif css[index] == "}":
                depth -= 1
                if depth == 0:
                    bodies.append(css[open_at + 1 : index])
                    break
        start = css.find(query, open_at)
    return bodies


def _top_level(css: str) -> str:
    """The stylesheet with every @media block removed."""
    out, depth, index = [], 0, 0
    while index < len(css):
        if depth == 0 and css.startswith("@media", index):
            open_at = css.index("{", index)
            depth, index = 1, open_at + 1
            while depth:
                depth += {"{": 1, "}": -1}.get(css[index], 0)
                index += 1
            continue
        out.append(css[index])
        index += 1
    return "".join(out)


def _decls(css: str, selector: str) -> dict[str, str]:
    """Merged declarations of every rule whose selector list is exactly ``selector``."""
    merged: dict[str, str] = {}
    pattern = re.compile(r"([^{}]+)\{([^{}]*)\}")
    for match in pattern.finditer(css):
        head = " ".join(match.group(1).split())
        selectors = [part.strip() for part in head.split(",")]
        if head != selector and selector not in selectors:
            continue
        for decl in match.group(2).split(";"):
            if ":" in decl:
                name, value = decl.split(":", 1)
                merged[name.strip()] = value.strip()
    return merged


def _phone(path: Path) -> str:
    css = _strip_comments(path.read_text(encoding="utf-8"))
    blocks = _media_blocks(css, PHONE_QUERY)
    assert blocks, f"{path.name} has no phone block"
    return "\n".join(blocks)


def _desktop(path: Path) -> str:
    return _top_level(_strip_comments(path.read_text(encoding="utf-8")))


def _order(decls: dict[str, str], default: int = 0) -> int:
    return int(decls.get("order", default))


TOUCH_MIN = "var(--stx-touch-target-min, 44px)"
CONTROLS = '.stx-app-header :is(button, a, [role="button"])'


def _phone_merged(path: Path, selector: str) -> dict[str, str]:
    """Desktop declarations with the phone override applied on top."""
    return {**_decls(_desktop(path), selector), **_decls(_phone(path), selector)}


def test_selector_slot_sorts_after_title_on_desktop():
    # Arrange
    slot = _decls(_desktop(SELECTOR), SLOT)
    # Act
    slot_order = _order(slot)
    # Assert
    assert slot_order > 0, "selector must sort after the title and version"


def test_actions_sort_after_selector_on_desktop():
    # Arrange
    slot = _decls(_desktop(SELECTOR), SLOT)
    actions = _decls(_desktop(HEADER), ACTIONS)
    # Act
    relation = _order(actions) > _order(slot)
    # Assert
    assert relation, "actions must declare a higher order than the selector slot"


def test_selector_slot_pushes_actions_right_on_desktop():
    # Arrange
    slot = _decls(_desktop(SELECTOR), SLOT)
    # Act
    margin = slot.get("margin-right")
    # Assert
    assert margin == "auto"


def test_selector_slot_sorts_after_title_on_phones():
    # Arrange
    slot = _phone_merged(SELECTOR, SLOT)
    # Act
    slot_order = _order(slot)
    # Assert
    assert slot_order > 0, "the phone row keeps [title][selector][actions]"


def test_actions_sort_after_selector_on_phones():
    # Arrange
    slot = _phone_merged(SELECTOR, SLOT)
    actions = _phone_merged(HEADER, ACTIONS)
    # Act
    relation = _order(actions) > _order(slot)
    # Assert
    assert relation, "phone overrides must keep the slot/actions order relation"


def test_phone_header_does_not_wrap():
    # Arrange
    header = _decls(_phone(HEADER), ".stx-app-header")
    # Act
    wrap = header.get("flex-wrap", "nowrap")
    # Assert
    assert wrap == "nowrap", "the phone header must not wrap into stacked rows"


def test_phone_header_height_is_touch_minimum_plus_padding():
    # Arrange
    header = _decls(_phone(HEADER), ".stx-app-header")
    # Act
    min_height = header.get("min-height")
    # Assert
    assert min_height == "52px"  # 44px touch minimum + 2 x 4px padding


def test_phone_selector_slot_has_no_fixed_width():
    # Arrange
    slot = _decls(_phone(SELECTOR), SLOT)
    # Act
    width = slot.get("width")
    # Assert
    assert width is None, "a fixed slot width forces the selector onto its own row"


def test_phone_selector_slot_takes_the_free_space():
    # Arrange
    slot = _decls(_phone(SELECTOR), SLOT)
    # Act
    grow = slot.get("flex", "0").split()[0]
    # Assert
    assert grow == "1", "the selector takes the space between title and actions"


def test_phone_selector_slot_may_shrink_below_its_label():
    # Arrange
    slot = _decls(_phone(SELECTOR), SLOT)
    # Act
    min_width = slot.get("min-width")
    # Assert
    assert min_width == "0"


def test_phone_selector_current_label_can_truncate():
    # Arrange
    css = _phone(SELECTOR)
    # Act
    current = _decls(css, ".stx-app-project-selector__current")
    # Assert
    assert current.get("min-width") == "0"


def test_phone_selector_placeholder_can_truncate():
    # Arrange
    css = _phone(SELECTOR)
    # Act
    placeholder = _decls(css, ".stx-app-project-selector__placeholder")
    # Assert
    assert placeholder.get("min-width") == "0"


def test_phone_title_stays_in_accessibility_tree():
    # Arrange
    css = _phone(HEADER)
    # Act
    title = _decls(css, ".stx-app-header__title")
    # Assert
    assert "display" not in title, "the title stays rendered and accessible"


def test_phone_title_width_is_capped():
    # Arrange
    css = _phone(HEADER)
    # Act
    title = _decls(css, ".stx-app-header__title")
    # Assert
    assert title.get("max-width", "").endswith("%")


def test_phone_version_badge_is_hidden():
    # Arrange
    css = _phone(HEADER)
    # Act
    version = _decls(css, ".stx-app-header__version")
    # Assert
    assert version.get("display") == "none"


def test_phone_controls_keep_touch_minimum_height():
    # Arrange
    css = _phone(HEADER)
    # Act
    controls = _decls(css, CONTROLS)
    # Assert
    assert controls.get("min-height") == TOUCH_MIN


def test_phone_controls_keep_touch_minimum_width():
    # Arrange
    css = _phone(HEADER)
    # Act
    controls = _decls(css, CONTROLS)
    # Assert
    assert controls.get("min-width") == TOUCH_MIN


def test_phone_controls_touch_minimum_is_the_outer_size():
    # Arrange
    css = _phone(HEADER)
    # Act
    controls = _decls(css, CONTROLS)
    # Assert
    assert controls.get("box-sizing") == "border-box"
