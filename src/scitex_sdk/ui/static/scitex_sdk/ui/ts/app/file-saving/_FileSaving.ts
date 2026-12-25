/**
 * Saving the file in an editor without overwriting somebody else's change.
 *
 * Ties the save queue to a MonacoEditor, the line above the text and the page:
 * when to save, when to look for a newer text, and what each choice does. The
 * app gives what only it knows (`FileSavingOptions`).
 */

import type { MonacoEditor } from "../monaco-editor";
import { BrowserDrafts, removeOldDrafts } from "./_BrowserDrafts";
import { ChangedFileLine } from "./_ChangedFileLine";
import { SaveQueue, type FileServer, type SaveState } from "./_SaveQueue";
import { compareTexts } from "./_compareTexts";
import { fileSavingText as text } from "./_strings";

const SAVE_DEBOUNCE_MS = 800;
const LOOK_AT_MOST_EVERY_MS = 2000;

export interface FileSavingOptions {
  editor: MonacoEditor;
  /** The line is put before this element. */
  before: HTMLElement;
  /** Reads and saves one file at the app's own addresses. */
  server: FileServer;
  drafts: {
    /** Keeps this app's texts in the browser apart from others'. Never change it. */
    name: string;
    /** `person_word(user)` of the server; empty: nothing is kept. */
    person: string;
    /** Which project; paths are inside it. */
    project: string;
  };
  /**
   * "typing" (default): 0.8 s after the last key. "command": only by
   * `saveNow()`; the text is "unsaved" until then.
   */
  saveBy?: "typing" | "command";
  /** The comparison is put here and takes its colours from it; default the body. */
  container?: HTMLElement;
  onState(state: SaveState | "unsaved"): void;
  /** There is a new file `path`; `open` it when the old one is gone. */
  onCopied(path: string, open: boolean): Promise<void>;
  /** The open file is gone, and the person gave up the own text. */
  onGone(): Promise<void>;
}

export class FileSaving {
  private readonly editor: MonacoEditor;
  private readonly line: ChangedFileLine;
  private readonly queue: SaveQueue;
  private readonly byItself: boolean;
  private readonly ended = new AbortController();
  private readonly content: { dispose(): void } | undefined;
  private timer: number | null = null;
  private showing = false;
  private saving = 0;
  private lookedAt = 0;
  private opening = 0;
  /** What the line says when the newer text is shown. */
  private newerNotice = "";

  constructor(private readonly options: FileSavingOptions) {
    this.editor = options.editor;
    this.byItself = options.saveBy !== "command";
    this.line = new ChangedFileLine(
      {
        compare: () => this.compare(),
        keepCopy: () => this.keepCopy(),
        takeTheirs: () => this.takeTheirs(),
        saveAgain: () => this.saveAgain(),
      },
      this.byItself,
    );
    options.before.before(this.line.element);
    const { name, person, project } = options.drafts;
    removeOldDrafts(name);
    this.queue = new SaveQueue(
      options.server,
      new BrowserDrafts(name, person, project),
      {
        onState: (state) => this.report(state),
        onConflict: (conflict) => {
          this.stopTimer();
          this.line.showConflict(conflict);
        },
        onNewerText: (content) => {
          this.show(content, true);
          this.line.showNotice(this.newerNotice || text("newer"));
        },
      },
      { savesByItself: this.byItself },
    );
    this.content = this.editor
      .getEditor()
      ?.onDidChangeModelContent(() => this.typed());
    const { signal } = this.ended;
    window.addEventListener("focus", () => this.look(), { signal });
    window.addEventListener("pagehide", () => this.queue.keepUnsaved(), { signal });
    document.addEventListener(
      "visibilitychange",
      () => {
        if (document.visibilityState === "visible") this.look();
        else this.leavePage();
      },
      { signal },
    );
  }

  /** Something is typed that the server does not have. */
  get unsaved(): boolean {
    return this.queue.unsaved;
  }

  /**
   * Before another file is opened: save this one (with "command", keep the text
   * in the browser). False when it turns out just now that somebody else changed
   * it; then the page stays here.
   */
  async leave(): Promise<boolean> {
    const known = this.queue.inConflict;
    this.editor.setReadOnly(true); // what is typed now would be lost
    this.stopTimer();
    if (this.byItself) await this.flush();
    if (!known && this.queue.inConflict) {
      this.stay();
      return false;
    }
    this.queue.keepUnsaved();
    return true;
  }

  /** No other file is opened after all. */
  stay(): void {
    this.editor.setReadOnly(false);
  }

