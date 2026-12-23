// What the scripts that stay JavaScript put on the page, and what VS Code gives it.
declare function acquireVsCodeApi(): VsCodeApi;
interface VsCodeApi { postMessage(m: unknown): void; getState(): unknown; setState(s: unknown): void }

// rail.js
declare function shapeWorm(dots: HTMLCollection): void;
declare function shapeDots(dots: HTMLCollection): void;

// markdown.js
interface MentatMd {
  escHtml(s: string): string;
  renderMarkdown(md: string, streaming: boolean): string;
  ownWords(text: string): string;
  COPY_SVG: string;
  CHECK_SVG: string;
}

declare const mentatMd: MentatMd;

interface Window {
  mentatMd: MentatMd;
  __mentat: unknown;  // for scripts/uicheck: the chat, and the worker's own page
  __worker: unknown;
}
