import { test, expect, type Page } from "@playwright/test";
import { build } from "esbuild";
import { resolve } from "node:path";

// The Monaco components on a page BUNDLED from their TypeScript sources, as an
// app ships them. The page is the smallest app: two containers and `sdk`.
const entry = resolve("src/scitex_sdk/ui/static/scitex_sdk/ui/ts/app/monaco-editor/index.ts");
const page_html = `<!doctype html><html data-theme="light"><head>
  <link rel="stylesheet" href="/app.css"><style>#one,#two{width:900px;height:200px}</style></head>
  <body><div id="one"></div><div id="two"></div><script type="module" src="/app.js"></script></body></html>`;
const files = new Map<string, string>();

test.beforeAll(async () => {
  const result = await build({
    stdin: {
      contents: `import * as sdk from ${JSON.stringify(entry)}; window.sdk = sdk; window.ready = true;`,
      resolveDir: resolve("."),
    },
    bundle: true, write: false, format: "esm", outfile: "/app.js",
    loader: { ".ttf": "dataurl" }, logLevel: "error",
    nodePaths: [resolve("node_modules")],
  });
  for (const file of result.outputFiles) files.set(file.path, file.text);
});

async function mount(page: Page) {
  await page.route("http://sdk.test/**", async route => {
    const { pathname } = new URL(route.request().url());
    if (pathname === "/") return route.fulfill({ contentType: "text/html", body: page_html });
    const body = files.get(pathname);
    if (body === undefined) return route.fulfill({ status: 404 });
    await route.fulfill({ contentType: pathname.endsWith(".css") ? "text/css" : "text/javascript", body });
  });
  await page.goto("http://sdk.test/");
  await page.waitForFunction(() => (window as any).ready);
}

async function compare(page: Page, container = "one", options = {}) {
  await page.evaluate(async ([id, more]) => {
    const { MonacoDiffEditor } = (window as any).sdk;
    const diff = new MonacoDiffEditor({
      container: document.getElementById(id as string),
      original: "same\nold line\n", modified: "same\nnew line\n", ...(more as object),
    });
    (window as any).diff = diff;
    await diff.initialize();
  }, [container, options] as const);
}
const setMode = (page: Page, mode: string) => page.evaluate(value => {
  document.documentElement.setAttribute("data-theme", value);
}, mode);
// Every theme here has a background of its own.
const background = (page: Page, selector: string) => page.locator(`${selector} .monaco-editor-background`)
  .first().evaluate(element => getComputedStyle(element).backgroundColor);
const SDK_DARK = "rgb(30, 30, 30)";

test("a comparison finds, marks and shows the difference", async ({ page }) => {
  await mount(page);
  await compare(page);
  await expect.poll(() => page.evaluate(() => (window as any).diff.getHunkCount())).toBe(1);
  await expect(page.locator("#one .line-delete").first()).toBeVisible();
  await expect(page.locator("#one .line-insert").first()).toBeVisible();
  const box = await page.locator("#one .monaco-diff-editor").boundingBox();
  expect(box?.height).toBe(200);
});

test("a comparison with its toolbar fits below it and counts the changes", async ({ page }) => {
  await mount(page);
  await compare(page, "one", { enableHunkNavigation: true });
  await expect(page.locator(".diff-hunk-counter")).toHaveText("Change 1 of 1");
  const box = await page.locator("#one .monaco-diff-editor").boundingBox();
  expect(box!.height).toBeGreaterThan(100);
  expect(box!.height).toBeLessThan(200);
});

/** An app with a theme of its own, set after the shared one at each change. */
async function appWithOwnTheme(page: Page) {
  await page.evaluate(async () => {
    const { MonacoEditor, monaco } = (window as any).sdk;
    const editor = new MonacoEditor({ container: document.getElementById("one"), value: "text" });
    (window as any).editor = editor;
    await editor.initialize();
    const define = (name: string, base: string, color: string) => monaco.editor.defineTheme(name, {
      base, inherit: true, rules: [], colors: { "editor.background": color },
    });
    define("app-light", "vs", "#ddeeff");
    define("app-dark", "vs-dark", "#001122");
    new MutationObserver(() => {
      monaco.editor.setTheme(`app-${document.documentElement.getAttribute("data-theme")}`);
    }).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  });
}

test("a comparison does not overrule the app's own theme, open or closed", async ({ page }) => {
  await mount(page);
  await appWithOwnTheme(page);
  await compare(page, "two");
  await setMode(page, "dark");
  expect(await background(page, "#one")).toBe("rgb(0, 17, 34)");
  await page.evaluate(() => (window as any).diff.destroy());
  await setMode(page, "light");
  expect(await background(page, "#one")).toBe("rgb(221, 238, 255)");
});

test("a comparison can leave the theme of the page as it is", async ({ page }) => {
  await mount(page);
  await appWithOwnTheme(page);
  await setMode(page, "dark");
  await compare(page, "two", { theme: null });
  expect(await background(page, "#one")).toBe("rgb(0, 17, 34)");
});

test("editors follow the page's theme until the last one is destroyed", async ({ page }) => {
  await mount(page);
  await page.evaluate(async () => {
    const { MonacoEditor, monaco } = (window as any).sdk;
    const make = async () => {
      const editor = new MonacoEditor({ container: document.getElementById("one"), value: "text" });
      await editor.initialize();
      return editor;
    };
    (window as any).editors = [await make(), await make()];
    // An editor of the app itself, which the components do not count.
    monaco.editor.create(document.getElementById("two"), { value: "own", theme: "scitex-light" });
  });
  await page.evaluate(() => (window as any).editors[0].destroy());
  await setMode(page, "dark");
  await expect.poll(() => background(page, "#two")).toBe(SDK_DARK);
  await page.evaluate(() => (window as any).editors[1].destroy());
  await setMode(page, "light");
  await page.waitForTimeout(200);
  expect(await background(page, "#two")).toBe(SDK_DARK);
});

// What the worker service would add to an ordinary editor, now that it answers.
const extras = ".suggest-widget.visible, .detected-link, .detected-link-active, .unicode-highlight, .colorpicker-color-decoration";
const text = "measured mice （Ｂ） аbc x https://example.org #ff0000\n";

for (const kind of ["MonacoEditor", "monaco.editor.create"]) {
  test(`an ordinary editor looks as before: ${kind}`, async ({ page }) => {
    await mount(page);
    await page.evaluate(async ([name, value]) => {
      const { MonacoEditor, monaco } = (window as any).sdk;
      const container = document.getElementById("one");
      if (name === "MonacoEditor") {
        const component = new MonacoEditor({ container, value, language: "plaintext", keybindingMode: "vscode" });
        await component.initialize();
        (window as any).editor = component.getEditor();
      } else {
        (window as any).editor = monaco.editor.create(container, { value, language: "plaintext" });
      }
    }, [kind, text] as const);
    await page.evaluate(() => {
      const { editor } = window as any;
      editor.focus();
      editor.setPosition({ lineNumber: 2, column: 1 });
    });
    await page.keyboard.type("mea", { delay: 50 });
    await page.waitForTimeout(2500);
    expect(await page.evaluate(() => (window as any).editor.getValue())).toBe(text + "mea");
    await expect(page.locator(extras)).toHaveCount(0);
  });
}

test("an app that asks for links gets them", async ({ page }) => {
  await mount(page);
  await page.evaluate(() => {
    const { monaco } = (window as any).sdk;
    monaco.editor.create(document.getElementById("one"), { value: "https://example.org", links: true });
  });
  await expect(page.locator(".detected-link")).toHaveCount(1);
});
