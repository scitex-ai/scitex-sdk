/** Names and messages from elsewhere stay text in the chat, the trees and the inspector. */
import { beforeEach, describe, expect, it } from "vitest";
import { processStream } from "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/shell/chat/_stream-handler";
import { ConfigMode } from "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/shell/chat/_config-mode";
import { PackageDocsSidebar } from "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/app/package-docs-sidebar/_PackageDocsSidebar";
import { renderError } from "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/app/file-browser/_FileTreeRenderer";
import { LabelRenderer } from "../../../../src/scitex_sdk/ui/static/scitex_sdk/ui/ts/utils/_element-inspector/_LabelRenderer";

const NAMES = ["<img src=x onerror=f()>.csv", 'x" onmouseover="f()" y="', "a &amp; b's <b>.csv"];

function added(root: Element): string[] {
  return [...root.querySelectorAll("*")].flatMap((element) => [
    ...(["IMG", "B"].includes(element.tagName) ? [element.tagName] : []),
    ...[...element.attributes].map(({ name }) => name).filter((name) => name.startsWith("on") && name !== "onclick"),
  ]);
}

async function shownInChat(path: string): Promise<HTMLElement> {
  const line = `data: ${JSON.stringify({ type: "file_ops", ops: [{ path, op: "created" }] })}\n`;
  const message = document.createElement("div");
  const context = { messagesEl: document.createElement("div"), modelBadge: null, speak() {}, autoSpeak: false };
  await processStream(new Response(line), message, context as never);
  return message;
}

beforeEach(() => {
  document.body.innerHTML = '<div id="t"></div>';
});

describe.each(NAMES)("%s", (name) => {
  it("is shown as written when the assistant made a file", async () => {
    const message = await shownInChat(`${name}/${name}`);
    expect([added(message), message.textContent?.trim()]).toEqual([[], `${name}/${name}`]);
  });

  it("is shown as written in the assistant's settings", async () => {
    const root = document.querySelector<HTMLElement>("#t")!;
    const skill = { name, description: name, icon: name };
    const group = { name, display: name, icon: name, desc: name, enabled: true, tool_count: 1 };
    await new ConfigMode({ fetchSkills: async () => ({ [name]: skill }), fetchMcpPrefs: async () => [group] }).populate(root);
    const written = [...root.querySelectorAll(".ai-config-card-name")].map((element) => element.textContent);
    const keys = [root.querySelector("[data-skill]"), root.querySelector("[data-group]")];
    expect([added(root), written, keys[0]?.getAttribute("data-skill"), keys[1]?.getAttribute("data-group")]).toEqual([[], [name, name], name, name]);
  });

  it("is text in the messages of a failed load", async () => {
    const root = document.querySelector<HTMLElement>("#t")!;
    await new ConfigMode({ fetchSkills: () => Promise.reject(new Error(name)) }).populate(root);
    const settings = [added(root), root.textContent?.includes(name)];
    renderError(root, name);
    expect([settings, added(root), root.textContent?.trim()]).toEqual([[[], true], [], name]);
  });

  it("is text when the list of packages does not load", async () => {
    const before = globalThis.fetch;
    globalThis.fetch = async () => new Response("", { status: 500, statusText: "" });
    const bar = new PackageDocsSidebar({ container: "#t" });
    globalThis.fetch = () => Promise.reject(new Error(name));
    (bar as unknown as { config: { apiUrl: string } }).config.apiUrl = "/packages";
    await bar.refresh();
    globalThis.fetch = before;
    const root = document.querySelector("#t")!;
    expect([added(root), root.textContent?.trim()]).toEqual([[], name]);
  });

  it("is text as an id or a class in the inspector", () => {
    const element = document.createElement("div");
    element.id = name;
    element.className = name;
    const label = new LabelRenderer({} as never, {} as never).createLabel(element, 1)!;
    expect([added(label), label.textContent?.includes(`#${name}`)]).toEqual([[], true]);
  });
});
