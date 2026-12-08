/**
 * Scoped zoom: zoom the smallest region the user means, never the page.
 *
 * A zoomable region (a graph, a figure, a PDF page list, a diagram) registers
 * itself with `bindScopedZoom(surface, zoom, signal)`. While the user is
 * working inside that region, the usual zoom gestures zoom only the region:
 *
 * - Ctrl/Cmd + `+` / `=` / `-` / `0`: the innermost registered surface under
 *   the mouse pointer, or the one holding focus when no pointer is known.
 * - Escape while focus is inside a surface: `reset`, consumed only when the
 *   handler did something (return `false` when already at the default zoom,
 *   and Escape falls through to the app, e.g. to close a pane).
 * - Ctrl + wheel (also a trackpad pinch) over a surface.
 * - A two-finger pinch on a touch screen inside a surface. The surface gets
 *   `touch-action: pan-x pan-y`, so one finger still scrolls it and the
 *   browser's own pinch-zoom is off inside it only.
 *
 * Outside every registered surface nothing is intercepted: the browser zooms
 * the page as usual. The handler receives `(action, point, detail)` where
 * `action` is `"in" | "out" | "reset"`, `point` the client position to zoom
 * about (or null), and `detail.source` says which gesture asked. Returning
 * `false` means "not handled": the event is left alone.
 *
 * Framework-neutral; one set of document listeners is shared by every
 * surface of a document and removed when the last surface's signal aborts.
 */

export type ZoomAction = "in" | "out" | "reset";
export type ZoomSource = "keyboard" | "escape" | "wheel" | "pinch";
export interface ZoomPoint {
  x: number;
  y: number;
}
export interface ZoomDetail {
  source: ZoomSource;
}
export interface ScopedZoomOptions {
  /** Preserve the surface's existing wheel, touch and Escape handling. */
  keyboardOnly?: boolean;
}

export type ZoomHandler = (
  action: ZoomAction,
  point: ZoomPoint | null | undefined,
  detail: ZoomDetail,
) => boolean | void;

const ZOOM_KEYS: Record<string, ZoomAction> = { "+": "in", "=": "in", "-": "out", "0": "reset" };
/** Wheel delta (px) that makes one zoom step; trackpads send many small ones. */
const WHEEL_STEP = 50;
/** Finger-distance ratio that makes one pinch step. */
const PINCH_STEP = 1.15;

interface Pinch {
  surface: HTMLElement;
  base: number;
}

interface Binding {
  zoom: ZoomHandler;
  keyboardOnly: boolean;
}

interface Scope {
  handlers: WeakMap<Element, Binding>;
  count: number;
  listeners: AbortController;
}

const scopes = new WeakMap<Document, Scope>();

function distance(a: ZoomPoint, b: ZoomPoint): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

function elementOf(node: Node | null): Element | null {
  return node?.nodeType === 1 ? node as Element : node?.parentElement ?? null;
}

function isEditing(node: Node | null): boolean {
  return Boolean(elementOf(node)?.closest(
    "input, textarea, select, [role='textbox'], [contenteditable]:not([contenteditable='false'])",
  ));
}

