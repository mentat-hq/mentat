import { fmtElapsed } from "../shared/format";
import type { Action, OldMessage } from "./events";
import type { ActsSummary, Item, ReplyItem, UserItem } from "./store";
import { add, all, is, itemEl, newId, put, putItem, s, setLog, v } from "./store";
import { forgetPrompts, remember } from "./views/Composer";
import { chat, scroll } from "./views/Log";
import { setRing } from "./views/Usage";
import { clearWelcome } from "./views/Welcome";

// What the chat log holds: adding messages, cards and notes, the "replying to" line, and a restored chat.

const { renderMarkdown, ownWords } = window.mentatMd;

export function newMid(): string { return "u" + Date.now().toString(36) + Math.random().toString(36).slice(2, 7); }

function plain(html: string): string {
  const t = document.createElement("template");
  t.innerHTML = html;
  return t.content.textContent ?? "";
}
/** With a quote, the rail and the job title go by the person's own words. */
function userItem(text: string, images: string[], mid: string, at: number, reaction = ""): UserItem {
  const html = text ? renderMarkdown(text, false) : "", quotes = html.includes('<div class="md-quote">');
  return { k: "user", id: newId(), text, images, mid, at, reaction, html, quotes, said: quotes ? ownWords(text) || "Quote" : plain(html) };
}
function replyItem(html: string, raw: string, at: number): ReplyItem {
  return { k: "reply", id: newId(), ack: "", chips: false, body: null, html, raw, settled: !!raw, at };
}
export function lastUserText(): string { return all("user").pop()?.said ?? ""; }

/** What a reply's bar copies: the one-line ack it started with, then the answer. */
export function ownText(i: ReplyItem): string {
  return [i.ack ? plain(renderMarkdown(i.ack, false)).trim() : "", i.raw.trim()].filter(Boolean).join("\n\n");
}

export function addUserMsg(text: string, images: string[] = [], mid = "", at = 0): number {
  clearWelcome();
  const id = add(userItem(text, images, mid, at));
  scroll();
  chat.sync();
  return id;
}
/** A reply that comes whole. raw: the text its bar copies, none for a line that gets no bar. */
export function addReply(html: string, raw = "", at = Date.now()): number {
  clearWelcome();
  const id = add(replyItem(html, raw, at));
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
export function clearLog(): void { setLog([]); }

const norm = (x: string) => x.replace(/[^\w]+/g, " ").trim().toLowerCase().slice(0, 40);  // markdown-proof
/** Draws a saved chat, all of it in one go. */
export function renderHistory(messages: OldMessage[]): void {
  clearWelcome();
  forgetPrompts();
  const log: Item[] = [], homes = new Map<string, { ask: number; home: number }>();
  const users = (): UserItem[] => log.filter((i) => is(i, "user"));
  // An opened chat gets the lines of its workers back (they live as long as this panel).
  const homeJobs = (ask: UserItem | undefined, reply?: ReplyItem) => {
    if (!ask?.mid || !s.jobs.some((j) => j.askMid === ask.mid)) return;
    const home = reply ?? replyItem("", "", 0);
    if (!reply) log.push(home);
    home.chips = true;
    homes.set(ask.mid, { ask: ask.id, home: home.id });
  };
  let ask: UserItem | undefined;  // the last message whose workers have no line yet
  for (const m of messages) {
    const content = String(m.content || "");
    if (m.role === "user" && /^Summary of earlier work\b/i.test(content)) {
      log.push({ k: "summary", id: newId(), html: renderMarkdown(content.replace(/^Summary of earlier work[^:\n]*:\s*/i, ""), false) });
    } else if (m.role === "user") {
      homeJobs(ask);  // its run was stopped before a reply
      ask = userItem(content, m.images ?? [], m.mid ?? "", 0, m.reaction);
      log.push(ask);
      const typed = content.replace(/^\(From the person, typed while you work:\) /, "");
      if (!(m.images && typed === "Inspect this image.")) remember(typed);  // the agent's text for a bare image
    } else if (m.role === "assistant" && content.trim() !== "Understood. Ready to continue.") {
      // A saved report that answers an earlier ask (the person wrote in between) keeps its header, which leads to the
      // last message before it whose text starts like the saved ask.
      if (m.re && log.at(-1)?.k !== "user") {
        const want = norm(m.re_ask || "");
        log.push({ k: "head", id: newId(), title: m.re, ask: (want && users().reverse().find((u) => norm(plain(u.html)) === want)?.id) || 0 });
      }
      const reply = replyItem(renderMarkdown(content, false), content, 0);
      log.push(reply);
      homeJobs(ask, reply);
      ask = undefined;
    }
  }
  homeJobs(ask);
  // Rough estimate (~4 chars/token) until the model reports real usage on the next turn
  const estimate = Math.round(messages.reduce((n, m) => n + String(m.content || "").length, 0) / 4);
  setLog(log);
  put((x) => {
    x.ctxEstimate = estimate;
    for (const j of x.jobs) { const h = homes.get(j.askMid); if (h) { j.ask = h.ask; j.home = h.home; j.live = false; } }
  });
  setRing(estimate, true);
  chat.sync();
  chat.toLatestSoon();
}

export function since(t: number, end = 0): string {
  return fmtElapsed(Math.max(end ? 1 : 0, Math.round(((end || Date.now()) - t) / 1000)));
}
export function ensureReply(): number {
  if (!v.curReply) {
    clearWelcome();
    v.curReply = add({ k: "reply", ack: "", chips: false, body: "", html: "", raw: "", settled: false, at: 0 });
    scroll();
    v.curRaw = ""; v.curShown = 0;
  }
  return v.curReply;
}
