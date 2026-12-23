import { fmtElapsed } from "../shared/format";
import type { Action, OldMessage } from "./events";
import type { ActsSummary, ReplyItem, UserItem } from "./store";
import { add, all, itemEl, put, putItem, s, v } from "./store";
import { forgetPrompts, remember } from "./views/Composer";
import { chat, scroll } from "./views/Log";
import { setRing } from "./views/Usage";
import { clearWelcome } from "./views/Welcome";

// What the chat log holds: adding messages, cards and notes, the "replying to" line, and a restored chat.

const { renderMarkdown, ownWords } = window.mentatMd;

export function newMid(): string { return "u" + Date.now().toString(36) + Math.random().toString(36).slice(2, 7); }

/** With a quote, the rail and the job title go by the person's own words. */
export function turnLabel(text: string): string | undefined {
  return text && renderMarkdown(text, false).includes('<div class="md-quote">') ? ownWords(text) || "Quote" : undefined;
}
/** What a message says: its own words where it quotes, else its text as drawn. */
export function userText(i: UserItem): string {
  return turnLabel(i.text) || itemEl.get(i.id)?.textContent || "";
}
export function lastUserText(): string { const u = all("user").pop(); return u ? userText(u) : ""; }

/** What a reply's bar copies: the one-line ack it started with, then the answer. */
export function ownText(i: ReplyItem): string {
  const t = document.createElement("div");
  t.innerHTML = i.ack ? renderMarkdown(i.ack, false) : "";
  return [t.textContent.trim(), i.raw.trim()].filter(Boolean).join("\n\n");
}

export function addUserMsg(text: string, images: string[] = [], mid = "", at = 0): number {
  clearWelcome();
  const id = add({ k: "user", text, images, mid, at, reaction: "" });
  scroll();
  chat.sync();
  return id;
}
/** A reply that comes whole. raw: the text its bar copies, none for a line that gets no bar. */
export function addReply(html: string, raw = "", at = Date.now()): number {
  clearWelcome();
  const id = add({ k: "reply", ack: "", chips: false, body: null, html, raw, at });
  scroll();
  return id;
}
export function addError(text: string): void { clearWelcome(); add({ k: "error", text }); scroll(); }
export function addReaction(id: number, emoji: string): void { putItem(id, "user", (i) => { i.reaction = emoji; }); }

export function actionsSummary(acts: Action[] | undefined): ActsSummary | null {
  if (!acts?.length) return null;
  // mentat's own review is no command the worker ran. One that did not happen says so in its own words.
  const cmds = acts.filter((a) => a.kind !== "edit" && !a.review), edits = acts.filter((a) => a.kind === "edit");
  const bad = (xs: Action[], st: string) => xs.filter((a) => a.status === st).length;
  const parts: ActsSummary["parts"] = [];
  if (cmds.length) {
    let t = cmds.length + (cmds.length === 1 ? " command" : " commands");
    const f = bad(cmds, "failed") + bad(cmds, "timed out"), d = bad(cmds, "declined");
    if (f) t += ", " + f + " failed";
    if (d) t += ", " + d + " not run";
    parts.push({ t, bad: f + d > 0 });
  }
  if (edits.length) {
    const ok = edits.filter((a) => a.status === "ok").length;
    parts.push({ t: ok + (ok === 1 ? " edit" : " edits") + (ok < edits.length ? ", " + (edits.length - ok) + " rejected" : ""), bad: ok < edits.length });
  }
  if (acts.some((a) => a.review && a.status !== "ok")) parts.push({ t: "not reviewed", bad: true });
  const mark: Record<string, string> = { ok: "✓", failed: "✗", "timed out": "✗", declined: "–", stopped: "■" };
  const title = acts.map((a) => (a.review && a.status !== "ok" ? "– " + a.what + " (not reviewed)"
    : (mark[a.status] || "·") + " " + a.what + (a.status !== "ok" ? " (" + a.status + ")" : ""))).join("\n");
  return { parts, title };
}
export function addFoot(how: "Done" | "Stopped" | "Not finished", acts: Action[] | undefined): void {
  add({ k: "foot", text: how + " · " + new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }),
    cls: how === "Stopped" ? "stopped" : how === "Not finished" ? "unfinished" : "", acts: actionsSummary(acts) });
  scroll();
}

