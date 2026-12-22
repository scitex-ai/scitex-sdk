/** What a file is called and what it contains stays text in every shared viewer. */
import { describe, expect, it } from "vitest";
import { BinaryPlaceholder } from "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/app/media-viewer/_BinaryPlaceholder";
import { ImageViewer } from "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/app/media-viewer/_ImageViewer";
import { DataTableManager } from "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/app/data-table/DataTableManager";
import { renderMarkdown } from "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/shell/viewer/_MarkdownPreview";

const NAMES = ["<img src=x onerror=f()>.pdf", 'x" onmouseover="f()" y="'];
const CELLS = ["<0.001", "a & b", "2026-01-01", "3 mg", "007", "1.50", "0.00001", "1e-5", "-2.5"];

function active(root: Element): string[] {
  return [...root.querySelectorAll("*")].flatMap((element) =>
    [...element.attributes]
      .filter(({ name, value }) => name.startsWith("on") || name === "y" || /^\s*javascript:/i.test(value))
      .map(({ name }) => `${element.tagName} ${name}`),
  );
}

function table(csv: string): DataTableManager {
  document.body.innerHTML = '<div id="t"></div>';
  const shown = new DataTableManager({ container: "#t", readOnly: true });
  shown.loadFromCSVContent(csv, "a.csv");
  shown.renderEditableDataTable();
  return shown;
}

describe("file names", () => {
  it.each(NAMES)("%s stays text", (name) => {
    const root = document.createElement("div");
    const config = { getFileUrl: () => "about:blank" } as never;
    new BinaryPlaceholder(config).render(root, `d/${name}`);
    new ImageViewer(config).render(root, `d/${name}`);
    expect(active(root)).toEqual([]);
  });
});

describe("tables", () => {
  it("keep markup in cells and headers as text", () => {
    table("<img src=x onerror=f()>,b\n<img src=x onerror=f()>,<b y=1>z</b>\n");
    expect(active(document.body)).toEqual([]);
  });

  it("show every cell exactly as written", () => {
    table(`${CELLS.map((_, i) => `c${i}`).join(",")}\n${CELLS.join(",")}\n`);
    expect([...document.querySelectorAll("#t tbody td")].map((cell) => cell.textContent)).toEqual(CELLS);
  });

  it("give back the same file", () => {
    const csv = `${CELLS.map((_, i) => `c${i}`).join(",")},"Dose, mg"\n${CELLS.join(",")},"say ""a"""`;
    expect(table(csv).exportToCSV().trim()).toEqual(csv);
  });
});

describe("Markdown", () => {
  it.each([
    "<img src=x onerror=f()>",
    "text <b onmouseover=f()>x</b>",
    "[x](javascript:f())",
    "| <img src=x onerror=f()> |",
    '![x" onerror="f()](a.png)',
  ])("shows %s without anything active", (source) => {
    const root = document.createElement("div");
    root.innerHTML = renderMarkdown(source, null);
    expect(active(root)).toEqual([]);
  });

  it("still draws headings, links and images", () => {
    const root = document.createElement("div");
    root.innerHTML = renderMarkdown("# A & B\n[site](https://scitex.ai/)\n![fig](a.png)", null);
    expect([root.querySelector("h1")?.textContent, root.querySelector("a")?.getAttribute("href"), root.querySelector("img")?.getAttribute("src")]).toEqual(["A & B", "https://scitex.ai/", "a.png"]);
  });
});
