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

// chatview.js and worker.js, until shared/chat and worker/ replace them.
interface OldScroller { sync(): void; syncSoon(): void; scroll(force?: boolean): void; toLatestSoon(): void; syncJump(): void; auto: boolean; unpin(): void }
interface OldWorkerView {
  load(job: { meta: unknown; events: unknown[] }): void; event(id: number, meta: unknown, ev: unknown): void; state(): unknown; reply(text: string): void;
  reading(): boolean; live(l: { act: string; detail: string } | null): void; sync(): void; focus(): void;
}
interface OldWorkerOpts { post(m: { job: number; text: string }): void; onBack(): void; onNeeds(): void; onPopOut(id: number): void }

interface Window {
  mentatMd: MentatMd;
  mentatChat: { scroller(log: HTMLElement, opts: { rail: HTMLElement }): OldScroller };
  mentatWorker: { mount(root: HTMLElement, opts: OldWorkerOpts): OldWorkerView };
  __mentat: unknown;
}
