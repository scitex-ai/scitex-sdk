import { test, expect, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { resolve, sep } from "node:path";

// The shipped bundle (js/utils/scoped-zoom.js) on a page with one registered
// surface (#graph) and an unregistered neighbour (#outside). Every zoom call
// is logged; `window.pageZoomEvents` records zoom keys/wheels the page itself
// still received (not prevented), i.e. the browser would zoom the page.
const source = resolve("src/scitex_sdk");
const ui = "/ui/static/scitex_sdk/ui";
const page_html = `<!doctype html><html><head><style>
  body{margin:0} #graph,#outside{width:300px;height:200px;margin:20px;border:1px solid}
  </style></head><body>
  <div id="graph" tabindex="0"><button id="inner">node</button><input id="editor"><div id="child" tabindex="0">child</div></div>
  <div id="outside" tabindex="0"><button id="plain">other</button></div>
  <script type="module">
    import { bindScopedZoom } from "${ui}/js/utils/scoped-zoom.js";
    window.calls = []; window.pageZoomEvents = 0; window.level = 1;
    window.bindScopedZoom = bindScopedZoom;
    const controller = new AbortController(); window.controller = controller;
    bindScopedZoom(document.getElementById("graph"), (action, point, detail) => {
      if (action === "reset" && window.level === 1 && detail.source === "escape") return false;
      window.level = action === "reset" ? 1 : window.level + (action === "in" ? 0.25 : -0.25);
      window.calls.push(action + ":" + detail.source);
    }, controller.signal);
    addEventListener("keydown", (event) => {
      if ((event.ctrlKey || event.metaKey) && "+=-0".includes(event.key) && !event.defaultPrevented) window.pageZoomEvents += 1;
    });
    addEventListener("wheel", (event) => { if (event.ctrlKey && !event.defaultPrevented) window.pageZoomEvents += 1; });
    window.escapes = 0;
    addEventListener("keydown", (event) => { if (event.key === "Escape" && !event.defaultPrevented) window.escapes += 1; });
    window.ready = true;
  </script></body></html>`;

async function mount(page: Page) {
  await page.route("http://sdk.test/**", async route => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname === "/") return route.fulfill({ contentType: "text/html", body: page_html });
    const path = resolve(source, "." + pathname);
    if (!path.startsWith(source + sep)) throw new Error("Fixture path escaped SDK");
    await route.fulfill({ contentType: "text/javascript", body: await readFile(path) });
  });
  await page.goto("http://sdk.test/");
  await page.waitForFunction(() => (window as any).ready);
}
const state = (page: Page) => page.evaluate(() => ({
  calls: (window as any).calls as string[], page: (window as any).pageZoomEvents as number,
  level: (window as any).level as number, escapes: (window as any).escapes as number,
}));

test("keyboard zoom goes to the surface under the pointer, never the page", async ({ page }) => {
  await mount(page);
  await page.hover("#inner");
  await page.keyboard.press("Control+=");
  await page.keyboard.press("Control+Minus");
  await page.keyboard.press("Control+=");
  expect(await state(page)).toMatchObject({ calls: ["in:keyboard", "out:keyboard", "in:keyboard"], page: 0, level: 1.25 });
  await page.keyboard.press("Control+0");
  expect((await state(page)).level).toBe(1);

  // Outside the surface the page receives its own zoom keys untouched.
  await page.hover("#plain");
  await page.keyboard.press("Control+=");
  await page.keyboard.press("Control+0");
  expect(await state(page)).toMatchObject({ calls: ["in:keyboard", "out:keyboard", "in:keyboard", "reset:keyboard"], page: 2 });
});

test("keyboard users: focus decides; Escape resets only when zoomed", async ({ page }) => {
  await mount(page);
  await page.keyboard.press("Tab");
  await expect(page.locator("#graph")).toBeFocused();
  await page.keyboard.press("Control+=");
  expect(await state(page)).toMatchObject({ level: 1.25, page: 0 });
  await page.keyboard.press("Escape");
  expect(await state(page)).toMatchObject({ level: 1, escapes: 0 });
  // Already at the default: Escape falls through to the app.
  await page.keyboard.press("Escape");
  expect((await state(page)).escapes).toBe(1);
  // Focus outside: nothing is intercepted.
  await page.focus("#plain");
  await page.keyboard.press("Control+=");
  await page.keyboard.press("Escape");
  expect(await state(page)).toMatchObject({ level: 1, page: 1, escapes: 2 });
});

