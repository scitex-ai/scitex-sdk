/**
 * @scitex/ui/pdf-viewer — L1 neutral PDF viewer (ADR 0001).
 *
 * Framework-neutral vanilla-TS PDF.js renderer + always-on minimal pen UI
 * (Pointer Events → Wacom / iPad / finger), exported as the named subpath
 * `@scitex/ui/pdf-viewer` so it is reachable WITHOUT the app/shell bundle.
 *
 * IMPORTANT — import must stay INERT: no shell import, no DOM work, no
 * side effects at module load. pdfjs-dist is pulled in via a dynamic
 * import inside `load()`, never at module top level, so importing this
 * file from workspace-shell or standalone-app contexts does nothing until
 * `createPdfViewer()` + `load()` run.
 *
 * Pages render LAZILY: every page gets a box sized from its viewport at once
 * (`onPageLayout`), but its raster and text/link layers are drawn only while
 * the box is within half a viewport of the visible area — nearest first, one
 * at a time, once a fling has come to rest — and released when it scrolls
 * away (`onPageRender` fires per render). Rendering all pages and all text
 * layers up front cost a 16-page paper ~10 s of main-thread work on a laptop
 * and a minute on a phone. A zoom resizes the boxes in place, so the scroll
 * position survives it. `eager: true` renders every page (print / export).
 *
 * Controlled overlay: L1 EMITS pen/region events; the consumer owns the
 * feed and echoes committed marks back via `setMarks`. L1 never
 * auto-creates a mark.
 */

import type {
  Mark,
  PdfCoords,
  PdfPageSurface,
  PdfPalette,
  PdfSource,
  PdfTool,
  PdfViewerApi,
  PdfViewerHooks,
  PdfViewerOptions,
  PdfViewport,
  PenPoint,
} from "./types";
import {
  canvasBackingSize,
  containerContentWidth,
  contentFitScale,
  penBoundingBox,
  scrollParent,
  textExtent,
} from "./geometry";
import { drawMark, drawStroke, resolveColor } from "./marks-draw";
import { cancelled, NearPages } from "./near-pages";
import { localPoint, pointerToPdf } from "./pen-input";

export * from "./types";
export {
  canvasBackingSize,
  contentBoxWidth,
  contentFitScale,
  MAX_CANVAS_PIXELS,
  MAX_RENDER_PIXEL_RATIO,
} from "./geometry";

/** Construct an L1 viewer bound to `options.container`. */
export function createPdfViewer(options: PdfViewerOptions): PdfViewerApi {
  return new PdfViewer(options);
}

// Type-only imports stay inert; PDF.js runtime is loaded only by load().
import type { PDFDocumentProxy, PDFPageProxy, PageViewport, RenderTask } from "pdfjs-dist";
import { renderPageLayers } from "./page-layers";

/** Pages within this many viewports of the visible area are rendered. */
const RENDER_MARGIN = 0.5;

interface PageView {
  pageNum: number;
  proxy: PDFPageProxy;
  viewport: PageViewport;
  wrap: HTMLElement;
  /** Raster and pen overlay; null while the page is not rendered. */
  page: HTMLCanvasElement | null;
  overlay: HTMLCanvasElement | null;
  /** Scale of the raster on screen; null when not rendered. */
  renderedScale: number | null;
  task: RenderTask | null;
  cleanup: (() => void) | null;
}

interface DrawState {
  view: PageView;
  tool: PdfTool;
  points: PenPoint[]; // PDF-space
}

function applyPalette(el: HTMLElement, palette: PdfPalette): void {
  for (const [key, value] of Object.entries(palette)) {
    el.style.setProperty(`--stx-verdict-${key}`, value);
  }
}

