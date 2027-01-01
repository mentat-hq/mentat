import { render } from "@solidjs/web";
import { Show } from "solid-js";
import { byId, watch } from "../../shared/dom";
import { isChord } from "../../shared/Keycap";
import type { Mode } from "../events";
import { post, save, saved } from "../host";
import { addNote } from "../chat";
import { isFirst } from "../first";
import { closeSplit } from "../jobs";
import { emptyChat, submitTask } from "../run";
import { ovPending, put, s, v } from "../store";
import { addPendingImage, findStarter, runStarter } from "./Attach";
import { renderLive } from "./LiveLine";
import { log } from "./Log";
import { fitModel } from "./ModelMenu";
import { setMode } from "./ModeStrip";
import { postSteer, RemoveIcon, unsteer } from "./QueueBar";
import { sentByHand } from "../fresh";

// The input: sending and stopping, slash commands, the quote above it, recall with Up and Down, and its size.

const { renderMarkdown, ownWords } = window.mentatMd;
export const input = byId("input", HTMLTextAreaElement);
export const card = byId("composerCard");
/** The bottom zone the card sits in, with the mode strip and the model's name. */
export const wrap = card.parentElement ?? card;
const sendBtn = byId("sendBtn"), stopBtn = byId("stopBtn"), quoteBar = byId("quoteBar");

// ---- size ----

// The input is one row (add, text, send) while the text fits on one line. Longer text, or an image, takes the full
// width above the buttons and grows a line at a time, up to 8 lines or 40% of the panel, then scrolls inside.
export function fitInput(): void {
  const top = input.scrollTop, logTop = log.scrollTop;
  const atEnd = log.scrollHeight - logTop - log.clientHeight < 40;
  // Always measured at the one-row width, so the layout never flips back and forth on the same text.
  card.classList.add("slim");
  input.classList.remove("capped");
  input.style.height = "";
  const line = parseFloat(getComputedStyle(input).lineHeight);
  const above = !!s.quote || s.pendingImages.length > 0;  // anything above the text needs the two-row layout
  if (above || (input.value && input.scrollHeight >= input.clientHeight + line / 2)) {
    card.classList.remove("slim");
    input.style.height = "0px";
    const cs = getComputedStyle(input), pad = parseFloat(cs.paddingTop) + parseFloat(cs.paddingBottom);
    // On the new chat screen the box starts in the middle and grows down, so what is under it is its room.
    const box = card.getBoundingClientRect(), at = input.getBoundingClientRect();
    const room = s.welcome ? window.innerHeight - at.top - (box.bottom - at.bottom) - (wrap.getBoundingClientRect().bottom - box.bottom) : Infinity;
    const cap = Math.floor(Math.max(line + pad, Math.min(8 * line + pad, window.innerHeight * 0.4, room)));
    const full = input.scrollHeight;
    input.classList.toggle("capped", full > cap + 1);
    input.style.height = Math.min(full, cap) + "px";
    input.scrollTop = top;
  }
  // Measuring resizes the chat for a moment, which can move it. A chat at its end stays there: a taller input never
  // covers the last reply.
  log.scrollTop = atEnd ? log.scrollHeight : logTop;
}
// Typed words move along when mentat's tab closes or opens: the extension gives them to the next page.
// At once, not on a timer: a page of VS Code gets its timers up to a second late, and what the tab knew went with it.
let told = "", telling = false;
function tellDraft(): void {
  telling = false;
  const text = isFirst() ? "" : input.value;
  if (text !== told) post({ type: "draft", text: told = text });
}
export function syncSendState(): void {
  if (!telling) { telling = true; queueMicrotask(tellDraft); }  // after the caller is done with the box
  const ready = input.value.trim().length > 0 || s.pendingImages.length > 0;
  sendBtn.classList.toggle("ready", ready);
  if (ready !== s.drafting) put((x) => { x.drafting = ready; });
  fitInput();
}
/** Panel or split resized, or shown again. A frame later, because fitting resizes the card being observed. */
function refitOnResize(): void {
  let w = 0, h = 0;
  const refit = () => requestAnimationFrame(() => {
    if (card.clientWidth === w && window.innerHeight === h) return;
    w = card.clientWidth; h = window.innerHeight;
    fitInput(); fitModel();
  });
  new ResizeObserver(refit).observe(card);
  window.addEventListener("resize", refit);
}

// ---- text ----

