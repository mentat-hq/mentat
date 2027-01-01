import { render } from "@solidjs/web";
import { createStore, flush, For } from "solid-js";
import { BURST } from "../../shared/chat/icons";
import { byId, watch } from "../../shared/dom";
import type { Ev, Starter } from "../events";
import { post } from "../host";
import { put, s } from "../store";
import { isFirst } from "../first";
import { input, sendTask, setInput, syncSendState } from "./Composer";
import { fitPop } from "./ModePop";

// The + menu with the starters, pasted and picked images, and the full-size picture.

// ---- starters ----
// Defaults are this list (label 2 words max, hint = tooltip). Custom starters are markdown files in .mentat/starters/
// (repo) and ~/.mentat/starters/ (user), sent by the extension host. Order: pinned, repo, user, defaults; at most 8;
// never reordered by use. Right-click hides one. Each starter also runs as /id in chat. ctx asks the host to add
// context: "file" (active file), "problems" (VS Code diagnostics).
const SPARK = `<path d="${BURST}"/>`;
const ICONS: Record<string, string> = {
  folder: '<path d="M2 3.5h4.5l1.5 1.5H14v7.5H2z"/>',
  file: '<path d="M4 2h5l3 3v9H4zM9 2v3h3"/>',
  flask: '<path d="M6 2v4L2.8 12.2A1.2 1.2 0 0 0 3.9 14h8.2a1.2 1.2 0 0 0 1.1-1.8L10 6V2M5 2h6"/>',
  branch: '<circle cx="4.5" cy="4" r="1.6"/><circle cx="4.5" cy="12" r="1.6"/><circle cx="11.5" cy="8" r="1.6"/><path d="M4.5 5.6v4.8M6 4.3c3 .3 4 1.5 4.3 2.4"/>',
  doc: '<path d="M3 2.5h7.5L13 5v8.5H3zM5.5 7h5M5.5 9.5h5"/>',
  search: '<circle cx="7" cy="7" r="4.2"/><path d="M10.2 10.2 14 14"/>',
  wrench: '<path d="M10.5 2.5a3 3 0 0 0-2.8 4L2.5 11.7l1.8 1.8 5.2-5.2a3 3 0 0 0 4-2.8l-1.7 1.2-1.6-.4-.4-1.6z"/>',
  check: '<path d="M3 8.5 6.2 11.5 13 4.5"/>',
  commit: '<circle cx="8" cy="8" r="2.6"/><path d="M1.5 8h3.9M10.6 8h3.9"/>',
  spark: SPARK,
  ghost: '<path d="M2.5 14V7.5a5.5 5.5 0 0 1 11 0V14c-.9.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0z" fill="currentColor" fill-opacity=".16"/><ellipse cx="6" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none"/><ellipse cx="10" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none"/>',
};
const DEFAULTS: Starter[] = Object.entries<Omit<Starter, "id">>({
  explain: { label: "Explain project", hint: "Map the codebase", icon: "folder", prompt: "Summarize this project's structure and how the main pieces fit together." },
  "explain-file": { label: "Explain file", hint: "The file open in the editor", icon: "file", ctx: "file", prompt: "Explain what the active file does, its main parts, and how it fits into the project." },
  "fix-problems": { label: "Fix problems", hint: "Errors and warnings from VS Code", icon: "wrench", ctx: "problems", prompt: "Fix these problems reported by VS Code. Change as little as possible." },
  "fix-tests": { label: "Fix tests", hint: "Run the tests, fix failures", icon: "flask", prompt: "Run the tests and fix any failures." },
  "write-tests": { label: "Write tests", hint: "Tests for the open file", icon: "check", ctx: "file", prompt: "Write focused tests for the active file, using the project's existing test style, and run them." },
  review: { label: "Review changes", icon: "branch", prompt: "Review my uncommitted changes (git diff) for bugs and risks." },  // its hint counts the files
  "commit-message": { label: "Draft commit", hint: "Commit message only; doesn't commit", icon: "commit", prompt: "Write a commit message for my uncommitted changes (git diff): a short summary line, then a few bullet points. Don't commit." },
  rules: { label: "Project rules", hint: "Write .mentat/rules.md", icon: "doc", prompt: "/init" },
}).map(([id, c]) => ({ id, ...c }));
const MAX_STARTERS = 8;
const [st, setSt] = createStore<{ custom: Starter[]; hidden: string[]; pinned: string[]; dirty: number }>({ custom: [], hidden: [], pinned: [], dirty: 0 });

function allStarters(): Starter[] {
  // Pinned from the mentat menu (in pin order), pinned in its file, repo, user, default.
  const pin = (c: Starter) => { const k = st.pinned.indexOf(c.id); return k >= 0 ? k : c.pin ? 999 : -1; };
  const rank = (c: Starter) => (pin(c) >= 0 ? pin(c) : c.source === "repo" ? 1001 : c.source === "user" ? 1002 : 1003);
  const seen = new Set<string>();
  return [...st.custom, ...DEFAULTS].sort((a, b) => rank(a) - rank(b)).filter((c) => !seen.has(c.id) && seen.add(c.id));
}
export const findStarter = (id: string): Starter | undefined => allStarters().find((c) => c.id === id);
/** typed: it was sent as "/id text", which is what recall remembers. */
export function runStarter(c: Starter, extra: string, typed = false): void {
  if (c.prompt === "/init") { setInput("/init"); sendTask(); return; }
  setInput(c.prompt + (extra ? "\n\n" + extra : ""));
  sendTask(c.ctx || "", typed);
}
export function onStarters(ev: Ev<"starters">): void { setSt((x) => { x.custom = ev.items ?? []; x.hidden = ev.hidden ?? []; x.pinned = ev.pinned ?? []; }); flush(); }
export function onStartersMenuRequest(): void {
  post({ type: "starters_menu", items: allStarters().map((c) => ({ id: c.id, label: c.label, source: c.source || "default", hint: c.hint || "", pin: !!c.pin, file: c.file || "" })) });
}
export function onRepoHints(ev: Ev<"repo_hints">): void { setSt((x) => { x.dirty = Number(ev.dirtyCount) || 0; }); flush(); }

