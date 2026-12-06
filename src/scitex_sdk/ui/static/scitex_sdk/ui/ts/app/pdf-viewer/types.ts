/**
 * @scitex/ui/pdf-viewer — L1 hook-API types (ADR 0001).
 *
 * Framework-neutral. All geometry is in PDF-space (zoom-invariant) so marks
 * survive zoom/resize without recomputation. Consumers own the mark/comment
 * feed; L1 is a controlled overlay.
 */

export type PdfTool = "highlight" | "rect" | "freehand" | "circle" | "arrow";

/** A point in PDF-space (page-local, unscaled), optional stylus pressure. */
export interface PenPoint {
  x: number;
  y: number;
  pressure?: number;
}

/** Zoom-invariant coordinate resolved from a client (screen) point. */
export interface PdfCoords {
  page: number;
  pdfX: number;
  pdfY: number;
}

/** Axis-aligned region in PDF-space. */
export interface PdfRect {
  page: number;
  x: number;
  y: number;
  w: number;
  h: number;
}

/** A pen/overlay stroke emitted by L1 as the user draws. */
export interface PenInput {
  page: number;
  tool: PdfTool;
  path: PenPoint[];
}

/**
 * A controlled overlay mark. Geometry is `rect` (rect/highlight/circle/arrow
 * bounding) and/or `path` (freehand). `color` may be a literal or a
 * `var(--stx-verdict-*)` reference resolved from the palette.
 */
export interface Mark {
  id: string;
  page: number;
  tool: PdfTool;
  rect?: Omit<PdfRect, "page">;
  path?: PenPoint[];
  color?: string;
  label?: string;
  meta?: Record<string, unknown>;
}

/** Verdict palette → CSS custom properties (e.g. { "accept": "#2e7d32" }). */
export type PdfPalette = Record<string, string>;

/** Viewport reported to `onPageRender`. */
export interface PdfViewport {
  width: number;
  height: number;
  scale: number;
}

/** Public extension surface for one rendered page. Coordinates are PDF units,
 * bottom-left origin, before viewport rotation/crop/scale. Use these converters
 * rather than manually flipping page height. The page element stays in place
 * across zoom; each render reports a fresh surface (new converters) for it.
 */
export interface PdfPageSurface {
  element: HTMLElement;
  pdfToViewportPoint(x: number, y: number): number[];
  pdfToViewportRect(rect: number[]): number[];
  viewportToPdfPoint(x: number, y: number): number[];
}

/**
 * L1 → consumer callbacks. All optional; L1 stays inert until wired.
 * The consumer owns the feed and echoes marks back via `setMarks`.
 */
export interface PdfViewerHooks {
  /**
   * A page's box is laid out (on load and after every zoom), before its
   * raster exists: every page reports here at once, so page jumps, anchors
   * and notes can reach a page that is not rendered yet.
   */
  onPageLayout?: (page: number, viewport: PdfViewport, surface: PdfPageSurface) => void;
  /** A page's raster and text/link layers are on screen (pages render lazily). */
  onPageRender?: (page: number, viewport: PdfViewport, surface: PdfPageSurface) => void;
  onRegionSelect?: (region: PdfRect) => void;
  onPenInput?: (input: PenInput) => void;
  onMarksChange?: (marks: Mark[]) => void;
}

export type PdfSource = string | URL | ArrayBuffer;

export interface PdfViewerOptions {
  container: HTMLElement;
  src?: PdfSource;
  tool?: PdfTool;
  palette?: PdfPalette;
  hooks?: PdfViewerHooks;
  /** Render scale (CSS px per PDF unit). Default 1.5. */
  scale?: number;
  /**
   * Override the PDF.js worker URL. Defaults to resolving
   * `pdfjs-dist/build/pdf.worker.min.mjs` relative to this module — which
   * modern bundlers (Vite) handle. Set explicitly for other setups.
   */
  workerSrc?: string;
  /** Optional already-loaded PDF.js runtime for direct browser-module consumers. */
  pdfjs?: typeof import("pdfjs-dist");
  /** Selectable/searchable PDF.js text layer. Default false preserves existing pen-only users. */
  textLayer?: boolean;
  /** Safe external links and internal destination navigation. Default false. */
  linkLayer?: boolean;
  /**
   * Render every page up front (e.g. for printing or export). Default false:
   * a page is rendered only while it is within half a viewport of the visible
   * area, nearest first, and released when it scrolls away.
   */
  eager?: boolean;
}

/**
 * The stable L1 interface consumers wire against. The React adapter
 * (`@scitex/ui/pdf-viewer/react`) is a thin wrapper over this.
 */
export interface PdfViewerApi {
  /** Load (or replace) the PDF source and render pages. */
  load(src: PdfSource): Promise<void>;
  /** Map a client (screen) point to zoom-invariant PDF-space; null if off-page. */
  getCoords(clientX: number, clientY: number): PdfCoords | null;
  /** Set the active pen/overlay tool. */
  setTool(tool: PdfTool): void;
  /**
   * Toggle pen editing. `false` (Read/Review mode) disables pen input and
   * lets scroll / text-selection through to the page; marks keep rendering.
   * `true` (Markup mode) re-enables the pen overlay. Default is enabled.
   */
  setInteractive(enabled: boolean): void;
  /** Resize all pages to `scale` in place and re-render the visible ones; preserves scroll + marks. */
  setScale(scale: number): Promise<void>;
  /** Current render scale. */
  getScale(): number;
  /** Set the scale so the page width fills the container, then re-render. */
  fitWidth(): Promise<void>;
  /**
   * Set the scale so the first page's TEXT block (the sheet without its print
   * margins) fills the container's width, and scroll it into view. Meant for
   * narrow panes, where a whole sheet renders its text too small to read.
   * Falls back to `fitWidth` for a page without text. Optional so other
   * implementations of this interface keep compiling.
   */
  fitContentWidth?(): Promise<void>;
  /** Scroll the container to the given 1-based page. No-op if out of range. */
  scrollToPage(page: number): void;
  /** Replace the controlled overlay marks (consumer owns the feed). */
  setMarks(marks: Mark[]): void;
  /** Current overlay marks (copy). */
  getMarks(): Mark[];
  /** Apply/replace the verdict palette as CSS custom properties. */
  setPalette(palette: PdfPalette): void;
  /** Tear down listeners and detach from the container. */
  destroy(): void;
}