class PdfViewer implements PdfViewerApi {
  private readonly container: HTMLElement;
  private readonly hooks: PdfViewerHooks;
  private scale: number;
  private readonly workerSrc?: string;
  private readonly runtime?: typeof import("pdfjs-dist");
  private readonly textLayer: boolean;
  private readonly linkLayer: boolean;
  private readonly eager: boolean;
  private marks: Mark[] = [];
  private tool: PdfTool;
  private views: PageView[] = [];
  private draw: DrawState | null = null;
  private destroyed = false;
  private loadEpoch = 0;
  private doc: PDFDocumentProxy | null = null;
  private loadedRuntime?: typeof import("pdfjs-dist");
  private interactive = true;
  private nearPages: NearPages | null = null;
  private pumping: Promise<void> | null = null;

  constructor(options: PdfViewerOptions) {
    this.container = options.container;
    this.hooks = options.hooks ?? {};
    this.tool = options.tool ?? "highlight";
    this.scale = options.scale ?? 1.5;
    this.workerSrc = options.workerSrc;
    this.runtime = options.pdfjs;
    this.textLayer = options.textLayer ?? false;
    this.linkLayer = options.linkLayer ?? false;
    this.eager = options.eager ?? false;
    if (options.palette) applyPalette(this.container, options.palette);
    if (options.src !== undefined) void this.load(options.src);
  }

  async load(src: PdfSource): Promise<void> {
    const epoch = ++this.loadEpoch;
    const pdfjs = this.runtime ?? await import("pdfjs-dist");
    this.loadedRuntime = pdfjs;
    if (!pdfjs.GlobalWorkerOptions.workerSrc) {
      pdfjs.GlobalWorkerOptions.workerSrc =
        this.workerSrc ??
        new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).href;
    }

