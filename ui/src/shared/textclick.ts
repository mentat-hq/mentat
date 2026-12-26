import { closest } from "./dom";

export type TextMsg = { type: "open_file"; path: string; line: number } | { type: "run_in_terminal"; command: string };

/** A click on a file link, Run or Copy in rendered markdown (media/markdown.js): plain HTML, so the chat and a worker's
 *  view both read its clicks here. */
export function textClick(e: MouseEvent, post: (m: TextMsg) => void): void {
  const link = closest(e, ".file-link");
  if (link) {
    e.preventDefault();
    post({ type: "open_file", path: link.dataset.path || "", line: Number(link.dataset.line || 1) });
    return;
  }
  const btn = closest(e, ".copy-btn");
  if (!btn) return;
  const code = decodeURIComponent(btn.dataset.code || "");
  if (btn.matches(".run-code-btn")) { if (code) post({ type: "run_in_terminal", command: code }); return; }
  navigator.clipboard?.writeText(code).then(() => {
    btn.innerHTML = window.mentatMd.CHECK_SVG;
    setTimeout(() => { btn.innerHTML = window.mentatMd.COPY_SVG; }, 1200);
  });
}
