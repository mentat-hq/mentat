// What the scripts that stay JavaScript put on the page, and what VS Code gives it.
declare function acquireVsCodeApi(): VsCodeApi;
interface VsCodeApi { postMessage(m: unknown): void; getState(): unknown; setState(s: unknown): void }

// rail.js
declare function shapeMarks(marks: HTMLCollection): void;

// markdown.js
interface MentatMd {
  escHtml(s: string): string;
  renderMarkdown(md: string, streaming: boolean): string;
  ownWords(text: string): string;
  addFile(path: string): void;  // one that mentat worked with in this chat: its name alone becomes a link
  setFiles(paths: string[]): void;
  setRepo(repo: { site: string; sure: boolean } | null): void;  // where PR #12 and issue #7 lead
  COPY_SVG: string;
  CHECK_SVG: string;
}

declare const mentatMd: MentatMd;

interface Window {
  /** src/app, on mentat's own page only: page/host.js offers it each message first, and asks for what isn't saved when mentat has stopped. */
  mentatPage?: { take(m: unknown): boolean; unsaved?: () => { path: string; text: string }[] };
  mentatPiece(word: string, body: ArrayBuffer): Promise<boolean>;  // page/host.js: a piece of a dropped file
  mentatLink?: (url: string) => void;  // page/host.js: a web page beside mentat
  mentatMd: MentatMd;
  __mentat: unknown;  // for scripts/uicheck: the chat, and the worker's own page
  __worker: unknown;
  mentatEditor: typeof import("./editor/editor");  // page/editor.min.js, there with the first file
  mentatTerm?: typeof import("./term/term");  // page/term.min.js, there with the first terminal
}
