import { test, expect, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { resolve, sep } from "node:path";

const source = resolve("src/scitex_sdk");
const ui = "/ui/static/scitex_sdk/ui";
async function mount(page: Page, theme: string, rootSize = 16) {
  await page.route("http://sdk.test/**", async route => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname === "/") {
      await route.fulfill({ contentType: "text/html", body: `<!doctype html>
        <html data-theme="${theme}"><head>
        <link rel="stylesheet" href="${ui}/css/shell/theme.css">
        <link rel="stylesheet" href="${ui}/css/app/filter-field.css">
        <style>html{font-size:${rootSize}px}body{margin:8px}</style>
        </head><body><div data-stx-filter-field data-filter-subject="agents" data-filter-id="filter"></div>
        <script type="module" src="${ui}/js/app/filter-field.js"></script></body></html>` });
      return;
    }
    const path = resolve(source, "." + pathname);
    if (!path.startsWith(source + sep)) throw new Error("Fixture path escaped SDK");
    await route.fulfill({ contentType: path.endsWith(".css") ? "text/css" : "text/javascript", body: await readFile(path) });
  });
  await page.goto("http://sdk.test/");
  await expect(page.locator("#filter")).toBeVisible();
}
test.describe("the keyboard badge", () => {
  test("stands in the field beside a keyboard", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 844 });
    await mount(page, "light");
    await expect(page.locator(".stx-filter-field__hint")).toBeVisible();
  });
  test("is hidden on a narrow page", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await mount(page, "light");
    await expect(page.locator(".stx-filter-field__hint")).toBeHidden();
  });
  test.describe("on a tablet", () => {
    test.use({ viewport: { width: 1024, height: 768 }, hasTouch: true, isMobile: true });
    test("is hidden under a finger", async ({ page }) => {
      await mount(page, "light");
      await expect(page.locator(".stx-filter-field__hint")).toBeHidden();
    });
  });
});
for (const theme of ["light", "dark"]) {
  for (const width of [1440, 390]) {
    test(`filter lifecycle and geometry: ${theme}/${width}`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await mount(page, theme);
      const input = page.locator("#filter");
      const hint = page.locator(".stx-filter-field__hint");
      await expect(input).toHaveAttribute("placeholder", "Filter agents with keywords");
      await expect(hint).toHaveText("Ctrl+K");
      await page.keyboard.press("Control+k");
      await expect(input).toBeFocused();
      await expect(hint).toHaveText("Esc");
      await input.fill("worker");
      await page.evaluate(() => {
        const input = document.querySelector('input')!;
        input.addEventListener('input', () => input.dataset.observed = input.value);
      });
      await input.press("Escape");
      await expect(input).toHaveValue("");
      await expect(input).toHaveAttribute("data-observed", "");
      await expect(input).not.toBeFocused();
      await expect(hint).toHaveText("Ctrl+K");
      await input.click();
      await expect(hint).toHaveText("Esc");
      await input.blur();
      await expect(hint).toHaveText("Ctrl+K");
      const geometry = await page.locator('[data-stx-filter-field]').evaluate(root => {
        const icon = root.querySelector('svg')!.getBoundingClientRect();
        const input = root.querySelector('input')!.getBoundingClientRect();
        const hint = root.querySelector('kbd')!;
        return { iconBeforeInput: icon.right < input.left, right: root.getBoundingClientRect().right,
          hintRight: hint.getBoundingClientRect().right, hintOpacity: getComputedStyle(hint).opacity,
          font: getComputedStyle(root.querySelector('input')!).fontSize };
      });
      expect(geometry.iconBeforeInput).toBe(true);
      expect(geometry.hintRight).toBeLessThanOrEqual(geometry.right);
      expect(geometry.hintOpacity).toBe("0.6");
      expect(geometry.font).toBe(width < 768 ? "16px" : "14px");
    });
    test(`one click on the clear button clears: ${theme}/${width}`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await mount(page, theme);
      const input = page.locator("#filter");
      await input.fill("worker");
      await input.blur();
      const box = (await input.boundingBox())!;
      await page.mouse.move(box.x + box.width - 6, box.y + box.height / 2);
      await page.mouse.down();
      await page.mouse.up();
      await expect(input).toHaveValue("");
    });
  }
}

test("mount is idempotent and destroy releases shortcut ownership", async ({ page }) => {
  await mount(page, "light", 14);
  const result = await page.evaluate(async ui => {
    const { mountFilterFields } = await import(`${ui}/js/app/filter-field.js`);
    const [first] = mountFilterFields();
    const [again] = mountFilterFields();
    const same = first === again;
    first.destroy();
    const [fresh] = mountFilterFields();
    return { same, fresh: fresh !== first, inputs: document.querySelectorAll('input').length };
  }, ui);
  expect(result).toEqual({ same: true, fresh: true, inputs: 1 });
  await page.keyboard.press("Meta+k");
  await expect(page.locator("#filter")).toBeFocused();
});