function pick(c: Starter): void {
  const typed = isFirst() ? "" : input.value;
  runStarter(c, typed.trim());  // like "/id text": what was already typed goes along, but not the demo's message
  if (c.prompt === "/init" && typed) setInput(typed);  // it takes no text, so the draft stays
}
const StarterBtn = (p: { c: Starter }) => {
  const hint = () => p.c.hint || (p.c.id !== "review" || p.c.source ? "" : st.dirty ? st.dirty + " uncommitted file" + (st.dirty === 1 ? "" : "s") : "Check the git diff");
  return <button class="starter" data-starter={p.c.id} data-tip={(hint() ? hint() + " · " : "") + "/" + p.c.id}
    onClick={() => pick(p.c)} onContextMenu={(e) => { e.preventDefault(); post({ type: "hide_starter", id: p.c.id }); }}>
    <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" innerHTML={ICONS[p.c.icon || ""] ?? SPARK} />
    <span class="s-label">{p.c.label}</span>
  </button>;
};
const Starters = () => <For each={allStarters().filter((c) => !st.hidden.includes(c.id)).slice(0, MAX_STARTERS)} keyed={(c) => c.id}>{(c) => <StarterBtn c={c()} />}</For>;

// ---- images: shown like the Claude app (thumbnail in the bubble, click to enlarge), resized before sending ----
export function imgSrc(b64: string): string { return (b64.startsWith("/9j/") ? "data:image/jpeg;base64," : "data:image/png;base64,") + b64; }
const lightbox = byId("lightbox");
export function openLightbox(src: string): void {
  const im = lightbox.querySelector("img");
  if (im) im.src = src;
  lightbox.classList.add("open");
}
const MAX_SIDE = 1568, MAX_B64 = 2500000;
/** Big screenshots cost thousands of context tokens: the longest side goes down to MAX_SIDE. */
async function fitImage(b64: string): Promise<string> {
  const im = new Image();
  const loaded = new Promise<boolean>((done) => { im.onload = () => done(true); im.onerror = () => done(false); });
  im.src = imgSrc(b64);
  if (!(await loaded)) return b64;
  const w = im.naturalWidth, h = im.naturalHeight, k = Math.min(1, MAX_SIDE / Math.max(w, h));
  if (k >= 1 && b64.length < MAX_B64) return b64;
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(w * k)); c.height = Math.max(1, Math.round(h * k));
  c.getContext("2d")?.drawImage(im, 0, 0, c.width, c.height);
  let out = c.toDataURL("image/png");
  if (out.length > MAX_B64) out = c.toDataURL("image/jpeg", 0.88);
  return out.split(",")[1] || b64;
}
export async function addPendingImage(b64: string): Promise<void> {
  const img = await fitImage(b64);
  put((x) => { x.pendingImages.push(img); });
  syncSendState();
}
function dropImage(at: number): void { put((x) => { x.pendingImages.splice(at, 1); }); syncSendState(); }
const Images = () => <For each={s.pendingImages} keyed={false}>{(b, i) => <span class="img-chip">
  <img src={imgSrc(b())} alt="pasted image" role="button" tabindex="0" onClick={() => openLightbox(imgSrc(b()))}
    onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openLightbox(imgSrc(b())); } }} /><button data-tip="Remove image" aria-label="Remove image" onClick={() => dropImage(i)}>×</button>
</span>}</For>;

// ---- the + menu ----
export const ctxMenu = byId("ctxMenu");
const plus = byId("addCtxBtn");
/** Closed with a key, from inside: the keyboard goes back to the + button. */
function closeMenu(e: UIEvent): void {
  if (!e.detail && ctxMenu.contains(document.activeElement)) plus.focus();
  ctxMenu.classList.remove("open");
}

export function mountAttach(): void {
  render(() => <Starters />, byId("startersMenu"));
  const bar = byId("imgBar");
  render(() => <Images />, bar);
  watch(() => s.pendingImages.length > 0, (on) => { bar.classList.toggle("has", on); });
  lightbox.onclick = () => lightbox.classList.remove("open");
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") lightbox.classList.remove("open"); });
  plus.onclick = (e) => {
    e.stopPropagation();
    if (!ctxMenu.classList.toggle("open")) return;
    fitPop(ctxMenu);
    if (!e.detail) [...ctxMenu.querySelectorAll("button")].find((b) => b.offsetWidth)?.focus();  // pressed with a key: Tab goes on in the menu
  };
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMenu(e); });
  document.addEventListener("click", closeMenu);  // a click on one of its rows too
  byId("addFileBtn").onclick = () => post({ type: "attach_context", selectionOnly: false });
  byId("addSelBtn").onclick = () => post({ type: "attach_context", selectionOnly: true });
  byId("pickFileBtn").onclick = () => post({ type: "pick_file" });
  byId("addDiffBtn").onclick = () => post({ type: "attach_diff" });
  byId("pickImgBtn").onclick = () => post({ type: "pick_image" });
}
