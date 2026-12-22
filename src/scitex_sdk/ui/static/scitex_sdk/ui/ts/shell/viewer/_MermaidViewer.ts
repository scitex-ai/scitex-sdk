/**
 * MermaidViewer - Fetches .mmd file content and renders as a Mermaid diagram.
 *
 * Ported from scitex-cloud's workspace-viewer/viewers/MermaidViewer.ts.
 * Uses ViewerAdapter for file content fetching.
 */

import { escapeHtml } from "../../utils/escape-html";
import type { Viewer, ViewerAdapter } from "./types";

export class MermaidViewer implements Viewer {
  private abortController: AbortController | null = null;

  async render(
    container: HTMLElement,
    filePath: string,
    adapter: ViewerAdapter,
  ): Promise<void> {
    container.innerHTML =
      '<div style="color:#888; padding:10px;">Loading diagram...</div>';
    this.abortController = new AbortController();

    let code: string;
    try {
      const result = await adapter.readFile(filePath);
      code = (result.content ?? "").trim();
    } catch (err: any) {
      if (err.name === "AbortError") return;
      container.innerHTML = `<div style="color:#e55; padding:10px;">Failed to load: ${escapeHtml(filePath)}</div>`;
      return;
    }

    if (!code) {
      container.innerHTML =
        '<div style="color:#888; padding:10px;">Empty diagram file</div>';
      return;
    }

    try {
      const { default: mermaid } = await import("mermaid");
      mermaid.initialize({
        startOnLoad: false,
        theme:
          document.documentElement.getAttribute("data-theme") === "dark"
            ? "dark"
            : "default",
        securityLevel: "strict",
      });

      const id = `mmd-${Date.now()}`;
      const wrapper = document.createElement("div");
      wrapper.style.cssText = "padding:16px; overflow:auto; height:100%;";
      const diagram = document.createElement("div");
      diagram.className = "mermaid";
      diagram.id = id;
      diagram.textContent = code;
      wrapper.appendChild(diagram);

      container.innerHTML = "";
      container.appendChild(wrapper);

      await mermaid.run({ nodes: [diagram] });
    } catch (err) {
      console.error("[MermaidViewer] Render error:", err);
      container.innerHTML = `
        <div style="color:#e55; padding:10px;">
          Failed to render diagram: ${escapeHtml(err instanceof Error ? err.message : String(err))}
        </div>
      `;
    }
  }

  destroy(): void {
    this.abortController?.abort();
    this.abortController = null;
  }
}