  /** Show `path`. Rejects when it cannot be read; nothing is open then. */
  async open(path: string): Promise<void> {
    const opening = ++this.opening;
    this.line.hide();
    let opened;
    try {
      opened = await this.queue.open(path);
    } catch (error) {
      this.queue.close();
      throw error;
    }
    if (opening !== this.opening) return; // another one was chosen meanwhile
    this.show(opened.content, false);
    this.stay();
    if (opened.restored) {
      this.line.showNotice(text(this.byItself ? "restored" : "restoredOnly"));
      if (this.byItself) void this.flush();
    }
  }

  /** What was typed until now is saved, or known not to be. For "command", nothing. */
  async settled(): Promise<void> {
    if (!this.byItself) return;
    this.stopTimer();
    if (this.queue.unsaved) await this.flush();
  }

  /** Ctrl+S, or the app's save button. */
  async saveNow(): Promise<void> {
    this.stopTimer();
    if (this.queue.unsaved) await this.flush();
    else await this.queue.look();
  }

  /** The page goes on without this editor. Unsaved text stays in the browser. */
  destroy(): void {
    this.queue.keepUnsaved();
    this.stopTimer();
    this.ended.abort();
    this.content?.dispose();
    this.line.element.remove();
  }

  // ------------------------------------------------------------------ when

  private typed(): void {
    // Showing a file's own content is not an edit; saving it back would write
    // the file on every open.
    if (this.showing) return;
    this.queue.typed(this.editor.getValue());
    this.stopTimer();
    if (!this.byItself || this.queue.inConflict) return;
    this.timer = window.setTimeout(() => {
      this.timer = null;
      void this.flush();
    }, SAVE_DEBOUNCE_MS);
  }

  private async flush(): Promise<void> {
    this.saving += 1;
    try {
      await this.queue.flush();
    } finally {
      this.saving -= 1;
    }
  }

  private report(state: SaveState): void {
    const waits = state === "saving" && !this.byItself && this.saving === 0;
    this.options.onState(waits ? "unsaved" : state);
  }

  private look(): void {
    if (Date.now() - this.lookedAt < LOOK_AT_MOST_EVERY_MS) return;
    this.lookedAt = Date.now();
    void this.queue.look();
  }

  private leavePage(): void {
    this.queue.keepUnsaved();
    if (!this.byItself) return;
    this.stopTimer();
    void this.flush();
  }

  // --------------------------------------------------------------- choices

  private async compare(): Promise<void> {
    const theirs = await this.queue.theirs();
    if (!theirs) return; // gone meanwhile, and the line says so
    const { mine, save } = await compareTexts(
      this.editor,
      theirs.content,
      this.editor.getValue(),
      this.options.container,
    );
    if (mine !== this.editor.getValue()) this.show(mine, true);
    this.queue.typed(mine);
    if (save) await this.settle(() => this.queue.saveOn(theirs, mine));
    else this.line.showAgain();
  }

  private async saveAgain(): Promise<void> {
    await this.settle(() => this.queue.saveOn(null, this.editor.getValue()));
  }

  /** Save after a decision; the line goes, unless it is refused again. */
  private async settle(save: () => Promise<void>): Promise<void> {
    await save();
    if (!this.queue.inConflict) this.line.hide();
  }

  private async keepCopy(): Promise<void> {
    await this.whileLocked(async () => {
      const named = (path: string) => ({ name: path.split("/").pop() || path });
      this.newerNotice = text("tookTheirs");
      const path = await this.queue.keepCopy();
      const gone = !this.queue.isOpen;
      this.line.showNotice(text(gone ? "copiedOnly" : "copied", named(path)));
      await this.options.onCopied(path, gone);
    });
  }

  private async takeTheirs(): Promise<void> {
    await this.whileLocked(async () => {
      this.newerNotice = text("tookTheirs");
      if (await this.queue.takeTheirs()) return;
      this.line.hide();
      await this.options.onGone();
    });
  }

  /** Nothing can be typed while the own text is put away. */
  private async whileLocked(action: () => Promise<void>): Promise<void> {
    this.editor.setReadOnly(true);
    try {
      await action();
    } finally {
      this.newerNotice = "";
      if (this.queue.isOpen) this.stay();
    }
  }

  private show(content: string, keepPlace: boolean): void {
    const monaco = this.editor.getEditor();
    const place = keepPlace ? monaco?.saveViewState() : null;
    this.showing = true;
    try {
      this.editor.setValue(content);
    } finally {
      this.showing = false;
    }
    if (place) monaco.restoreViewState(place);
  }

  private stopTimer(): void {
    if (this.timer !== null) window.clearTimeout(this.timer);
    this.timer = null;
  }
}
