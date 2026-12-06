/** Drawing of overlay marks and live pen strokes onto a page's overlay canvas. */

import type { Mark, PdfTool, PenPoint } from "./types";

/** PDF-space point → overlay canvas point. */
export type ToViewport = (p: PenPoint) => [number, number];

/** Resolve a literal colour or a `var(--name)` reference against `host`. */
export function resolveColor(host: HTMLElement, color: string | undefined): string {
  const fallback = "#d32f2f";
  if (!color) return fallback;
  const m = color.match(/^var\((--[\w-]+)\)$/);
  if (!m) return color;
  const resolved = getComputedStyle(host).getPropertyValue(m[1]).trim();
  return resolved || fallback;
}

export function drawMark(
  ctx: CanvasRenderingContext2D,
  toViewport: ToViewport,
  mark: Mark,
  color: string,
): void {
  const pts: PenPoint[] =
    mark.path ??
    (mark.rect
      ? [
          { x: mark.rect.x, y: mark.rect.y },
          { x: mark.rect.x + mark.rect.w, y: mark.rect.y + mark.rect.h },
        ]
      : []);
  if (pts.length) drawStroke(ctx, toViewport, mark.tool, pts, color);
}

export function drawStroke(
  ctx: CanvasRenderingContext2D,
  toViewport: ToViewport,
  tool: PdfTool,
  pts: PenPoint[],
  color: string,
): void {
  ctx.save();
  ctx.strokeStyle = color;
  ctx.fillStyle = color;
  ctx.lineWidth = 2;
  ctx.lineJoin = "round";
  ctx.lineCap = "round";

  if (tool === "freehand") {
    ctx.beginPath();
    pts.forEach((p, i) => {
      const [x, y] = toViewport(p);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
  } else if (pts.length >= 2) {
    const [x0, y0] = toViewport(pts[0]);
    const [x1, y1] = toViewport(pts[pts.length - 1]);
    const w = x1 - x0;
    const h = y1 - y0;
    if (tool === "highlight") {
      ctx.globalAlpha = 0.3;
      ctx.fillRect(x0, y0, w, h);
    } else if (tool === "rect") {
      ctx.strokeRect(x0, y0, w, h);
    } else if (tool === "circle") {
      ctx.beginPath();
      ctx.ellipse(x0 + w / 2, y0 + h / 2, Math.abs(w / 2), Math.abs(h / 2), 0, 0, 2 * Math.PI);
      ctx.stroke();
    } else if (tool === "arrow") {
      drawArrow(ctx, x0, y0, x1, y1);
    }
  }
  ctx.restore();
}

function drawArrow(
  ctx: CanvasRenderingContext2D,
  x0: number,
  y0: number,
  x1: number,
  y1: number,
): void {
  const head = 10;
  const angle = Math.atan2(y1 - y0, x1 - x0);
  ctx.beginPath();
  ctx.moveTo(x0, y0);
  ctx.lineTo(x1, y1);
  ctx.lineTo(x1 - head * Math.cos(angle - Math.PI / 6), y1 - head * Math.sin(angle - Math.PI / 6));
  ctx.moveTo(x1, y1);
  ctx.lineTo(x1 - head * Math.cos(angle + Math.PI / 6), y1 - head * Math.sin(angle + Math.PI / 6));
  ctx.stroke();
}
