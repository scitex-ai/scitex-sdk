/**
 * PdfViewer page work stays off the scroll path. `npx vitest run`
 *
 * The text layer of a ~700-run page used to be built in ONE task, inside the
 * live document (0.4-0.7 s on a 4x-throttled phone, measured on a 16-page
 * paper). It now reaches PDF.js in `TEXT_BATCH`-run chunks with a pause
 * between them, and a page's raster chunks wait while a scroll runs. These
 * tests pin the pacing contract with real streams and real timers (jsdom has
 * no layout or canvas, so the browser spec covers the rendering itself).
 */

import { describe, expect, it } from "vitest";

import { NearPages } from "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/app/pdf-viewer/near-pages";
import { pacedTextContent, TEXT_BATCH } from "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/app/pdf-viewer/page-layers";

type Content = Parameters<typeof pacedTextContent>[0];

function textContent(count: number): Content {
  const items = Array.from({ length: count }, (_, index) => ({
    str: `run ${index}`, dir: "ltr", width: 10, height: 10, transform: [1, 0, 0, 1, 0, index],
    fontName: "f1", hasEOL: false,
  }));
  return { items, styles: { f1: { fontFamily: "serif", ascent: 0.8, descent: -0.2, vertical: false } }, lang: "en" } as Content;
}

async function chunks(stream: ReadableStream<Content>): Promise<Content[]> {
  const reader = stream.getReader();
  const seen: Content[] = [];
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return seen;
    seen.push(value);
  }
}

describe("pacedTextContent", () => {
  it("hands PDF.js the runs in TEXT_BATCH chunks, in order, styles on every chunk", async () => {
    // Arrange
    const content = textContent(2 * TEXT_BATCH + 5);
    let pauses = 0;
    // Act
    const seen = await chunks(pacedTextContent(content, async () => { pauses += 1; }));
    // Assert
    expect({
      sizes: seen.map((chunk) => chunk.items.length),
      order: seen.flatMap((chunk) => chunk.items).every((item, index) => item === content.items[index]),
      styled: seen.every((chunk) => chunk.styles === content.styles && chunk.lang === "en"),
      pauses,
    }).toEqual({ sizes: [TEXT_BATCH, TEXT_BATCH, 5], order: true, styled: true, pauses: 2 });
  });

  it("an empty page is one empty chunk and no pause", async () => {
    // Arrange
    let pauses = 0;
    // Act
    const seen = await chunks(pacedTextContent(textContent(0), async () => { pauses += 1; }));
    // Assert
    expect({ chunks: seen.map((chunk) => chunk.items.length), pauses }).toEqual({ chunks: [0], pauses: 0 });
  });

  it("a pause that throws ends the stream with its error (the page is no longer wanted)", async () => {
    // Arrange
    const gone = new Error("page no longer wanted");
    // Act
    const outcome = await chunks(pacedTextContent(textContent(TEXT_BATCH + 1), async () => { throw gone; }))
      .then(() => null, (error: unknown) => error);
    // Assert
    expect(outcome).toBe(gone);
  });
});

describe("NearPages scroll pacing", () => {
  it("holds a render chunk while the reader scrolls and releases it once the scroll rests", async () => {
    // Arrange
    const root = document.createElement("div");
    document.body.append(root);
    const near = new NearPages(root, 0.5, () => {});
    const task: { onContinue?: unknown } = {};
    near.holdDuringScroll(task as never);
    let resumedAt = -1;
    const start = performance.now();
    // Act: a scroll, then a chunk ends at once.
    root.dispatchEvent(new Event("scroll"));
    (task.onContinue as (proceed: () => void) => void)(() => { resumedAt = performance.now() - start; });
    const heldDuringScroll = resumedAt < 0;
    await new Promise((resolve) => setTimeout(resolve, 200));
    near.disconnect();
    // Assert: not resumed while scrolling; resumed after the 120 ms rest.
    expect({ heldDuringScroll, resumedAfterRest: resumedAt >= 110 }).toEqual({ heldDuringScroll: true, resumedAfterRest: true });
  });

  it("continues a render chunk at once when nobody is scrolling", () => {
    // Arrange
    const near = new NearPages(document.createElement("div"), 0.5, () => {});
    const task: { onContinue?: unknown } = {};
    near.holdDuringScroll(task as never);
    let resumed = false;
    // Act
    (task.onContinue as (proceed: () => void) => void)(() => { resumed = true; });
    near.disconnect();
    // Assert
    expect(resumed).toBe(true);
  });
});
