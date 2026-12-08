# Scoped zoom

Rule: when the user wants to zoom, zoom the smallest region they mean, never
the whole page. A zoomable region (a graph, a figure, a PDF page list, a
diagram) registers itself; while the user works inside it, the usual zoom
gestures zoom only that region. Outside every registered region nothing is
intercepted and the browser zooms the page as usual.

```js
// Django-mounted app (shipped ES module):
import { bindScopedZoom } from "/static/scitex_sdk/ui/js/utils/scoped-zoom.js";
// npm / bundler:
import { bindScopedZoom } from "@scitex/sdk/ui/scoped-zoom";

const controller = new AbortController();
bindScopedZoom(graphViewport, (action, point, detail) => {
  // action: "in" | "out" | "reset"; point: {x, y} client position or null
  // detail.source: "keyboard" | "escape" | "wheel" | "pinch"
  if (action === "reset" && zoom === 1) return false; // nothing to reset
  setZoom(action === "reset" ? 1 : zoom * (action === "in" ? 1.25 : 0.8), point);
}, controller.signal);
// controller.abort() unregisters the region.
```

Gestures routed to the innermost registered region:

| Gesture | Region |
| --- | --- |
| Ctrl/Cmd + `+` `=` `-` `0` | the one under the mouse pointer, or the one holding focus if no pointer is known |
| Escape | the one holding focus: `reset` |
| Ctrl + wheel, trackpad pinch | the one under the pointer (wheel deltas are pooled into steps) |
| two-finger touch pinch | the one both fingers are in (one `in`/`out` per 15 % change in finger distance) |

Accessibility and safety:

- An event is consumed (`preventDefault`) only when a region's handler handled
  it. Return `false` from the handler to leave the event alone; do so for an
  Escape at the default zoom, so Escape still reaches the app (for example to
  close a pane).
- The region gets `touch-action: pan-x pan-y` while registered: one finger
  still scrolls it, and the browser's own pinch-zoom is off inside it only.
  The previous value is restored on abort.
- Nested regions work: the innermost wins. An unregistered region under a
  known pointer keeps browser zoom, even when an old registration holds focus.
- Editable controls keep their keyboard shortcuts.
- Pass `{ keyboardOnly: true }` as the fourth argument when the surface
  already implements wheel, touch and Escape. The binding leaves these
  gestures and the surface's touch styling in the app's control.
- One set of document listeners serves every region of a document; it is
  removed when the last region's signal aborts.

`ts/utils/context-zoom.ts` is the older, persisted font-size/CSS-zoom zone
registry used by workspace shells; `scoped-zoom` is the low-level router for a
region that zooms itself (its own scale, scroll and zoom point).

Tests: `tests/browser/scoped-zoom.spec.ts` (`npm run test:headers`).
