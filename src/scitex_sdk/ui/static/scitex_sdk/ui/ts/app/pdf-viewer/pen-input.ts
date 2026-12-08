/** Pointer (client) coordinates to a page box's viewport and PDF coordinates. */
import type { PageViewport } from "pdfjs-dist";
import type { PenPoint } from "./types";

interface PageBox {
  wrap: HTMLElement;
  viewport: PageViewport;
}

/** Client point -> viewport pixels of `box`, whatever CSS scaling the box has. */
export function localPoint(box: PageBox, clientX: number, clientY: number): { cx: number; cy: number } {
  const rect = box.wrap.getBoundingClientRect();
  return {
    cx: ((clientX - rect.left) / rect.width) * box.viewport.width,
    cy: ((clientY - rect.top) / rect.height) * box.viewport.height,
  };
}

/** A pointer event as a PDF-space pen point (with stylus pressure when reported). */
export function pointerToPdf(box: PageBox, e: PointerEvent): PenPoint {
  const { cx, cy } = localPoint(box, e.clientX, e.clientY);
  const [x, y] = box.viewport.convertToPdfPoint(cx, cy);
  return e.pressure ? { x, y, pressure: e.pressure } : { x, y };
}
