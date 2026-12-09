/* AUTO-GENERATED from ts/app/pdf-viewer/index.ts via esbuild — do not edit by hand. Rebuild: npm run build:ui -- --only js/app/pdf-viewer.js */

// ts/app/pdf-viewer/geometry.ts
function contentBoxWidth(clientWidth, paddingLeft, paddingRight) {
  const content = clientWidth - (paddingLeft + paddingRight);
  return content > 0 ? content : 0;
}
var MAX_RENDER_PIXEL_RATIO = 3;
var MAX_CANVAS_PIXELS = 16e6;
function canvasBackingSize(cssWidth, cssHeight, devicePixelRatio) {
  let ratio = Number.isFinite(devicePixelRatio) && devicePixelRatio > 1 ? Math.min(devicePixelRatio, MAX_RENDER_PIXEL_RATIO) : 1;
  const area = cssWidth * cssHeight;
  if (area > 0 && area * ratio * ratio > MAX_CANVAS_PIXELS) {
    ratio = Math.max(1, Math.sqrt(MAX_CANVAS_PIXELS / area));
  }
  return {
    width: Math.max(1, Math.floor(cssWidth * ratio)),
    height: Math.max(1, Math.floor(cssHeight * ratio)),
    ratio
  };
}
function contentFitScale(paneWidth, contentLeft, contentRight, gutter = 8) {
  const content = contentRight - contentLeft;
  const room = paneWidth - 2 * gutter;
  if (!(content > 0) || !(room > 0)) return 0;
  return room / content;
}
function containerContentWidth(container) {
  const style = getComputedStyle(container);
  return contentBoxWidth(
    container.clientWidth,
    parseFloat(style.paddingLeft) || 0,
    parseFloat(style.paddingRight) || 0
  );
}
function scrollParent(container) {
  for (let node = container; node; node = node.parentElement) {
    if (/auto|scroll/.test(getComputedStyle(node).overflowY)) return node;
  }
  return null;
}
function textExtent(items) {
  let left = Infinity;
  let right = -Infinity;
  for (const item of items) {
    if (!item.transform || !item.str?.trim()) continue;
    const x = item.transform[4];
    left = Math.min(left, x);
    right = Math.max(right, x + (item.width ?? 0));
  }
  return [left, right];
}
function penBoundingBox(page, pts) {
  const xs = pts.map((p) => p.x);
  const ys = pts.map((p) => p.y);
  const x = Math.min(...xs);
  const y = Math.min(...ys);
  return { page, x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y };
}

// ts/app/pdf-viewer/marks-draw.ts
function resolveColor(host, color) {
  const fallback = "#d32f2f";
  if (!color) return fallback;
  const m = color.match(/^var\((--[\w-]+)\)$/);
  if (!m) return color;
  const resolved = getComputedStyle(host).getPropertyValue(m[1]).trim();
  return resolved || fallback;
}
function drawMark(ctx, toViewport, mark, color) {
  const pts = mark.path ?? (mark.rect ? [
    { x: mark.rect.x, y: mark.rect.y },
    { x: mark.rect.x + mark.rect.w, y: mark.rect.y + mark.rect.h }
  ] : []);
  if (pts.length) drawStroke(ctx, toViewport, mark.tool, pts, color);
}
function drawStroke(ctx, toViewport, tool, pts, color) {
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
function drawArrow(ctx, x0, y0, x1, y1) {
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

// ts/app/pdf-viewer/near-pages.ts
function cancelled() {
  const error = new Error("page no longer wanted");
  error.name = "RenderingCancelledException";
  return error;
}
var NearPages = class {
  constructor(root, margin, onChange) {
    this.root = root;
    this.margin = margin;
    this.onChange = onChange;
    (root ?? window).addEventListener(
      "scroll",
      () => {
        this.lastScroll = performance.now();
      },
      { passive: true, signal: this.listeners.signal }
    );
  }
  near = /* @__PURE__ */ new Set();
  observer = null;
  listeners = new AbortController();
  lastScroll = -Infinity;
  /** Watch `boxes` (1-based page order); seeds `near` from the current layout. */
  watch(boxes) {
    this.observer?.disconnect();
    this.near.clear();
    const view = this.root?.getBoundingClientRect() ?? { top: 0, bottom: innerHeight };
    const reach = (view.bottom - view.top) * this.margin;
    boxes.forEach((box, index) => {
      const rect = box.getBoundingClientRect();
      if (rect.bottom >= view.top - reach && rect.top <= view.bottom + reach) this.near.add(index + 1);
    });
    const pages = new Map(boxes.map((box, index) => [box, index + 1]));
    this.observer = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        const page = pages.get(entry.target);
        if (page === void 0) continue;
        if (entry.isIntersecting) this.near.add(page);
        else this.near.delete(page);
      }
      this.onChange();
    }, { root: this.root, rootMargin: `${this.margin * 100}% 0px` });
    for (const box of boxes) this.observer.observe(box);
  }
  /** Distance of `box`'s middle from the middle of the visible area. */
  distance(box) {
    const view = this.root?.getBoundingClientRect() ?? { top: 0, bottom: innerHeight };
    const rect = box.getBoundingClientRect();
    return Math.abs((rect.top + rect.bottom) / 2 - (view.top + view.bottom) / 2);
  }
  /** Resolve once no scroll has happened for `quiet` ms. */
  async rest(quiet = 120) {
    for (let wait = quiet - (performance.now() - this.lastScroll); wait > 0; wait = quiet - (performance.now() - this.lastScroll)) {
      await new Promise((resolve) => setTimeout(resolve, wait));
    }
  }
  /** True while a scroll happened within the last `quiet` ms. */
  scrolling(quiet = 120) {
    return performance.now() - this.lastScroll < quiet;
  }
  /**
   * PDF.js draws a page in ~15 ms chunks, one per frame. While a scroll runs,
   * hold the next chunk until it rests, so a page caught mid-render never
   * costs the scroll its frames.
   */
  holdDuringScroll(task) {
    task.onContinue = (proceed) => {
      if (this.scrolling()) void this.rest().then(proceed);
      else proceed();
    };
  }
  /** Yield one task, then wait for any scroll to rest. */
  async slice() {
    await new Promise((resolve) => setTimeout(resolve, 0));
    await this.rest();
  }
  disconnect() {
    this.observer?.disconnect();
    this.observer = null;
    this.listeners.abort();
    this.near.clear();
  }
};