/** Did the person write again after this item? */
export function userAfter(id: number): boolean {
  const at = s.log.findIndex((i) => i.id === id);
  return at >= 0 && s.log.some((i, n) => n > at && i.k === "user");
}
const flashing = new WeakMap<HTMLElement, number>();
/** Scrolls to an item and marks it for a moment. */
export function jumpToAsk(id: number): void {
  const ask = itemEl.get(id);
  if (!ask?.isConnected) return;
  chat.unpin();
  ask.scrollIntoView({ behavior: "smooth", block: "center" });
  ask.classList.remove("re-flash");
  void ask.offsetWidth;  // restart the mark's fade when clicked twice
  ask.classList.add("re-flash");
  clearTimeout(flashing.get(ask));
  flashing.set(ask, window.setTimeout(() => ask.classList.remove("re-flash"), 1800));
}
/** The person's message a restored reply answers: the last one whose text starts like the saved ask. */
function findAsk(askText: string | undefined): number {
  const norm = (x: string) => x.replace(/[^\w]+/g, " ").trim().toLowerCase().slice(0, 40);  // markdown-proof
  const want = norm(askText || "");
  return (want && all("user").reverse().find((u) => norm(itemEl.get(u.id)?.textContent || "") === want)?.id) || 0;
}

/** An opened chat gets the lines of its workers back (they live as long as this panel). */
function homeJobs(ask: number, reply = 0): void {
  const mid = all("user").find((u) => u.id === ask)?.mid;
  if (!mid || !s.jobs.some((j) => j.askMid === mid)) return;
  const home = reply || addReply("");
  putItem(home, "reply", (i) => { i.chips = true; });
  put((x) => { for (const j of x.jobs) if (j.askMid === mid) { j.ask = ask; j.home = home; j.live = false; } });
}
export function clearLog(): void {
  itemEl.clear();
  put((x) => { x.log = []; });
}
export function renderHistory(messages: OldMessage[]): void {
  clearWelcome();
  clearLog();
  forgetPrompts();
  let ask = 0;  // the last message whose workers have no line yet
  for (const m of messages) {
    const content = String(m.content || "");
    if (m.role === "user" && /^Summary of earlier work\b/i.test(content)) {
      add({ k: "summary", html: renderMarkdown(content.replace(/^Summary of earlier work[^:\n]*:\s*/i, ""), false) });
    } else if (m.role === "user") {
      homeJobs(ask);  // its run was stopped before a reply
      ask = addUserMsg(content, m.images, m.mid);
      if (m.reaction) addReaction(ask, m.reaction);
      const typed = content.replace(/^\(From the person, typed while you work:\) /, "");
      if (!(m.images && typed === "Inspect this image.")) remember(typed);  // the agent's text for a bare image
    } else if (m.role === "assistant" && content.trim() !== "Understood. Ready to continue.") {
      // A saved report that answers an earlier ask (the person wrote in between) keeps its header.
      if (m.re && s.log.at(-1)?.k !== "user") add({ k: "head", title: m.re, ask: findAsk(m.re_ask) });
      homeJobs(ask, addReply(renderMarkdown(content, false), content, 0));
      ask = 0;
    }
  }
  homeJobs(ask);
  // Rough estimate (~4 chars/token) until the model reports real usage on the next turn
  const estimate = Math.round(messages.reduce((n, m) => n + String(m.content || "").length, 0) / 4);
  put((x) => { x.ctxEstimate = estimate; });
  setRing(estimate, true);
  chat.toLatestSoon();
}

export function since(t: number, end = 0): string {
  return fmtElapsed(Math.max(end ? 1 : 0, Math.round(((end || Date.now()) - t) / 1000)));
}
export function ensureReply(): number {
  if (!v.curReply) {
    clearWelcome();
    v.curReply = add({ k: "reply", ack: "", chips: false, body: "", html: "", raw: "", at: 0 });
    scroll();
    v.curRaw = ""; v.curShown = 0;
  }
  return v.curReply;
}