test("Ctrl+wheel zooms the surface, not the page; plain wheel scrolls", async ({ page }) => {
  await mount(page);
  await page.hover("#inner");
  await page.keyboard.down("Control");
  await page.mouse.wheel(0, -120);
  await page.keyboard.up("Control");
  await page.hover("#plain");
  await page.keyboard.down("Control");
  await page.mouse.wheel(0, -120);
  await page.keyboard.up("Control");
  expect(await state(page)).toMatchObject({ calls: ["in:wheel"], page: 1 });
});

test("two-finger pinch inside the surface zooms it; touch-action set only there", async ({ page }) => {
  await mount(page);
  const touch = await page.evaluate(() => ({
    graph: getComputedStyle(document.getElementById("graph")!).touchAction,
    outside: getComputedStyle(document.getElementById("outside")!).touchAction,
  }));
  expect(touch).toEqual({ graph: "pan-x pan-y", outside: "auto" });
  const box = (await page.locator("#graph").boundingBox())!;
  const cx = box.x + box.width / 2, cy = box.y + box.height / 2;
  const pinchEvents = async (target: string, from: number, to: number) => page.evaluate(([selector, cx, cy, from, to]) => {
    const el = document.querySelector(selector as string)!;
    const fire = (type: string, id: number, x: number) => el.dispatchEvent(new PointerEvent(type, {
      bubbles: true, cancelable: true, pointerType: "touch", pointerId: id, clientX: x, clientY: cy as number, isPrimary: id === 1 }));
    fire("pointerdown", 1, (cx as number) - (from as number)); fire("pointerdown", 2, (cx as number) + (from as number));
    for (let step = 1; step <= 4; step++) {
      const d = (from as number) + ((to as number) - (from as number)) * step / 4;
      fire("pointermove", 1, (cx as number) - d); fire("pointermove", 2, (cx as number) + d);
    }
    fire("pointerup", 1, 0); fire("pointerup", 2, 0);
  }, [target, cx, cy, from, to]);
  await pinchEvents("#graph", 20, 60);
  const opened = await state(page);
  expect(opened.calls.length).toBeGreaterThan(0);
  expect(opened.calls.every(call => call === "in:pinch")).toBe(true);
  await pinchEvents("#graph", 60, 20);
  expect((await state(page)).calls.some(call => call === "out:pinch")).toBe(true);
});

test("abort unregisters the surface and restores the page's zoom", async ({ page }) => {
  await mount(page);
  await page.evaluate(() => (window as any).controller.abort());
  await page.hover("#inner");
  await page.keyboard.press("Control+=");
  expect(await state(page)).toMatchObject({ calls: [], page: 1 });
  expect(await page.evaluate(() => getComputedStyle(document.getElementById("graph")!).touchAction)).toBe("auto");
});


test("an unregistered hovered region wins over stale focus, and editors keep their keys", async ({ page }) => {
  await mount(page);
  await page.focus("#inner");
  await page.hover("#plain");
  await page.keyboard.press("Control+=");
  await page.hover("#editor");
  await page.keyboard.press("Control+0");
  await page.focus("#editor");
  await page.hover("#inner");
  await page.keyboard.press("Control+Minus");
  expect(await state(page)).toMatchObject({ calls: [], page: 3 });
});

test("keyboard-only nested preview owns keys and keeps its wheel and touch behavior", async ({ page }) => {
  await mount(page);
  await page.evaluate(() => {
    const child = document.getElementById("child")!;
    child.style.touchAction = "none";
    (window as any).bindScopedZoom(child, (action: string) => {
      (window as any).calls.push("child:" + action);
    }, (window as any).controller.signal, { keyboardOnly: true });
  });
  await page.hover("#child");
  await page.keyboard.press("Control+Shift+=");
  await page.keyboard.press("Control+Minus");
  await page.keyboard.press("Control+0");
  await page.keyboard.down("Control");
  await page.mouse.wheel(0, -120);
  await page.keyboard.up("Control");
  expect(await state(page)).toMatchObject({ calls: ["child:in", "child:out", "child:reset"], page: 1 });
  expect(await page.locator("#child").evaluate(child => child.style.touchAction)).toBe("none");
});
