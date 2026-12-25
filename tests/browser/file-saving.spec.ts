import { test, expect, type Page } from "@playwright/test";
import { build } from "esbuild";
import { resolve } from "node:path";

// FileSaving on the smallest app: one editor, and a server in the page that
// keeps versions as the real one does. Bundled from source, as an app ships it.
const ui = resolve("src/scitex_sdk/ui/static/scitex_sdk/ui");
const source = `
  import { MonacoEditor } from ${JSON.stringify(`${ui}/ts/app/monaco-editor/index.ts`)};
  import * as sdk from ${JSON.stringify(`${ui}/ts/app/file-saving/index.ts`)};
  import ${JSON.stringify(`${ui}/css/app/file-saving.css`)};
  const files = { "a.txt": { content: "one\\ntwo\\n", version: "v1" } };
  let count = 1;
  window.files = files; window.sends = 0; window.states = [];
  window.somebodyElse = (name, content) => { files[name] = { content, version: "v" + ++count }; };
  const server = {
    async read(name) { return files[name] ? { ...files[name] } : null; },
    async save(name, content, expected) {
      window.sends += 1;
      if ((files[name]?.version ?? sdk.NO_FILE) !== expected) {
        throw new sdk.FileChangedError({ kind: "person", name: "Aki" });
      }
      window.somebodyElse(name, content);
      return files[name].version;
    },
  };
  window.start = async (saveBy) => {
    const editor = new MonacoEditor({
      container: document.getElementById("one"), language: "plaintext",
    });
    await editor.initialize();
    window.editor = editor;
    window.saving = new sdk.FileSaving({
      editor, before: document.getElementById("one"), server, saveBy,
      drafts: { name: "test-unsaved", person: "A", project: "p" },
      onState: (state) => window.states.push(state),
      onCopied: async () => {}, onGone: async () => {},
    });
    await window.saving.open("a.txt");
  };
  window.ready = true;
`;
const page_html = `<!doctype html><html lang="en" data-theme="light"><head>
  <link rel="stylesheet" href="/app.css"><style>#one{width:900px;height:200px}</style></head>
  <body><div id="one"></div><script type="module" src="/app.js"></script></body></html>`;
const output = new Map<string, string>();

test.beforeAll(async () => {
  const result = await build({
    stdin: { contents: source, resolveDir: resolve(".") },
    bundle: true, write: false, format: "esm", outfile: "/app.js",
    loader: { ".ttf": "dataurl" }, logLevel: "error", nodePaths: [resolve("node_modules")],
  });
  for (const file of result.outputFiles) output.set(file.path, file.text);
});

async function mount(page: Page, saveBy?: string) {
  await page.route("http://sdk.test/**", async route => {
    const { pathname } = new URL(route.request().url());
    if (pathname === "/") return route.fulfill({ contentType: "text/html", body: page_html });
    const body = output.get(pathname);
    if (body === undefined) return route.fulfill({ status: 404 });
    await route.fulfill({ contentType: pathname.endsWith(".css") ? "text/css" : "text/javascript", body });
  });
  await page.goto("http://sdk.test/");
  await page.waitForFunction(() => (window as any).ready);
  await page.evaluate(by => (window as any).start(by), saveBy);
}
/** As a person does it: at the end of the text. */
const type = (page: Page, text: string) => page.evaluate(added => {
  const editor = (window as any).editor.getEditor();
  editor.setPosition({ lineNumber: 99, column: 1 });
  editor.trigger("keyboard", "type", { text: added });
}, text);
const stored = (page: Page) => page.evaluate(() => (window as any).files["a.txt"].content);
const sends = (page: Page) => page.evaluate(() => (window as any).sends);
const lastState = (page: Page) => page.evaluate(() => (window as any).states.at(-1));
const line = (page: Page) => page.locator(".stx-app-file-saving__line");
const somebodyElse = (page: Page, text: string) =>
  page.evaluate(content => (window as any).somebodyElse("a.txt", content), text);

test("opening a file saves nothing and says nothing", async ({ page }) => {
  await mount(page);
  await page.waitForTimeout(1200);
  expect(await sends(page)).toBe(0);
  await expect(line(page)).toBeHidden();
});

test("typing is saved by itself", async ({ page }) => {
  await mount(page);
  await type(page, "mine");
  await expect.poll(() => stored(page)).toBe("one\ntwo\nmine");
  await expect(line(page)).toBeHidden();
});

test("with saving on command, typing sends nothing until it is asked", async ({ page }) => {
  await mount(page, "command");
  await type(page, "mine");
  await page.waitForTimeout(1200);
  expect([await sends(page), await lastState(page)]).toEqual([0, "unsaved"]);
  await page.evaluate(() => (window as any).saving.saveNow());
  expect([await stored(page), await lastState(page)]).toEqual(["one\ntwo\nmine", "saved"]);
});

test("another's change is kept and named, and the own text stays", async ({ page }) => {
  await mount(page);
  await somebodyElse(page, "one\ntheirs\n");
  await type(page, "mine");
  await expect(line(page)).toContainText("Aki changed this file");
  expect(await stored(page)).toBe("one\ntheirs\n");
  expect(await page.evaluate(() => (window as any).editor.getValue())).toBe("one\ntwo\nmine");
});

test("comparing shows both texts, and the own side can be saved", async ({ page }) => {
  await mount(page);
  await somebodyElse(page, "one\ntheirs\n");
  await type(page, "mine");
  await line(page).getByRole("button", { name: "Compare" }).click();
  const comparison = page.locator("dialog.stx-app-file-saving__compare");
  await expect(comparison.locator(".line-insert").first()).toBeVisible();
  await expect(comparison.locator(".line-delete").first()).toBeVisible();
  await comparison.getByRole("button", { name: "Save my side" }).click();
  await expect.poll(() => stored(page)).toBe("one\ntwo\nmine");
  await expect(line(page)).toBeHidden();
});

test("after destroy the line is gone and typing saves nothing", async ({ page }) => {
  await mount(page);
  await page.evaluate(() => (window as any).saving.destroy());
  await type(page, "mine");
  await page.waitForTimeout(1200);
  await expect(line(page)).toHaveCount(0);
  expect(await sends(page)).toBe(0);
});
