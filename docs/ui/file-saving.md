# File saving

`@scitex/sdk/ui/file-saving` saves the file in a `MonacoEditor` so that
nobody overwrites what somebody else (a person, an AI, another tab) changed
meanwhile. It is the page's half of `scitex_sdk.file_versions`, see "Saving
without overwriting others" in `docs/project-scope-host-capabilities.md`.

A person who works alone notices nothing. Otherwise a line above the text says
who changed the file and offers: compare, keep mine as a copy, take theirs.
Text that is not saved yet stays in the browser for seven days, per account.

## What an app gives

| Option | Meaning |
|---|---|
| `editor` | the initialized `MonacoEditor` |
| `before` | the element the line is put before |
| `server` | `read(path)` and `save(path, content, expected)` at the app's own addresses |
| `drafts.name` | keeps this app's texts apart in the browser; never change it |
| `drafts.person` | `scitex_sdk.host.person_word(user)`; empty: nothing is kept |
| `drafts.project` | the project the paths belong to |
| `saveBy` | `"typing"` (default, 0.8 s after the last key) or `"command"` |
| `container` | where the comparison is put, for its colours; default the body |
| `onState(state)` | `saved`, `saving`, `unsaved` (only with `"command"`), `error`, `changed` |
| `onCopied(path, open)` | a copy was saved; open it when the old file is gone |
| `onGone()` | the open file is gone and the person gave up the own text |

`server.read` answers `null` without a file, `server.save` the new version. It
throws `FileChangedError(changedBy)` for a 409 and `FileBusyError` for a 503.
Give requests a time limit: saves wait for each other.

## Example

```ts
import "@scitex/sdk/ui/css/app/file-saving.css";
import {
  FileBusyError, FileChangedError, FileSaving,
} from "@scitex/sdk/ui/file-saving";

const url = (path: string) => `api/file/?path=${encodeURIComponent(path)}`;
const signal = () => AbortSignal.timeout(20000);

const saving = new FileSaving({
  editor,
  before: editorElement,
  server: {
    async read(path) {
      const answer = await fetch(url(path), { signal: signal() });
      if (answer.status === 404) return null;
      if (!answer.ok) throw new Error(`Read failed: ${answer.status}`);
      return answer.json(); // { content, version }
    },
    async save(path, content, expected) {
      const answer = await fetch(url(path), {
        method: "POST",
        headers: { "X-CSRFToken": csrfToken },
        body: JSON.stringify({ content, expected }),
        signal: signal(),
      });
      const body = await answer.json().catch(() => ({}));
      if (answer.status === 409) throw new FileChangedError(body.changed_by);
      if (answer.status === 503) throw new FileBusyError();
      if (!answer.ok) throw new Error(`Save failed: ${answer.status}`);
      return body.version;
    },
  },
  drafts: { name: "notes-unsaved", person: document.body.dataset.person ?? "", project },
  onState: (state) => { stateElement.textContent = words[state]; },
  onCopied: async (path, open) => { await reloadList(); if (open) await show(path); },
  onGone: () => reloadList(),
});

async function show(path: string) {
  if (await saving.leave()) await saving.open(path);
}
```

`saveNow()` is for Ctrl+S and a save button. Before something reads the file, for
example to make a PDF of it, wait for `settled()`. `destroy()` is for a page that
goes on without the editor. An app without Monaco uses the parts: `SaveQueue`,
`BrowserDrafts`, `ChangedFileLine`.

Tests: `tests/browser/file-saving.spec.ts`,
`tests/scitex_sdk/ui/vitest/file-saving-queue.test.ts`.
