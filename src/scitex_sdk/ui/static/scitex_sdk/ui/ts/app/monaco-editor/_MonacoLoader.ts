/**
 * Monaco Loader — scitex-ui
 * Single entry point for Monaco initialization.
 * Imports monaco-editor npm package, sets up workers, registers languages.
 *
 * Side-effect module: importing this file initializes Monaco globally.
 */

import * as monaco from "monaco-editor";
import "monaco-editor/min/vs/editor/editor.main.css";

import { MONACO_QUIET_OPTIONS } from "./_MonacoDefaults";
import { registerCustomLanguages } from "./_MonacoLanguages";

// ── Worker environment ───────────────────────────────────────────────
//
// We ship no web worker files. Monaco computes the differences for a diff
// editor in its "editorWorkerService" worker; when making that one FAILS, it
// does the work in the page instead. A worker that never answers would leave
// every comparison empty. The language workers (ts, json, css, html) have no
// such fallback, so they get a silent one.

interface FakeWorker {
  postMessage: () => void;
  terminate: () => void;
  addEventListener: () => void;
  removeEventListener: () => void;
}

function createFakeWorker(): FakeWorker {
  return {
    postMessage: () => {},
    terminate: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
  };
}

(self as any).MonacoEnvironment = {
  getWorker(_moduleId: string, label: string): FakeWorker {
    if (label === "editorWorkerService") {
      throw new Error("No web worker here: Monaco works in the page");
    }
    return createFakeWorker();
  },
};

// ── Initialize ───────────────────────────────────────────────────────

registerCustomLanguages(monaco);

// The same service also offers word suggestions, links and marks on unusual
// characters. They stay off in an editor that does not ask for them, also in
// one an app makes with `monaco.editor.create` itself.
monaco.editor.onDidCreateEditor((editor) => {
  // After the constructor: the editor cannot take options before.
  queueMicrotask(() => {
    const asked = new Set(Object.keys((editor as any).getRawOptions()));
    const quiet = Object.entries(MONACO_QUIET_OPTIONS);
    editor.updateOptions(
      Object.fromEntries(quiet.filter(([name]) => !asked.has(name))),
    );
  });
});

(window as any).monaco = monaco;
(window as any).monacoReady = true;
(window as any).monacoLoaded = true;
window.dispatchEvent(new Event("monaco-ready"));

// ── Exports ──────────────────────────────────────────────────────────

export { monaco };

/**
 * Wait for Monaco to be available on window.
 * Resolves immediately if already loaded.
 */
export function waitForMonaco(): Promise<typeof monaco> {
  return new Promise((resolve) => {
    if ((window as any).monaco) {
      resolve(monaco);
      return;
    }

    const handler = () => {
      setTimeout(() => resolve(monaco), 50);
    };
    window.addEventListener("monaco-ready", handler, { once: true });

    // Polling fallback
    let attempts = 0;
    const check = () => {
      attempts++;
      if ((window as any).monaco) {
        resolve(monaco);
      } else if (attempts < 100) {
        setTimeout(check, 100);
      } else {
        throw new Error("[MonacoLoader] Monaco failed to load after 10s");
      }
    };
    check();
  });
}
