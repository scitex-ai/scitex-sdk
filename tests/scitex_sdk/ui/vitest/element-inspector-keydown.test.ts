/** The element inspector ignores a keydown event that carries no `key`.
 *
 * Browsers dispatch such events (password-manager autofill on a sign-in
 * form, synthetic events from page scripts). The inspector's shortcut
 * handler called `e.key.toLowerCase()` on them and threw on every page
 * load ("Something on this page failed to load"). The event is now ignored.
 */

import { describe, expect, it } from "vitest";

import "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/utils/element-inspector";

describe("element inspector keydown", () => {
  it("does not throw on a keydown event without a key", () => {
    // Arrange
    const errors: unknown[] = [];
    const onError = (ev: ErrorEvent) => errors.push(ev.error ?? ev.message);
    window.addEventListener("error", onError);
    // Act
    document.dispatchEvent(new Event("keydown", { bubbles: true }));
    window.removeEventListener("error", onError);
    // Assert
    expect(errors).toEqual([]);
  });

  it("still handles a real key", () => {
    // Arrange
    const errors: unknown[] = [];
    const onError = (ev: ErrorEvent) => errors.push(ev.error ?? ev.message);
    window.addEventListener("error", onError);
    // Act
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "a", bubbles: true }));
    window.removeEventListener("error", onError);
    // Assert
    expect(errors).toEqual([]);
  });
});
