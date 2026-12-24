/** The parts that need no Monaco: for an app with an editor of its own. */

export { BrowserDrafts, removeOldDrafts } from "./_BrowserDrafts";
export { ChangedFileLine } from "./_ChangedFileLine";
export type { ChangedFileChoices } from "./_ChangedFileLine";
export {
  FileBusyError,
  FileChangedError,
  NO_FILE,
  SaveQueue,
  copyPath,
} from "./_SaveQueue";
export type {
  Conflict,
  Draft,
  DraftStore,
  FileServer,
  Opened,
  SaveQueueEvents,
  SaveQueueOptions,
  SaveState,
  StoredFile,
} from "./_SaveQueue";
