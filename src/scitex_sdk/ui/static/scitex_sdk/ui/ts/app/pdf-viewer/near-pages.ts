/**
 * Which pages are near the visible area of their scroll container.
 *
 * A page is "near" while its box is within `margin` viewports of the visible
 * area (IntersectionObserver). `rest()` resolves once the reader has stopped
 * scrolling for a moment, so a fling through the document renders nothing on
 * the way and the scroll keeps the main thread. `slice()` sits between slices
 * of one page's work (raster chunks, text-layer batches): it gives the main
 * thread back for a task and holds the rest of the work while a scroll runs.
 */
import type { RenderTask } from "pdfjs-dist";

/** The error a page's work ends with once the page is no longer wanted (the pump ignores it). */
export function cancelled(): Error {
  const error = new Error("page no longer wanted");
  error.name = "RenderingCancelledException";
  return error;
}

export class NearPages {
  readonly near = new Set<number>();
  private observer: IntersectionObserver | null = null;
  private readonly listeners = new AbortController();
  private lastScroll = -Infinity;

  constructor(
    private readonly root: HTMLElement | null,
    private readonly margin: number,
    private readonly onChange: () => void,
  ) {
    (root ?? window).addEventListener(
      "scroll",
      () => { this.lastScroll = performance.now(); },
      { passive: true, signal: this.listeners.signal },
    );
  }

  /** Watch `boxes` (1-based page order); seeds `near` from the current layout. */
  watch(boxes: HTMLElement[]): void {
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
        const page = pages.get(entry.target as HTMLElement);
        if (page === undefined) continue;
        if (entry.isIntersecting) this.near.add(page);
        else this.near.delete(page);
      }
      this.onChange();
    }, { root: this.root, rootMargin: `${this.margin * 100}% 0px` });
    for (const box of boxes) this.observer.observe(box);
  }

  /** Distance of `box`'s middle from the middle of the visible area. */
  distance(box: HTMLElement): number {
    const view = this.root?.getBoundingClientRect() ?? { top: 0, bottom: innerHeight };
    const rect = box.getBoundingClientRect();
    return Math.abs((rect.top + rect.bottom) / 2 - (view.top + view.bottom) / 2);
  }

  /** Resolve once no scroll has happened for `quiet` ms. */
  async rest(quiet = 120): Promise<void> {
    for (let wait = quiet - (performance.now() - this.lastScroll); wait > 0;
      wait = quiet - (performance.now() - this.lastScroll)) {
      await new Promise((resolve) => setTimeout(resolve, wait));
    }
  }

  /** True while a scroll happened within the last `quiet` ms. */
  scrolling(quiet = 120): boolean {
    return performance.now() - this.lastScroll < quiet;
  }

  /**
   * PDF.js draws a page in ~15 ms chunks, one per frame. While a scroll runs,
   * hold the next chunk until it rests, so a page caught mid-render never
   * costs the scroll its frames.
   */
  holdDuringScroll(task: Pick<RenderTask, "onContinue">): void {
    task.onContinue = (proceed: () => void) => {
      if (this.scrolling()) void this.rest().then(proceed);
      else proceed();
    };
  }

  /** Yield one task, then wait for any scroll to rest. */
  async slice(): Promise<void> {
    await new Promise((resolve) => setTimeout(resolve, 0));
    await this.rest();
  }

  disconnect(): void {
    this.observer?.disconnect();
    this.observer = null;
    this.listeners.abort();
    this.near.clear();
  }
}