// ts/app/pdf-viewer/pen-input.ts
function localPoint(box, clientX, clientY) {
  const rect = box.wrap.getBoundingClientRect();
  return {
    cx: (clientX - rect.left) / rect.width * box.viewport.width,
    cy: (clientY - rect.top) / rect.height * box.viewport.height
  };
}
function pointerToPdf(box, e) {
  const { cx, cy } = localPoint(box, e.clientX, e.clientY);
  const [x, y] = box.viewport.convertToPdfPoint(cx, cy);
  return e.pressure ? { x, y, pressure: e.pressure } : { x, y };
}

// ts/app/pdf-viewer/page-layers.ts
var TEXT_BATCH = 48;
var nextTask = () => new Promise((resolve) => setTimeout(resolve, 0));
function pacedTextContent(content, pause) {
  let next = 0;
  return new ReadableStream({
    async pull(controller) {
      if (next > 0) await pause();
      const items = content.items.slice(next, next + TEXT_BATCH);
      next += TEXT_BATCH;
      controller.enqueue({ ...content, items });
      if (next >= content.items.length) controller.close();
    }
  }, { highWaterMark: 0 });
}
async function renderPageLayers(options) {
  const { page, doc, viewport, element } = options;
  const owned = [];
  let cancelText = () => {
  };
  if (options.text) {
    const { TextLayer } = options;
    const layer = document.createElement("div");
    layer.dataset.stxPdfLayer = "text";
    Object.assign(layer.style, {
      position: "absolute",
      inset: "0",
      overflow: "hidden",
      lineHeight: "1",
      textAlign: "initial",
      textSizeAdjust: "none",
      forcedColorAdjust: "none",
      transformOrigin: "0 0",
      zIndex: "1"
    });
    layer.style.setProperty("--scale-factor", String(viewport.scale));
    const content = await page.getTextContent();
    const task = new TextLayer({
      textContentSource: pacedTextContent(content, options.pause ?? nextTask),
      container: layer,
      viewport
    });
    cancelText = () => task.cancel();
    await task.render();
    for (const span of layer.querySelectorAll("span, br")) {
      Object.assign(span.style, { position: "absolute", whiteSpace: "pre", color: "transparent", cursor: "text", transformOrigin: "0 0" });
    }
    element.append(layer);
    owned.push(layer);
  }
  if (options.links) {
    const layer = document.createElement("div");
    layer.dataset.stxPdfLayer = "links";
    Object.assign(layer.style, { position: "absolute", inset: "0", pointerEvents: "none", zIndex: "2" });
    const annotations = await page.getAnnotations({ intent: "display" });
    element.append(layer);
    owned.push(layer);
    for (const annotation of annotations) {
      if (annotation.subtype !== "Link" || !Array.isArray(annotation.rect)) continue;
      const [x0, y0, x1, y1] = viewport.convertToViewportRectangle(annotation.rect);
      const link = document.createElement("a");
      const destination = annotation.dest;
      if (annotation.url) {
        const url = new URL(annotation.url, document.baseURI);
        if (!["http:", "https:", "mailto:"].includes(url.protocol)) continue;
        link.href = url.href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.setAttribute("aria-label", annotation.title || "Open PDF link");
      } else if (destination) {
        link.href = "#";
        link.setAttribute("aria-label", "Go to PDF destination");
        link.addEventListener("click", (event) => {
          event.preventDefault();
          void resolveDestination(doc, destination).then((target) => {
            if (target !== null && element.isConnected) options.navigate(target);
          });
        });
      } else continue;
      Object.assign(link.style, {
        position: "absolute",
        pointerEvents: "auto",
        display: "block",
        left: `${Math.min(x0, x1)}px`,
        top: `${Math.min(y0, y1)}px`,
        width: `${Math.abs(x1 - x0)}px`,
        height: `${Math.abs(y1 - y0)}px`
      });
      layer.append(link);
    }
  }
  return () => {
    cancelText();
    for (const layer of owned) layer.remove();
  };
}
async function resolveDestination(doc, destination) {
  const dest = typeof destination === "string" ? await doc.getDestination(destination) : destination;
  if (!Array.isArray(dest) || !dest.length) return null;
  const ref = dest[0];
  if (Number.isInteger(ref)) return ref + 1;
  if (ref && typeof ref === "object" && "num" in ref && "gen" in ref) {
    return await doc.getPageIndex(ref) + 1;
  }
  return null;
}