function createScope(doc: Document): Scope {
  const listeners = new AbortController();
  const scope: Scope = { handlers: new WeakMap(), count: 0, listeners };
  const options = { capture: true, signal: listeners.signal };
  let pointer: ZoomPoint | null | undefined;
  let wheelTotal = 0;
  let wheelSurface: HTMLElement | null = null;
  const touches = new Map<number, ZoomPoint>();
  let pinch: Pinch | null = null;

  /** The innermost registered surface containing *node*, with its handler. */
  function surfaceOf(node: Node | null): [HTMLElement, Binding] | null {
    for (let el = elementOf(node); el; el = el.parentElement) {
      const handler = scope.handlers.get(el);
      if (handler) return [el as HTMLElement, handler];
    }
    return null;
  }

  function at(point: ZoomPoint | null | undefined) {
    return point ? surfaceOf(doc.elementFromPoint(point.x, point.y)) : null;
  }

  function run(found: [HTMLElement, Binding] | null, action: ZoomAction, point: ZoomPoint | null | undefined,
    source: ZoomSource, event: Event): boolean {
    if (!found) return false;
    if (found[1].zoom(action, point, { source }) === false) return false;
    event.preventDefault();
    return true;
  }

  const track = (event: PointerEvent) => {
    if (event.pointerType === "touch") return;
    pointer = { x: event.clientX, y: event.clientY };
  };
  doc.addEventListener("pointermove", track, options);
  doc.addEventListener("pointerdown", track, options);
  doc.addEventListener("pointerout", (event: PointerEvent) => {
    if (event.relatedTarget === null && event.pointerType !== "touch") pointer = null;
  }, options);

  doc.addEventListener("keydown", (event: KeyboardEvent) => {
    // Tab switches from pointing to keyboard navigation until the mouse moves again.
    if (event.key === "Tab" && !event.ctrlKey && !event.metaKey && !event.altKey) {
      pointer = undefined;
      return;
    }
    if (event.defaultPrevented || event.isComposing || event.altKey ||
        isEditing(event.target as Node) || isEditing(doc.activeElement)) return;
    if (event.key === "Escape" && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
      const found = surfaceOf(doc.activeElement);
      if (found && !found[1].keyboardOnly && run(found, "reset", null, "escape", event)) {
        event.stopPropagation();
      }
      return;
    }
    if (!(event.ctrlKey || event.metaKey)) return;
    const action = ZOOM_KEYS[event.key];
    if (!action) return;
    const pointingAt = pointer ? doc.elementFromPoint(pointer.x, pointer.y) : null;
    if (isEditing(pointingAt)) return;
    const target = pointer ? surfaceOf(pointingAt) : surfaceOf(doc.activeElement);
    run(target, action, pointer ?? null, "keyboard", event);
  }, options);

  doc.addEventListener("wheel", (event: WheelEvent) => {
    if (!event.ctrlKey || event.defaultPrevented) return;
    const point = { x: event.clientX, y: event.clientY };
    const found = surfaceOf(event.target as Node) ?? at(point);
    if (!found || found[1].keyboardOnly) return;
    if (wheelSurface !== found[0]) {
      wheelSurface = found[0];
      wheelTotal = 0;
    }
    // Consume the whole gesture inside the surface so the page never zooms.
    event.preventDefault();
    wheelTotal += event.deltaMode === 0 ? event.deltaY : event.deltaY * 16;
    if (Math.abs(wheelTotal) < WHEEL_STEP) return;
    const action: ZoomAction = wheelTotal < 0 ? "in" : "out";
    wheelTotal = 0;
    found[1].zoom(action, point, { source: "wheel" });
  }, { ...options, passive: false });

  function touchPoints(): ZoomPoint[] {
    return [...touches.values()];
  }
  doc.addEventListener("pointerdown", (event: PointerEvent) => {
    if (event.pointerType !== "touch") return;
    touches.set(event.pointerId, { x: event.clientX, y: event.clientY });
    const points = touchPoints();
    if (points.length !== 2) {
      pinch = null;
      return;
    }
    const [a, b] = points.map((point) => {
      const found = at(point);
      return found && !found[1].keyboardOnly ? found[0] : null;
    });
    pinch = a && a === b ? { surface: a, base: distance(points[0], points[1]) } : null;
  }, options);
  doc.addEventListener("pointermove", (event: PointerEvent) => {
    if (event.pointerType !== "touch" || !touches.has(event.pointerId)) return;
    touches.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (!pinch || !pinch.surface.isConnected) return;
    const handler = scope.handlers.get(pinch.surface);
    const [a, b] = touchPoints();
    if (!handler || !b) return;
    event.preventDefault();
    const now = distance(a, b);
    const ratio = now / (pinch.base || 1);
    if (ratio < PINCH_STEP && ratio > 1 / PINCH_STEP) return;
    pinch.base = now;
    handler.zoom(ratio > 1 ? "in" : "out", { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }, { source: "pinch" });
  }, options);
  const lift = (event: PointerEvent) => {
    if (event.pointerType !== "touch") return;
    touches.delete(event.pointerId);
    if (touches.size < 2) pinch = null;
  };
  doc.addEventListener("pointerup", lift, options);
  doc.addEventListener("pointercancel", lift, options);
  // Browsers that still pinch-zoom despite touch-action (older iOS Safari).
  const blockNativePinch = (event: Event) => {
    const found = surfaceOf(event.target as Node);
    if (pinch || ((event as TouchEvent).touches?.length ?? 0) >= 2 && found && !found[1].keyboardOnly) {
      event.preventDefault();
    }
  };
  doc.addEventListener("touchmove", blockNativePinch, { ...options, passive: false });
  doc.addEventListener("gesturestart", (event) => {
    const found = surfaceOf(event.target as Node);
    if (found && !found[1].keyboardOnly) event.preventDefault();
  }, { ...options, passive: false });
  return scope;
}

/**
 * Route zoom gestures inside *surface* to *zoom* until *signal* aborts.
 * Nested surfaces work: the innermost one under the pointer (or focus) wins.
 */
export function bindScopedZoom(
  surface: HTMLElement,
  zoom: ZoomHandler,
  signal?: AbortSignal,
  { keyboardOnly = false }: ScopedZoomOptions = {},
): void {
  if (!surface || signal?.aborted) return;
  const doc = surface.ownerDocument;
  let scope = scopes.get(doc);
  if (!scope) {
    scope = createScope(doc);
    scopes.set(doc, scope);
  }
  const owned = scope;
  const previousTouchAction = surface.style.touchAction;
  if (owned.handlers.has(surface)) return;
  if (!keyboardOnly) surface.style.touchAction = "pan-x pan-y";
  owned.handlers.set(surface, { zoom, keyboardOnly });
  owned.count += 1;
  signal?.addEventListener("abort", () => {
    owned.handlers.delete(surface);
    if (!keyboardOnly) surface.style.touchAction = previousTouchAction;
    owned.count -= 1;
    if (owned.count === 0) {
      owned.listeners.abort();
      scopes.delete(doc);
    }
  }, { once: true });
}