    const params =
      typeof src === "string" || src instanceof URL
        ? { url: src.toString() }
        : { data: src };
    const doc = await pdfjs.getDocument(params).promise;
    const proxies = this.destroyed || epoch !== this.loadEpoch ? null : await Promise.all(
      Array.from({ length: doc.numPages }, (_, index) => doc.getPage(index + 1)),
    );
    if (!proxies || this.destroyed || epoch !== this.loadEpoch) {
      await doc.destroy();
      return;
    }
    const previous = this.doc;
    this.teardownViews();
    this.doc = doc;
    if (previous) void previous.destroy();
    this.layout(proxies);
    await this.pump();
  }

  /** One box per page, sized at the current scale; rasters follow the reader. */
  private layout(proxies: PDFPageProxy[]): void {
    this.container.replaceChildren();
    this.views = proxies.map((proxy, index) => {
      const viewport = proxy.getViewport({ scale: this.scale });
      const wrap = document.createElement("div");
      wrap.className = "stx-pdf-page";
      wrap.style.position = "relative";
      wrap.style.margin = "0 auto";
      this.container.append(wrap);
      return {
        pageNum: index + 1, proxy, viewport, wrap,
        page: null, overlay: null, renderedScale: null, task: null, cleanup: null,
      };
    });
    this.sizeViews();
    this.nearPages = new NearPages(scrollParent(this.container), RENDER_MARGIN, () => {
      if (!this.eager) {
        for (const view of this.views) {
          if (view.renderedScale !== null && !this.nearPages?.near.has(view.pageNum)) this.release(view);
        }
      }
      void this.pump();
    });
    this.nearPages.watch(this.views.map((view) => view.wrap));
  }

  /** Size every box for the current scale and report its layout. */
  private sizeViews(): void {
    for (const view of this.views) {
      view.viewport = view.proxy.getViewport({ scale: this.scale });
      view.wrap.style.width = `${view.viewport.width}px`;
      view.wrap.style.height = `${view.viewport.height}px`;
      this.hooks.onPageLayout?.(view.pageNum, this.viewportInfo(view), this.surface(view));
    }
  }

  private viewportInfo(view: PageView): PdfViewport {
    return { width: view.viewport.width, height: view.viewport.height, scale: this.scale };
  }

  private surface(view: PageView): PdfPageSurface {
    const viewport = view.viewport;
    return {
      element: view.wrap,
      pdfToViewportPoint: (x, y) => viewport.convertToViewportPoint(x, y),
      pdfToViewportRect: (rect) => viewport.convertToViewportRectangle(rect),
      viewportToPdfPoint: (x, y) => viewport.convertToPdfPoint(x, y),
    };
  }

  /** Render the pages that need it, nearest first, one at a time. */
  private pump(): Promise<void> {
    if (this.pumping) return this.pumping;
    this.pumping = (async () => {
      while (!this.destroyed) {
        if (!this.eager) await this.nearPages?.rest();
        const view = this.nextView();
        if (!view) break;
        await this.renderPage(view).catch((error: unknown) => {
          if ((error as { name?: string })?.name !== "RenderingCancelledException") {
            console.warn(`[pdf-viewer] page ${view.pageNum} failed to render`, error);
            this.release(view);
            view.renderedScale = this.scale; // do not retry this scale in a loop
          }
        });
      }
    })().finally(() => { this.pumping = null; });
    return this.pumping;
  }

  private nextView(): PageView | undefined {
    const near = this.nearPages?.near;
    const pending = this.views.filter((view) =>
      view.renderedScale !== this.scale && (this.eager || near?.has(view.pageNum)));
    if (pending.length < 2 || this.eager) return pending[0];
    return pending.sort((a, b) =>
      this.nearPages!.distance(a.wrap) - this.nearPages!.distance(b.wrap))[0];
  }

  private async renderPage(view: PageView): Promise<void> {
    const scale = this.scale;
    const viewport = view.viewport;
    const canvas = document.createElement("canvas");
    // Rendered at the device pixel ratio, displayed at the box's CSS size.
    const backing = canvasBackingSize(viewport.width, viewport.height,
      typeof window === "undefined" ? 1 : window.devicePixelRatio);
    canvas.width = backing.width;
    canvas.height = backing.height;
    Object.assign(canvas.style, { display: "block", width: "100%", height: "100%" });
    const ctx = canvas.getContext("2d");
    if (ctx) {
      view.task = view.proxy.render({
        canvasContext: ctx,
        viewport,
        transform: backing.ratio !== 1 ? [backing.ratio, 0, 0, backing.ratio, 0, 0] : undefined,
      });
      this.nearPages?.holdDuringScroll(view.task);
      try {
        await view.task.promise;
      } finally {
        view.task = null;
      }
    }
    if (!this.current(view, scale)) return;
    view.cleanup?.();
    view.cleanup = null;
    view.page?.remove();
    view.page = canvas;
    view.wrap.prepend(canvas);
    this.ensureOverlay(view);
    if (this.textLayer || this.linkLayer) {
      const cleanup = await renderPageLayers({
        page: view.proxy, doc: this.doc!, viewport, element: view.wrap,
        TextLayer: this.loadedRuntime!.TextLayer,
        text: this.textLayer, links: this.linkLayer,
        navigate: (target) => this.scrollToPage(target),
        pause: async () => {
          await this.nearPages?.slice();
          if (!this.current(view, scale)) throw cancelled();
        },
      });
      if (!this.current(view, scale)) { cleanup(); return; }
      view.cleanup = cleanup;
    }
    view.renderedScale = scale;
    this.hooks.onPageRender?.(view.pageNum, this.viewportInfo(view), this.surface(view));
    this.repaintView(view);
  }

  /** Still worth showing: same document, same scale, and still wanted. */
  private current(view: PageView, scale: number): boolean {
    return !this.destroyed && this.views[view.pageNum - 1] === view && this.scale === scale
      && (this.eager || Boolean(this.nearPages?.near.has(view.pageNum)));
  }

  /** The pen overlay (a page-sized canvas) exists only once pen input or a mark on the page needs it. */
  private ensureOverlay(view: PageView): void {
    if (!view.page || (!view.overlay && !this.interactive && !this.marks.some((mark) => mark.page === view.pageNum))) return;
    const overlay = view.overlay ?? document.createElement("canvas");
    overlay.width = view.viewport.width;
    overlay.height = view.viewport.height;
    if (!view.overlay) {
      Object.assign(overlay.style, {
        position: "absolute", zIndex: "3", inset: "0", width: "100%", height: "100%",
        touchAction: "none", // let Pointer Events own gestures
      });
      view.overlay = overlay;
      view.wrap.append(overlay);
      this.bindPointer(view);
    }
    // In non-interactive (Read/Review) mode the overlay must not capture
    // pointer events, so scroll / text-selection reach the page beneath.
    overlay.style.pointerEvents = this.interactive ? "auto" : "none";
  }

  /** Drop a page's raster and layers (or its render in flight). */
  private release(view: PageView): void {
    view.task?.cancel();
    view.cleanup?.();
    view.cleanup = null;
    view.page?.remove();
    view.overlay?.remove();
    view.page = view.overlay = null;
    view.renderedScale = null;
    if (this.draw?.view === view) this.draw = null;
    try { view.proxy.cleanup(); } catch { /* a render is still finishing */ }
  }

  getScale(): number {
    return this.scale;
  }

  async setScale(scale: number): Promise<void> {
    if (scale <= 0 || !this.doc) return;
    // The boxes resize in place; keep the reading position as a height ratio.
    const scroller = scrollParent(this.container) ?? document.scrollingElement as HTMLElement | null;
    const ratio = scroller && scroller.scrollHeight > 0 ? scroller.scrollTop / scroller.scrollHeight : 0;
    this.scale = scale;
    this.sizeViews();
    if (scroller) scroller.scrollTop = ratio * scroller.scrollHeight;
    this.nearPages?.watch(this.views.map((view) => view.wrap));
    await this.pump();
  }

  async fitWidth(): Promise<void> {
    const view = this.views[0];
    if (!view) return;
    const baseWidth = view.viewport.width / this.scale; // unscaled page width
    // The CONTENT box, never clientWidth: clientWidth includes the horizontal
    // padding, and sizing to it overflows the container by 2x padding.
    const target = containerContentWidth(this.container) / baseWidth;
    if (target > 0 && Number.isFinite(target)) await this.setScale(target);
  }

  async fitContentWidth(): Promise<void> {
    const doc = this.doc;
    if (!doc || !this.views[0]) return;
    const page = this.views[0].proxy;
    const [left, right] = textExtent((await page.getTextContent()).items);
    const [viewLeft, , viewRight] = page.view;
    if (!Number.isFinite(left) || right - left > (viewRight - viewLeft) * 0.95) {
      await this.fitWidth(); // no text, or text already spans the sheet
      return;
    }
    const target = contentFitScale(containerContentWidth(this.container), left - viewLeft, right - viewLeft);
    if (!(target > 0) || !Number.isFinite(target)) return;
    await this.setScale(target);
    // The text block, not the sheet's left margin, starts at the pane's edge.
    const wrap = this.views[0]?.wrap;
    if (!wrap) return;
    const sheetLeft = wrap.getBoundingClientRect().left
      - this.container.getBoundingClientRect().left + this.container.scrollLeft;
    this.container.scrollLeft = Math.max(0, sheetLeft + (left - viewLeft) * target - 8);
  }

  scrollToPage(page: number): void {
    this.views[page - 1]?.wrap.scrollIntoView({ block: "start" });
  }

  // ---- coordinate helpers -------------------------------------------------

  getCoords(clientX: number, clientY: number): PdfCoords | null {
    const view = this.views.find((candidate) => {
      const rect = candidate.wrap.getBoundingClientRect();
      return clientX >= rect.left && clientX <= rect.right && clientY >= rect.top && clientY <= rect.bottom;
    });
    if (!view) return null;
    const { cx, cy } = localPoint(view, clientX, clientY);
    const [pdfX, pdfY] = view.viewport.convertToPdfPoint(cx, cy);
    return { page: view.pageNum, pdfX, pdfY };
  }

  // ---- pen input ----------------------------------------------------------

  private bindPointer(view: PageView): void {
    const overlay = view.overlay!;
    overlay.addEventListener("pointerdown", (e) => this.onDown(view, e));
    overlay.addEventListener("pointermove", (e) => this.onMove(view, e));
    overlay.addEventListener("pointerup", () => this.onUp(view));
    overlay.addEventListener("pointercancel", () => (this.draw = null));
  }

  private onDown(view: PageView, e: PointerEvent): void {
    if (!this.interactive) return;
    view.overlay?.setPointerCapture(e.pointerId);
    this.draw = { view, tool: this.tool, points: [pointerToPdf(view, e)] };
  }

  private onMove(view: PageView, e: PointerEvent): void {
    if (!this.draw || this.draw.view !== view) return;
    const pt = pointerToPdf(view, e);
    if (this.draw.tool === "freehand") this.draw.points.push(pt);
    else this.draw.points[1] = pt; // shape tools: [start, current]
    this.repaintView(view);
  }

  private onUp(view: PageView): void {
    if (!this.draw || this.draw.view !== view) return;
    const { tool, points } = this.draw;
    this.draw = null;
    if (points.length >= 2) {
      this.hooks.onPenInput?.({ page: view.pageNum, tool, path: points });
      if (tool === "rect") this.hooks.onRegionSelect?.(penBoundingBox(view.pageNum, points));
    }
    this.repaintView(view);
  }

  // ---- overlay rendering --------------------------------------------------

  setTool(tool: PdfTool): void {
    this.tool = tool;
  }

  setInteractive(enabled: boolean): void {
    this.interactive = enabled;
    if (!enabled) this.draw = null; // cancel any in-progress stroke
    for (const view of this.views) {
      if (view.overlay) view.overlay.style.pointerEvents = enabled ? "auto" : "none";
      else this.ensureOverlay(view);
    }
    this.repaint(); // marks keep rendering; only the live pen preview clears
  }

  setMarks(marks: Mark[]): void {
    this.marks = marks.map((m) => ({ ...m }));
    this.hooks.onMarksChange?.(this.getMarks());
    for (const view of this.views) if (!view.overlay) this.ensureOverlay(view);
    this.repaint();
  }

  getMarks(): Mark[] {
    return this.marks.map((m) => ({ ...m }));
  }

  setPalette(palette: PdfPalette): void {
    applyPalette(this.container, palette);
  }

  private repaint(): void {
    for (const view of this.views) this.repaintView(view);
  }

  private repaintView(view: PageView): void {
    const ctx = view.overlay?.getContext("2d");
    if (!ctx || !view.overlay) return;
    ctx.clearRect(0, 0, view.overlay.width, view.overlay.height);
    const toViewport = (p: PenPoint) =>
      view.viewport.convertToViewportPoint(p.x, p.y) as [number, number];
    for (const mark of this.marks) {
      if (mark.page === view.pageNum) drawMark(ctx, toViewport, mark, resolveColor(this.container, mark.color));
    }
    if (this.draw && this.draw.view === view) {
      drawStroke(ctx, toViewport, this.draw.tool, this.draw.points, resolveColor(this.container, undefined));
    }
  }

  private teardownViews(): void {
    this.nearPages?.disconnect();
    this.nearPages = null;
    for (const view of this.views) this.release(view);
    this.views = [];
    this.draw = null;
  }

  destroy(): void {
    this.destroyed = true;
    this.loadEpoch++;
    this.teardownViews();
    if (this.doc) void this.doc.destroy();
    this.doc = null;
    this.marks = [];
    this.container.replaceChildren();
  }
}
