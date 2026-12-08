/**
 * The PDF viewer renders pages lazily, in Chromium with the real PDF.js.
 *
 * A 12-page document in a 480 px tall scroll container: every page box
 * exists (and reports `onPageLayout`) at once, but rasters and text layers
 * exist only for the pages near the visible area; scrolling to the end renders
 * the last page and releases the first; a zoom resizes the boxes in place and
 * keeps the reading position instead of emptying the container.
 */
import { test, expect, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";

const bundle = resolve("src/scitex_sdk/ui/static/scitex_sdk/ui/js/app/pdf-viewer.js");
const pdfjs = resolve("node_modules/pdfjs-dist/build");

/** A minimal Letter-size PDF with `count` pages of text. */
function twelvePages(count = 12): Buffer {
  const objects: string[] = [];
  const add = (body: string) => objects.push(body);
  add("<< /Type /Catalog /Pages 2 0 R >>");
  add(""); // pages, filled below
  add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>");
  const kids: number[] = [];
  for (let n = 1; n <= count; n++) {
    const lines = [`BT /F1 36 Tf 72 700 Td (Page ${n}) Tj ET`];
    for (let i = 0; i < 20; i++) lines.push(`BT /F1 11 Tf 72 ${640 - i * 18} Td (Line ${i + 1} of page ${n}) Tj ET`);
    const stream = lines.join("\n");
    add(`<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`);
    const contents = objects.length;
    add(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents ${contents} 0 R /Resources << /Font << /F1 3 0 R >> >> >>`);
    kids.push(objects.length);
  }
  objects[1] = `<< /Type /Pages /Kids [${kids.map((k) => `${k} 0 R`).join(" ")}] /Count ${count} >>`;
  let data = "%PDF-1.4\n";
  const offsets: number[] = [];
  objects.forEach((body, index) => {
    offsets.push(data.length);
    data += `${index + 1} 0 obj\n${body}\nendobj\n`;
  });
  const xref = data.length;
  data += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  data += offsets.map((offset) => `${String(offset).padStart(10, "0")} 00000 n \n`).join("");
  data += `trailer << /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(data, "latin1");
}

const html = `<!doctype html><div id="viewer" style="width:700px;height:480px;overflow:auto"></div>
<script type="module">
import {createPdfViewer} from '/viewer.js';
import * as pdfjs from '/pdf.mjs';
window.layouts = 0; window.renders = []; window.textAtInsert = [];
new MutationObserver((records) => {
  for (const record of records) for (const node of record.addedNodes) {
    if (node.dataset?.stxPdfLayer === 'text') window.textAtInsert.push(node.querySelectorAll('span').length);
  }
}).observe(document.querySelector('#viewer'), {childList: true, subtree: true});
window.viewer = createPdfViewer({container: document.querySelector('#viewer'), pdfjs,
  workerSrc: '/pdf.worker.mjs', textLayer: true, linkLayer: true, scale: 1,
  hooks: {onPageLayout: () => { window.layouts++; }, onPageRender: (page) => window.renders.push(page)}});
viewer.setInteractive(false);
await viewer.load('/fixture.pdf');
window.ready = true;
</script>`;

async function mount(page: Page) {
  await page.route("http://pdf.test/**", async (route) => {
    const name = new URL(route.request().url()).pathname.slice(1);
    if (name === "viewer.js") await route.fulfill({ contentType: "text/javascript", body: await readFile(bundle) });
    else if (name === "pdf.mjs" || name === "pdf.worker.mjs") {
      await route.fulfill({ contentType: "text/javascript", body: await readFile(resolve(pdfjs, name)) });
    } else if (name === "fixture.pdf") await route.fulfill({ contentType: "application/pdf", body: twelvePages() });
    else await route.fulfill({ contentType: "text/html", body: html });
  });
  await page.goto("http://pdf.test/");
  await page.waitForFunction(() => (window as unknown as { ready?: boolean }).ready === true);
}

const state = (page: Page) => page.evaluate(() => [...document.querySelectorAll("#viewer .stx-pdf-page")].map((box) => ({
  raster: !!box.querySelector("canvas"),
  text: !!box.querySelector("[data-stx-pdf-layer=text]"),
})));

test("only pages near the visible area are rendered, and released when left", async ({ page }) => {
  // Arrange
  await mount(page);
  const atLoad = await state(page);
  const layouts = await page.evaluate(() => (window as unknown as { layouts: number }).layouts);
  // Act
  await page.evaluate(() => { const v = document.querySelector("#viewer")!; v.scrollTop = v.scrollHeight; });
  await page.waitForFunction(() => document.querySelector("#viewer .stx-pdf-page:last-child canvas") !== null);
  await page.waitForTimeout(300);
  const atEnd = await state(page);
  // Assert
  expect({
    boxes: atLoad.length,
    layouts,
    renderedAtLoad: atLoad.filter((p) => p.raster).length <= 3,
    firstHasText: atLoad[0].text,
    lastRendered: atEnd[11].raster && atEnd[11].text,
    firstReleased: !atEnd[0].raster && !atEnd[0].text,
    renderedAtEnd: atEnd.filter((p) => p.raster).length <= 3,
  }).toEqual({
    boxes: 12, layouts: 12, renderedAtLoad: true, firstHasText: true,
    lastRendered: true, firstReleased: true, renderedAtEnd: true,
  });
});

test("a page's text layer joins the document whole, never run by run", async ({ page }) => {
  // Arrange + Act: load (the first page renders with its text layer).
  await mount(page);
  await page.waitForFunction(() => document.querySelector("#viewer .stx-pdf-page [data-stx-pdf-layer=text]") !== null);
  const result = await page.evaluate(() => ({
    atInsert: (window as unknown as { textAtInsert: number[] }).textAtInsert[0],
    now: document.querySelector("#viewer .stx-pdf-page [data-stx-pdf-layer=text]")!.querySelectorAll("span").length,
  }));
  // Assert: all 21 runs of page 1 were already inside the layer when it was
  // attached, so building it cost the live document one style pass, not 21.
  expect({ ...result, whole: result.atInsert === result.now }).toEqual({ atInsert: 21, now: 21, whole: true });
});

test("a zoom resizes pages in place and keeps the reading position", async ({ page }) => {
  // Arrange: reading page 7.
  await mount(page);
  await page.evaluate(() => {
    const v = document.querySelector("#viewer") as HTMLElement;
    v.scrollTop = (document.querySelectorAll("#viewer .stx-pdf-page")[6] as HTMLElement).offsetTop - v.offsetTop;
  });
  await page.waitForTimeout(300);
  await page.evaluate(() => {
    const v = document.querySelector("#viewer") as HTMLElement;
    const w = window as unknown as { lowest: number; boxes: Element[] };
    w.boxes = [...document.querySelectorAll("#viewer .stx-pdf-page")];
    w.lowest = v.scrollTop;
    (function sample() { w.lowest = Math.min(w.lowest, v.scrollTop); requestAnimationFrame(sample); })();
  });
  // Act
  await page.evaluate(() => (window as unknown as { viewer: { setScale(s: number): Promise<void> } }).viewer.setScale(1.5));
  await page.waitForTimeout(300);
  const result = await page.evaluate(() => {
    const v = document.querySelector("#viewer") as HTMLElement;
    const boxes = [...document.querySelectorAll("#viewer .stx-pdf-page")] as HTMLElement[];
    const top = v.getBoundingClientRect().top + 40;
    return {
      pageAtTop: boxes.findIndex((b) => b.getBoundingClientRect().bottom > top) + 1,
      neverEmptied: (window as unknown as { lowest: number }).lowest > 0,
      sameBoxes: boxes.every((box, i) => box === (window as unknown as { boxes: Element[] }).boxes[i]),
      width: Math.round(boxes[0].getBoundingClientRect().width),
    };
  });
  // Assert
  expect(result).toEqual({ pageAtTop: 7, neverEmptied: true, sameBoxes: true, width: 918 });
});
