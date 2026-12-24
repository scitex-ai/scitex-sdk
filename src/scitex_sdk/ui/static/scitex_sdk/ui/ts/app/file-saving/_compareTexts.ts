/**
 * Theirs and mine side by side (one below the other on a phone). The own side
 * can be changed, so the person puts the two together here and saves.
 */

import { MonacoDiffEditor, type MonacoEditor } from "../monaco-editor";
import { fileSavingText as text, type FileSavingWord } from "./_strings";

const CLS = "stx-app-file-saving";
const NARROW_PX = 768;

export interface Compared {
  /** The own side as it is when the window closes. */
  mine: string;
  save: boolean;
}

/** `container` is where the window is put: it takes its colours from there. */
export async function compareTexts(
  editor: MonacoEditor,
  theirs: string,
  mine: string,
  container: HTMLElement = document.body,
): Promise<Compared> {
  const dialog = document.createElement("dialog");
  dialog.className = `${CLS}__compare`;
  dialog.setAttribute("aria-label", text("compareTitle"));
  const head = document.createElement("div");
  head.className = `${CLS}__compare-head`;
  const names = document.createElement("div");
  names.className = `${CLS}__compare-names`;
  names.append(label("theirs"), label("mine"));
  head.append(label("compareTitle", "h3"), label("legend", "p"), names);
  const host = document.createElement("div");
  host.className = `${CLS}__compare-editor`;
  const actions = document.createElement("div");
  actions.className = `${CLS}__compare-actions`;
  const back = button("back");
  const save = button("saveThis", "btn-primary");
  actions.append(back, save);
  dialog.append(head, host, actions);
  container.appendChild(dialog);
  dialog.showModal();

  const diff = new MonacoDiffEditor({
    container: host,
    original: theirs,
    modified: mine,
    language: editor.getEditor()?.getModel()?.getLanguageId() ?? "plaintext",
    readOnly: false,
    renderSideBySide: window.innerWidth > NARROW_PX,
    theme: null,
  });
  await diff.initialize();
  diff.getDiffEditor().updateOptions({
    useInlineViewWhenSpaceIsLimited: false,
    originalEditable: false,
    ignoreTrimWhitespace: false,
    renderOverviewRuler: false,
    wordWrap: "on",
    diffWordWrap: "on",
  });
  const own = diff.getDiffEditor().getModifiedEditor();
  own.focus();

  return new Promise((resolve) => {
    const finish = (saved: boolean) => {
      const result = { mine: own.getValue(), save: saved };
      diff.destroy();
      dialog.close();
      dialog.remove();
      resolve(result);
    };
    back.addEventListener("click", () => finish(false));
    save.addEventListener("click", () => finish(true));
    dialog.addEventListener("cancel", (event) => {
      event.preventDefault();
      finish(false);
    });
  });
}

function label(word: FileSavingWord, tag = "span"): HTMLElement {
  const element = document.createElement(tag);
  element.textContent = text(word);
  return element;
}

function button(word: FileSavingWord, more = ""): HTMLButtonElement {
  const element = document.createElement("button");
  element.type = "button";
  element.className = `${CLS}__btn btn ${more}`.trim();
  element.dataset.choice = word;
  element.textContent = text(word);
  return element;
}