// ts/app/pdf-viewer/index.ts
function createPdfViewer(options) {
  return new PdfViewer(options);
}
var RENDER_MARGIN = 0.5;
function applyPalette(el, palette) {
  for (const [key, value] of Object.entries(palette)) {
    el.style.setProperty(`--stx-verdict-${key}`, value);
  }
}
var PdfViewer = class {
  container;
  hooks;
  scale;
  workerSrc;
  runtime;
  textLayer;
  linkLayer;
  eager;
  marks = [];
  tool;
  views = [];
  draw = null;
  destroyed = false;
  loadEpoch = 0;
  doc = null;
  loadedRuntime;
  interactive = true;
  nearPages = null;
  pumping = null;
  constructor(options) {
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
    if (options.src !== void 0) void this.load(options.src);
  }
  async load(src) {
    const epoch = ++this.loadEpoch;
    const pdfjs = this.runtime ?? await import("pdfjs-dist");
    this.loadedRuntime = pdfjs;
    if (!pdfjs.GlobalWorkerOptions.workerSrc) {
      pdfjs.GlobalWorkerOptions.workerSrc = this.workerSrc ?? new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).href;
    }
    const params = typeof src === "string" || src instanceof URL ? { url: src.toString() } : { data: src };
    const doc = await pdfjs.getDocument(params).promise;
    const proxies = this.destroyed || epoch !== this.loadEpoch ? null : await Promise.all(
      Array.from({ length: doc.numPages }, (_, index) => doc.getPage(index + 1))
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
  layout(proxies) {
    this.container.replaceChildren();
    this.views = proxies.map((proxy, index) => {
      const viewport = proxy.getViewport({ scale: this.scale });
      const wrap = document.createElement("div");
      wrap.className = "stx-pdf-page";
      wrap.style.position = "relative";
      wrap.style.margin = "0 auto";
      this.container.append(wrap);
      return {
        pageNum: index + 1,
        proxy,
        viewport,
        wrap,
        page: null,
        overlay: null,
        renderedScale: null,
        task: null,
        cleanup: null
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
  sizeViews() {
    for (const view of this.views) {
      view.viewport = view.proxy.getViewport({ scale: this.scale });
      view.wrap.style.width = `${view.viewport.width}px`;
      view.wrap.style.height = `${view.viewport.height}px`;
      this.hooks.onPageLayout?.(view.pageNum, this.viewportInfo(view), this.surface(view));
    }
  }
  viewportInfo(view) {
    return { width: view.viewport.width, height: view.viewport.height, scale: this.scale };
  }
  surface(view) {
    const viewport = view.viewport;
    return {
      element: view.wrap,
      pdfToViewportPoint: (x, y) => viewport.convertToViewportPoint(x, y),
      pdfToViewportRect: (rect) => viewport.convertToViewportRectangle(rect),
      viewportToPdfPoint: (x, y) => viewport.convertToPdfPoint(x, y)
    };
  }
  /** Render the pages that need it, nearest first, one at a time. */
  pump() {
    if (this.pumping) return this.pumping;
    this.pumping = (async () => {
      while (!this.destroyed) {
        if (!this.eager) await this.nearPages?.rest();
        const view = this.nextView();
        if (!view) break;
        await this.renderPage(view).catch((error) => {
          if (error?.name !== "RenderingCancelledException") {
            console.warn(`[pdf-viewer] page ${view.pageNum} failed to render`, error);
            this.release(view);
            view.renderedScale = this.scale;
          }
        });
      }
    })().finally(() => {
      this.pumping = null;
    });
    return this.pumping;
  }
  nextView() {
    const near = this.nearPages?.near;
    const pending = this.views.filter((view) => view.renderedScale !== this.scale && (this.eager || near?.has(view.pageNum)));
    if (pending.length < 2 || this.eager) return pending[0];
    return pending.sort((a, b) => this.nearPages.distance(a.wrap) - this.nearPages.distance(b.wrap))[0];
  }
  async renderPage(view) {
    const scale = this.scale;
    const viewport = view.viewport;
    const canvas = document.createElement("canvas");
    const backing = canvasBackingSize(
      viewport.width,
      viewport.height,
      typeof window === "undefined" ? 1 : window.devicePixelRatio
    );
    canvas.width = backing.width;
    canvas.height = backing.height;
    Object.assign(canvas.style, { display: "block", width: "100%", height: "100%" });
    const ctx = canvas.getContext("2d");
    if (ctx) {
      view.task = view.proxy.render({
        canvasContext: ctx,
        viewport,
        transform: backing.ratio !== 1 ? [backing.ratio, 0, 0, backing.ratio, 0, 0] : void 0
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
        page: view.proxy,
        doc: this.doc,
        viewport,
        element: view.wrap,
        TextLayer: this.loadedRuntime.TextLayer,
        text: this.textLayer,
        links: this.linkLayer,
        navigate: (target) => this.scrollToPage(target),
        pause: async () => {
          await this.nearPages?.slice();
          if (!this.current(view, scale)) throw cancelled();
        }
      });
      if (!this.current(view, scale)) {
        cleanup();
        return;
      }
      view.cleanup = cleanup;
    }
    view.renderedScale = scale;
    this.hooks.onPageRender?.(view.pageNum, this.viewportInfo(view), this.surface(view));
    this.repaintView(view);
  }
  /** Still worth showing: same document, same scale, and still wanted. */
  current(view, scale) {
    return !this.destroyed && this.views[view.pageNum - 1] === view && this.scale === scale && (this.eager || Boolean(this.nearPages?.near.has(view.pageNum)));
  }
  /** The pen overlay (a page-sized canvas) exists only once pen input or a mark on the page needs it. */
  ensureOverlay(view) {
    if (!view.page || !view.overlay && !this.interactive && !this.marks.some((mark) => mark.page === view.pageNum)) return;
    const overlay = view.overlay ?? document.createElement("canvas");
    overlay.width = view.viewport.width;
    overlay.height = view.viewport.height;
    if (!view.overlay) {
      Object.assign(overlay.style, {
        position: "absolute",
        zIndex: "3",
        inset: "0",
        width: "100%",
        height: "100%",
        touchAction: "none"
        // let Pointer Events own gestures
      });
      view.overlay = overlay;
      view.wrap.append(overlay);
      this.bindPointer(view);
    }
    overlay.style.pointerEvents = this.interactive ? "auto" : "none";
  }
  /** Drop a page's raster and layers (or its render in flight). */
  release(view) {
    view.task?.cancel();
    view.cleanup?.();
    view.cleanup = null;
    view.page?.remove();
    view.overlay?.remove();
    view.page = view.overlay = null;
    view.renderedScale = null;
    if (this.draw?.view === view) this.draw = null;
    try {
      view.proxy.cleanup();
    } catch {
    }
  }
  getScale() {
    return this.scale;
  }
  async setScale(scale) {
    if (scale <= 0 || !this.doc) return;
    const scroller = scrollParent(this.container) ?? document.scrollingElement;
    const ratio = scroller && scroller.scrollHeight > 0 ? scroller.scrollTop / scroller.scrollHeight : 0;
    this.scale = scale;
    this.sizeViews();
    if (scroller) scroller.scrollTop = ratio * scroller.scrollHeight;
    this.nearPages?.watch(this.views.map((view) => view.wrap));
    await this.pump();
  }
  async fitWidth() {
    const view = this.views[0];
    if (!view) return;
    const baseWidth = view.viewport.width / this.scale;
    const target = containerContentWidth(this.container) / baseWidth;
    if (target > 0 && Number.isFinite(target)) await this.setScale(target);
  }
  async fitContentWidth() {
    const doc = this.doc;
    if (!doc || !this.views[0]) return;
    const page = this.views[0].proxy;
    const [left, right] = textExtent((await page.getTextContent()).items);
    const [viewLeft, , viewRight] = page.view;
    if (!Number.isFinite(left) || right - left > (viewRight - viewLeft) * 0.95) {
      await this.fitWidth();
      return;
    }
    const target = contentFitScale(containerContentWidth(this.container), left - viewLeft, right - viewLeft);
    if (!(target > 0) || !Number.isFinite(target)) return;
    await this.setScale(target);
    const wrap = this.views[0]?.wrap;
    if (!wrap) return;
    const sheetLeft = wrap.getBoundingClientRect().left - this.container.getBoundingClientRect().left + this.container.scrollLeft;
    this.container.scrollLeft = Math.max(0, sheetLeft + (left - viewLeft) * target - 8);
  }
  scrollToPage(page) {
    this.views[page - 1]?.wrap.scrollIntoView({ block: "start" });
  }
  // ---- coordinate helpers -------------------------------------------------
  getCoords(clientX, clientY) {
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
  bindPointer(view) {
    const overlay = view.overlay;
    overlay.addEventListener("pointerdown", (e) => this.onDown(view, e));
    overlay.addEventListener("pointermove", (e) => this.onMove(view, e));
    overlay.addEventListener("pointerup", () => this.onUp(view));
    overlay.addEventListener("pointercancel", () => this.draw = null);
  }
  onDown(view, e) {
    if (!this.interactive) return;
    view.overlay?.setPointerCapture(e.pointerId);
    this.draw = { view, tool: this.tool, points: [pointerToPdf(view, e)] };
  }
  onMove(view, e) {
    if (!this.draw || this.draw.view !== view) return;
    const pt = pointerToPdf(view, e);
    if (this.draw.tool === "freehand") this.draw.points.push(pt);
    else this.draw.points[1] = pt;
    this.repaintView(view);
  }
  onUp(view) {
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
  setTool(tool) {
    this.tool = tool;
  }
  setInteractive(enabled) {
    this.interactive = enabled;
    if (!enabled) this.draw = null;
    for (const view of this.views) {
      if (view.overlay) view.overlay.style.pointerEvents = enabled ? "auto" : "none";
      else this.ensureOverlay(view);
    }
    this.repaint();
  }
  setMarks(marks) {
    this.marks = marks.map((m) => ({ ...m }));
    this.hooks.onMarksChange?.(this.getMarks());
    for (const view of this.views) if (!view.overlay) this.ensureOverlay(view);
    this.repaint();
  }
  getMarks() {
    return this.marks.map((m) => ({ ...m }));
  }
  setPalette(palette) {
    applyPalette(this.container, palette);
  }
  repaint() {
    for (const view of this.views) this.repaintView(view);
  }
  repaintView(view) {
    const ctx = view.overlay?.getContext("2d");
    if (!ctx || !view.overlay) return;
    ctx.clearRect(0, 0, view.overlay.width, view.overlay.height);
    const toViewport = (p) => view.viewport.convertToViewportPoint(p.x, p.y);
    for (const mark of this.marks) {
      if (mark.page === view.pageNum) drawMark(ctx, toViewport, mark, resolveColor(this.container, mark.color));
    }
    if (this.draw && this.draw.view === view) {
      drawStroke(ctx, toViewport, this.draw.tool, this.draw.points, resolveColor(this.container, void 0));
    }
  }
  teardownViews() {
    this.nearPages?.disconnect();
    this.nearPages = null;
    for (const view of this.views) this.release(view);
    this.views = [];
    this.draw = null;
  }
  destroy() {
    this.destroyed = true;
    this.loadEpoch++;
    this.teardownViews();
    if (this.doc) void this.doc.destroy();
    this.doc = null;
    this.marks = [];
    this.container.replaceChildren();
  }
};
export {
  MAX_CANVAS_PIXELS,
  MAX_RENDER_PIXEL_RATIO,
  canvasBackingSize,
  contentBoxWidth,
  contentFitScale,
  createPdfViewer
};
