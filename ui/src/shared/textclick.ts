import { closest } from "./dom";
import { byKeys } from "./typing";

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
// Tab stops on these. The mouse leaves the keyboard nowhere, as on any text, so Ctrl+Enter still reaches a card.
window.addEventListener("focusin", (e) => { if (!byKeys() && e.target instanceof HTMLElement && e.target.matches(".file-link, .img-chip img")) e.target.blur(); });
// A file link has no address, so the browser doesn't press it with Enter.
window.addEventListener("keydown", (e) => {
  if (e.key !== "Enter" || e.repeat || e.defaultPrevented || !(e.target instanceof HTMLElement) || !e.target.matches(".file-link")) return;
  e.preventDefault();
  e.target.click();
});