// The empty box. Until this workspace has a first chat, the new chat screen shows one fixed hint there. saved().chats is
// the last answer known, so a reload shows the right text at once.
const PLACEHOLDER = input.placeholder;
export function syncHint(): void {
  input.placeholder = s.incognito ? "Ghost chat" : s.welcome && !saved().chats ? "Try: explain this project" : PLACEHOLDER;
}
// When the person began to type what is in the box. 0: it is empty, or some of it was put there.
let began = 0, placed = false;
function typing(e: Event): void {
  if (!input.value) { began = 0; placed = false; }
  else if (e instanceof InputEvent && e.inputType.startsWith("history")) place(input.value);  // undo brings back older words
  else if (!placed) began ||= performance.now();
}
/** Sets the box to text that nobody typed just now. */
function place(text: string): void { input.value = text; began = 0; placed = !!text; }
/** Puts text in the input: "add" on a new line after what is there. */
export function setInput(text: string, add = false): void {
  place((add && input.value ? input.value + "\n" : "") + text);
  syncSendState();
}

// Up/Down recall, open chat only, in memory. at === prompts.length: the input is not a recalled prompt.
const prompts: string[] = [];
let at = 0, draft = "";
const recalled = () => at < prompts.length && input.value === prompts[at];
export function remember(text: string): void {
  if (text && text !== prompts.at(-1)) prompts.push(text);
  at = prompts.length;
  draft = "";
  if (text && !text.startsWith("/") && !s.incognito) save({ chats: true });
}
export function forgetPrompts(): void { prompts.length = 0; at = 0; draft = ""; }
/** A recalled prompt gives way to the draft it replaced. */
export function restoreDraft(): void { if (recalled()) setInput(draft); }
function recallPrompt(e: KeyboardEvent): void {
  if (e.shiftKey || e.ctrlKey || e.altKey || e.metaKey || e.isComposing) return;
  const from = input.selectionStart, to = input.selectionEnd, len = input.value.length;
  const atEnd = from === len && to === len;
  if (e.key === "ArrowUp") {
    if (!prompts.length || !((recalled() && atEnd) || to === 0)) return;
    if (!recalled()) {
      // A recalled prompt the person emptied keeps the earlier draft; anything they typed becomes the draft.
      if (input.value || at === prompts.length) draft = input.value;
      at = prompts.length;
    }
    e.preventDefault();
    if (at === 0) return;
    at--;
  } else {
    if (!atEnd || !recalled()) return;
    e.preventDefault();
    at++;
  }
  place(prompts[at] ?? draft);
  input.setSelectionRange(input.value.length, input.value.length);
  input.scrollTop = input.scrollHeight;
  syncSendState();
}

// ---- the quote: it waits above the input and goes out as "> " lines before the typed text ----

const MAX_QUOTE = 600;
/** code: the text is from a code block, so it goes out as one and keeps its lines. */
export function setReplyQuote(text: string, code = false): void {
  const own = code ? text : ownWords(text) || text.trim();  // a quote inside the quoted message is left out
  const cut = own.length > MAX_QUOTE ? own.slice(0, MAX_QUOTE).trimEnd() + "\u2026" : own;
  put((x) => { x.quote = code && !cut.includes("```") ? "```\n" + cut + "\n```" : cut; });
  syncSendState();
  if (own) input.focus();
}
function takeQuote(text: string): string {
  if (!s.quote) return text;
  const out = s.quote.split("\n").map((l) => ("> " + l).trimEnd()).join("\n") + (text ? "\n\n" + text : "");
  setReplyQuote("");
  return out;
}
/** Markdown as one plain line. */
function oneLine(md: string): string {
  const t = document.createElement("template");
  t.innerHTML = renderMarkdown(md, false);
  for (const e of t.content.querySelectorAll(".code-header")) e.remove();
  return (t.content.textContent ?? "").replace(/\s+/g, " ").trim();
}
const Quote = () => <Show when={s.quote}>
  <div class="md-quote">{oneLine(s.quote)}</div>
  <button data-tip="Remove quote" aria-label="Remove quote" onClick={() => { setReplyQuote(""); input.focus(); }}><RemoveIcon /></button>
</Show>;

// ---- send and stop ----

const INIT = "Inspect this repository (structure, stack, build/test commands, key conventions) and write a concise .mentat/rules.md file (under 40 lines) so future sessions start grounded.";

/** A slash command does its work here; false: the text is a message. */
function slashCommand(text: string): boolean {
  const cmd = text.toLowerCase();
  switch (cmd) {
    case "/plan": case "/act":
      setInput("");
      setMode(cmd === "/plan" ? "ask" : "edit");  // the same as the buttons: it ends Hands-off and Auto
      return true;
    case "/init": place(INIT); sendTask("", true); return true;
  }
  const slash = /^\/([a-z0-9][a-z0-9-]*)(?:\s+([^]*))?$/i.exec(text);
  const starter = slash?.[1] && findStarter(slash[1].toLowerCase());
  if (starter && starter.prompt !== "/init") { runStarter(starter, (slash[2] || "").trim(), true); return true; }
  switch (cmd) {
    case "/undo": case "/rollback": case "/clear": case "/stats": case "/update":
      setInput("");
      if (cmd === "/clear" && s.busy) { addNote("stays" + Date.now(), "A worker is running: stop it first."); return true; }  // as the agent says it
      // First the message: the new screen's list must hold the chat being left.
      post({ type: cmd === "/undo" ? "undo" : cmd === "/rollback" ? "rollback" : cmd === "/clear" ? "clear" : cmd === "/stats" ? "stats" : "update" });
      if (cmd === "/clear") emptyChat(true);
      return true;
  }
  return false;
}

