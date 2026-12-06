/**
 * SDK-owned PDF.js text and link layers. No application routes or data ports.
 *
 * The text layer is the costliest part of a page. PDF.js measures every text
 * run with a canvas `measureText`, and Chromium brings the document's style up
 * to date before each measurement; built inside the live document, every
 * appended run dirtied the style again, so a page of ~700 runs cost ~700
 * style recalculations (0.4-0.7 s per page on a 4x-throttled phone, in single
 * tasks). The layer is therefore built DETACHED and attached once, and its
 * runs reach PDF.js in small batches with `pause()` between them, so no batch
 * holds the main thread for long and a scroll can hold the rest back.
 */
import type { PDFDocumentProxy, PDFPageProxy, PageViewport } from "pdfjs-dist";

type TextContent = Awaited<ReturnType<PDFPageProxy["getTextContent"]>>;

/** Text runs handed to PDF.js per task. */
export const TEXT_BATCH = 48;

interface LayerOptions {
  TextLayer: typeof import("pdfjs-dist").TextLayer;
  page: PDFPageProxy;
  doc: PDFDocumentProxy;
  viewport: PageViewport;
  element: HTMLElement;
  text: boolean;
  links: boolean;
  navigate(page: number): void;
  /** Awaited between text batches (yield the main thread, wait out a scroll); may throw to cancel. */
  pause?: () => Promise<void>;
}

const nextTask = () => new Promise<void>((resolve) => setTimeout(resolve, 0));

/** `content` as `TEXT_BATCH`-run chunks, awaiting `pause()` before every chunk after the first. */
export function pacedTextContent(content: TextContent, pause: () => Promise<void>): ReadableStream<TextContent> {
  let next = 0;
  return new ReadableStream<TextContent>({
    async pull(controller) {
      if (next > 0) await pause();
      const items = content.items.slice(next, next + TEXT_BATCH);
      next += TEXT_BATCH;
      controller.enqueue({ ...content, items });
      if (next >= content.items.length) controller.close();
    },
  }, { highWaterMark: 0 });
}

/** Return cleanup for PDF.js text tasks and layer event listeners. */
export async function renderPageLayers(options: LayerOptions): Promise<() => void> {
  const { page, doc, viewport, element } = options;
  const owned: HTMLElement[] = [];
  let cancelText = () => {};
  if (options.text) {
    const { TextLayer } = options;
    const layer = document.createElement("div");
    layer.dataset.stxPdfLayer = "text";
    Object.assign(layer.style, {
      position: "absolute", inset: "0", overflow: "hidden", lineHeight: "1",
      textAlign: "initial", textSizeAdjust: "none", forcedColorAdjust: "none",
      transformOrigin: "0 0", zIndex: "1",
    });
    layer.style.setProperty("--scale-factor", String(viewport.scale));
    const content = await page.getTextContent();
    const task = new TextLayer({
      textContentSource: pacedTextContent(content, options.pause ?? nextTask), container: layer, viewport,
    });
    cancelText = () => task.cancel();
    await task.render();
    for (const span of layer.querySelectorAll<HTMLElement>("span, br")) {
      Object.assign(span.style, { position: "absolute", whiteSpace: "pre", color: "transparent", cursor: "text", transformOrigin: "0 0" });
    }
    // Attached whole: one style and layout pass for all of the page's runs.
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
      const destination: unknown = annotation.dest;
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
        position: "absolute", pointerEvents: "auto", display: "block",
        left: `${Math.min(x0, x1)}px`, top: `${Math.min(y0, y1)}px`,
        width: `${Math.abs(x1 - x0)}px`, height: `${Math.abs(y1 - y0)}px`,
      });
      layer.append(link);
    }
  }
  return () => { cancelText(); for (const layer of owned) layer.remove(); };
}

async function resolveDestination(doc: PDFDocumentProxy, destination: unknown): Promise<number | null> {
  const dest = typeof destination === "string" ? await doc.getDestination(destination) : destination;
  if (!Array.isArray(dest) || !dest.length) return null;
  const ref: unknown = dest[0];
  if (Number.isInteger(ref)) return (ref as number) + 1;
  if (ref && typeof ref === "object" && "num" in ref && "gen" in ref) {
    return (await doc.getPageIndex(ref as { num: number; gen: number })) + 1;
  }
  return null;
}
