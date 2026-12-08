import type { PdfRect, PenPoint } from "./types";

/**
 * Pure page geometry for the PDF viewer: fit widths, canvas backing sizes and
 * the scroll container. Pure where possible, so the unit suite can pin the
 * arithmetic (jsdom has no layout engine).
 */

/**
 * The width a fit-to-width page may occupy: the container's CONTENT box.
 *
 * ``clientWidth`` INCLUDES the horizontal padding (it excludes borders and the
 * scrollbar only), so dividing by it sizes the page to the PADDED width. The
 * page canvas then overflows the content box by exactly the two paddings and
 * the container scrolls sideways.
 *
 * MEASURED BY scitex-writer at 390x844 (chromium, their PR #396/v2.43.3, the
 * first app to render this primitive on a phone): with
 * ``.pdf-viewer-host { padding: 16px }``, fit-width produced a 382px canvas
 * positioned at x=16 — right edge 398 on a 390px viewport, container
 * scrollWidth 414 > clientWidth 382. They worked around it by deleting the
 * horizontal gutter at phone width. Every adopter would have inherited the
 * same bug, so it is fixed HERE, where the geometry is computed, rather than
 * per consumer.
 *
 * Pure on purpose: the arithmetic is the whole defect, and a pure function is
 * the only form in which it has a test that can fail (`clientWidth` is 0 under
 * jsdom, so a DOM-reading version is untestable in the unit suite).
 */
export function contentBoxWidth(
  clientWidth: number,
  paddingLeft: number,
  paddingRight: number,
): number {
  const content = clientWidth - (paddingLeft + paddingRight);
  return content > 0 ? content : 0;
}

/** Device pixel ratios above this add memory, not legibility. */
export const MAX_RENDER_PIXEL_RATIO = 3;
/** Backing-store pixels one page canvas may hold (mobile browsers cap ~16.7M). */
export const MAX_CANVAS_PIXELS = 16_000_000;

/**
 * The page canvas's backing size and the pixel ratio actually used.
 *
 * A canvas whose backing store equals its CSS size is drawn at one device
 * pixel per CSS pixel and then scaled up by the browser on a high-density
 * screen: on a phone (devicePixelRatio 2-3) the PDF text came out blurry.
 * The page is therefore rendered at the device pixel ratio, clamped to
 * ``MAX_RENDER_PIXEL_RATIO`` and to ``MAX_CANVAS_PIXELS`` so a large zoom
 * cannot exceed what a mobile browser will allocate. Pure for the unit suite.
 */
export function canvasBackingSize(
  cssWidth: number,
  cssHeight: number,
  devicePixelRatio: number,
): { width: number; height: number; ratio: number } {
  let ratio = Number.isFinite(devicePixelRatio) && devicePixelRatio > 1
    ? Math.min(devicePixelRatio, MAX_RENDER_PIXEL_RATIO)
    : 1;
  const area = cssWidth * cssHeight;
  if (area > 0 && area * ratio * ratio > MAX_CANVAS_PIXELS) {
    ratio = Math.max(1, Math.sqrt(MAX_CANVAS_PIXELS / area));
  }
  return {
    width: Math.max(1, Math.floor(cssWidth * ratio)),
    height: Math.max(1, Math.floor(cssHeight * ratio)),
    ratio,
  };
}

/**
 * The scale at which a page's TEXT block, not the whole sheet, fills the pane.
 *
 * On a narrow pane a fit-to-width page keeps its print margins, so the text
 * occupies a fraction of a phone screen at an unreadable size. Fitting the
 * horizontal extent of the page's text (``contentLeft``..``contentRight`` in
 * PDF units) plus ``gutter`` CSS px each side gives the largest scale at which
 * every line is still fully visible without sideways scrolling. Returns 0 when
 * there is nothing to fit.
 */
export function contentFitScale(
  paneWidth: number,
  contentLeft: number,
  contentRight: number,
  gutter = 8,
): number {
  const content = contentRight - contentLeft;
  const room = paneWidth - 2 * gutter;
  if (!(content > 0) || !(room > 0)) return 0;
  return room / content;
}

/** The container's content-box width, from the live box model. */
export function containerContentWidth(container: HTMLElement): number {
  const style = getComputedStyle(container);
  return contentBoxWidth(
    container.clientWidth,
    parseFloat(style.paddingLeft) || 0,
    parseFloat(style.paddingRight) || 0,
  );
}

/** The element that scrolls the pages: the container itself, an ancestor, or null (the page). */
export function scrollParent(container: HTMLElement): HTMLElement | null {
  for (let node: HTMLElement | null = container; node; node = node.parentElement) {
    if (/auto|scroll/.test(getComputedStyle(node).overflowY)) return node;
  }
  return null;
}

/** Horizontal extent [left, right] of a page's text items, in PDF units. */
export function textExtent(items: ReadonlyArray<object>): [number, number] {
  let left = Infinity;
  let right = -Infinity;
  for (const item of items as Array<{ str?: string; transform?: number[]; width?: number }>) {
    if (!item.transform || !item.str?.trim()) continue;
    const x = item.transform[4];
    left = Math.min(left, x);
    right = Math.max(right, x + (item.width ?? 0));
  }
  return [left, right];
}

/** Bounding box (PDF space) of a pen stroke on `page`. */
export function penBoundingBox(page: number, pts: PenPoint[]): PdfRect {
  const xs = pts.map((p) => p.x);
  const ys = pts.map((p) => p.y);
  const x = Math.min(...xs);
  const y = Math.min(...ys);
  return { page, x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y };
}