/** Which waiting card the message is for, so that a typed "yes" or an answer reaches it: the only open one, and only when
 *  its first letter was typed after they could have read it. null: a card waits and this isn't for it. undefined: none waits. */
export type CardFor = string | null | undefined;
export const READ_MS = 1000;
function typedFor(plain: boolean): CardFor {
  const open = ovPending(), card = open[0];
  if (!card) return undefined;
  return plain && open.length === 1 && began > card.waits.shown + READ_MS ? card.ev.id : null;
}

/** The agent's own code answers it (commands.on_page), so it is no answer to a card and no note to a run. */
export const isWafer = (text: string, imgs: string[]): boolean => !imgs.length && /^\/wafer(?:\s|$)/i.test(text);

let queueIds = Date.now();  // a panel that opens later goes on with this one's queue
/** ctx: context the host adds ("file", "problems"). expanded: the text stands for a slash command already remembered. */
export function sendTask(ctx = "", expanded = false): void {
  const text = input.value.trim(), imgs = [...s.pendingImages];
  if (!text && !imgs.length) return;
  if (!expanded) remember(text);  // as typed: a slash command, not the prompt it stands for
  if (text && !imgs.length && slashCommand(text)) return;
  sentByHand();
  const wafer = isWafer(text, imgs);
  const re = typedFor(!wafer && !ctx && !expanded && !imgs.length && !s.quote);
  const out = wafer ? text : takeQuote(text);
  put((x) => { x.pendingImages = []; });
  setInput("");
  if (s.busy && !s.hasOrchestrator) {
    const id = ++queueIds;
    put((x) => { x.queuedTasks.push({ id, text: out, images: imgs, mode: wafer ? "after" : "steer", sent: false }); });
    if (!s.stopping && !wafer) postSteer(id, re);
    return;
  }
  submitTask(out, imgs, ctx, re);
}
export function stopRun(): void {
  if (!s.busy) return;
  // Take steer messages back first so the agent doesn't run them after the stop; they stay queued, paused.
  for (const id of s.queuedTasks.map((t) => t.id)) unsteer(id);
  put((x) => { x.stopping = true; x.queuePaused = x.queuedTasks.length > 0; });
  renderLive();
  post({ type: "stop" });
}

// ---- keys and paste ----

const NEXT: Record<Mode, Mode> = { ask: "edit", edit: "auto", auto: "ask", "hands-off": "ask" };
export const nextMode = (): void => setMode(NEXT[s.curMode]);
const AGAIN = 600;  // ms
let handed = -Infinity;
/** The keyboard comes here from something that goes away. The Enter that ended that, held or pressed twice, sends no draft. */
export function takeKeys(): void { handed = performance.now(); input.focus({ preventScroll: true }); }
function onKey(e: KeyboardEvent): void {
  if (e.key === "Tab" && e.shiftKey) { e.preventDefault(); nextMode(); return; }
  if (isChord(e) && !s.drafting) return;  // nothing to send: it is for a card (acceptKey)
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!e.repeat && performance.now() - handed > AGAIN) sendTask(); }
  if (e.key === "Escape") {
    if (s.splitJob && document.body.matches(".side-open:not(.fv-open)")) closeSplit(); else stopRun();
  }
  if (e.key === "ArrowUp" || e.key === "ArrowDown") recallPrompt(e);
}
function onPaste(e: ClipboardEvent): void {
  for (const item of e.clipboardData?.items ?? []) {
    if (!item.type.startsWith("image/")) continue;
    e.preventDefault();
    const file = item.getAsFile();
    if (!file) continue;
    const reader = new FileReader();
    reader.onload = () => {
      const b64 = String(reader.result || "").split(",").pop();
      if (b64) void addPendingImage(b64);
    };
    reader.readAsDataURL(file);
  }
}

export function mountComposer(): void {
  render(() => <Quote />, quoteBar);
  watch(() => !!s.quote, (on) => { quoteBar.classList.toggle("has", on); });
  watch(() => s.busy, (on) => { sendBtn.style.display = on ? "none" : "inline-flex"; stopBtn.style.display = on ? "inline-flex" : "none"; });
  sendBtn.onclick = () => sendTask();
  stopBtn.onclick = () => stopRun();
  input.addEventListener("input", (e) => { typing(e); syncSendState(); });
  input.addEventListener("keydown", onKey);
  input.addEventListener("paste", onPaste);
  refitOnResize();
}
