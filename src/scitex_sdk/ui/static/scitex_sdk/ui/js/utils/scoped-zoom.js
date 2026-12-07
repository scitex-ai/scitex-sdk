/* AUTO-GENERATED from ts/utils/scoped-zoom.ts via esbuild — do not edit by hand. Rebuild: npm run build:ui -- --only js/utils/scoped-zoom.js */

// ts/utils/scoped-zoom.ts
var ZOOM_KEYS = { "+": "in", "=": "in", "-": "out", "0": "reset" };
var WHEEL_STEP = 50;
var PINCH_STEP = 1.15;
var scopes = /* @__PURE__ */ new WeakMap();
function distance(a, b) {
  return Math.hypot(a.x - b.x, a.y - b.y);
}
function createScope(doc) {
  const listeners = new AbortController();
  const scope = { handlers: /* @__PURE__ */ new WeakMap(), count: 0, listeners };
  const options = { capture: true, signal: listeners.signal };
  let pointer;
  let wheelTotal = 0;
  const touches = /* @__PURE__ */ new Map();
  let pinch = null;
  function surfaceOf(node) {
    for (let el = node instanceof Element ? node : node?.parentElement ?? null; el; el = el.parentElement) {
      const handler = scope.handlers.get(el);
      if (handler) return [el, handler];
    }
    return null;
  }
  function at(point) {
    return point ? surfaceOf(doc.elementFromPoint(point.x, point.y)) : null;
  }
  function run(found, action, point, source, event) {
    if (!found) return false;
    if (found[1](action, point, { source }) === false) return false;
    event.preventDefault();
    return true;
  }
  const track = (event) => {
    if (event.pointerType === "touch") return;
    pointer = { x: event.clientX, y: event.clientY };
  };
  doc.addEventListener("pointermove", track, options);
  doc.addEventListener("pointerdown", track, options);
  doc.addEventListener("pointerout", (event) => {
    if (event.relatedTarget === null && event.pointerType !== "touch") pointer = null;
  }, options);
  doc.addEventListener("keydown", (event) => {
    if (event.defaultPrevented || event.isComposing || event.altKey) return;
    if (event.key === "Escape" && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
      const found = surfaceOf(doc.activeElement);
      if (run(found, "reset", null, "escape", event)) event.stopPropagation();
      return;
    }
    if (!(event.ctrlKey || event.metaKey)) return;
    const action = ZOOM_KEYS[event.key];
    if (!action) return;
    const under = at(pointer);
    run(under ?? surfaceOf(doc.activeElement), action, under ? pointer : null, "keyboard", event);
  }, options);
  doc.addEventListener("wheel", (event) => {
    if (!event.ctrlKey || event.defaultPrevented) return;
    const point = { x: event.clientX, y: event.clientY };
    const found = surfaceOf(event.target) ?? at(point);
    if (!found) return;
    event.preventDefault();
    wheelTotal += event.deltaMode === 0 ? event.deltaY : event.deltaY * 16;
    if (Math.abs(wheelTotal) < WHEEL_STEP) return;
    const action = wheelTotal < 0 ? "in" : "out";
    wheelTotal = 0;
    found[1](action, point, { source: "wheel" });
  }, { ...options, passive: false });
  function touchPoints() {
    return [...touches.values()];
  }
  doc.addEventListener("pointerdown", (event) => {
    if (event.pointerType !== "touch") return;
    touches.set(event.pointerId, { x: event.clientX, y: event.clientY });
    const points = touchPoints();
    if (points.length !== 2) {
      pinch = null;
      return;
    }
    const [a, b] = points.map((point) => at(point)?.[0] ?? null);
    pinch = a && a === b ? { surface: a, base: distance(points[0], points[1]) } : null;
  }, options);
  doc.addEventListener("pointermove", (event) => {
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
    handler(ratio > 1 ? "in" : "out", { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }, { source: "pinch" });
  }, options);
  const lift = (event) => {
    if (event.pointerType !== "touch") return;
    touches.delete(event.pointerId);
    if (touches.size < 2) pinch = null;
  };
  doc.addEventListener("pointerup", lift, options);
  doc.addEventListener("pointercancel", lift, options);
  const blockNativePinch = (event) => {
    if (pinch || (event.touches?.length ?? 0) >= 2 && surfaceOf(event.target)) {
      event.preventDefault();
    }
  };
  doc.addEventListener("touchmove", blockNativePinch, { ...options, passive: false });
  doc.addEventListener("gesturestart", (event) => {
    if (surfaceOf(event.target)) event.preventDefault();
  }, { ...options, passive: false });
  return scope;
}
function bindScopedZoom(surface, zoom, signal) {
  if (!surface || signal?.aborted) return;
  const doc = surface.ownerDocument;
  let scope = scopes.get(doc);
  if (!scope) {
    scope = createScope(doc);
    scopes.set(doc, scope);
  }
  const owned = scope;
  const previousTouchAction = surface.style.touchAction;
  surface.style.touchAction = "pan-x pan-y";
  owned.handlers.set(surface, zoom);
  owned.count += 1;
  signal?.addEventListener("abort", () => {
    owned.handlers.delete(surface);
    surface.style.touchAction = previousTouchAction;
    owned.count -= 1;
    if (owned.count === 0) {
      owned.listeners.abort();
      scopes.delete(doc);
    }
  }, { once: true });
}
export {
  bindScopedZoom
};
