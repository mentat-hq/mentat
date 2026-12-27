import { all, drop, itemEl, jobEvents, s, v } from "./store";
import { post, save } from "./host";
import { editBox } from "./edit";
import { jobSteps, workerView, workerViewEl } from "./jobs";
import { byId } from "../shared/dom";
import { input, sendTask, setInput, stopRun } from "./views/Composer";
import { cxSend } from "./views/Context";
import { chat, log } from "./views/Log";
import { ovBadge, restPlaying, restPlays } from "./views/Overview";
import { popEl, showPop } from "./views/StepPop";
import { logoPlaying, logoPlays, pinWelcome } from "./views/Welcome";
import { pinLook } from "./fresh";

// Test hook for scripts/uicheck: read-only panel state plus a few actions. Nothing calls it in normal use.

const each = (root: ParentNode, sel: string) => Array.from(root.querySelectorAll<HTMLElement>(sel));
const flat = (e: Element | null | undefined) => (e?.textContent ?? "").replace(/\s+/g, " ").trim();
const mark = (m: Element) => m.querySelector(":scope > .msg-react")?.textContent ?? "";
const said = (m: Element) => { const r = mark(m), t = flat(m); return r && t.endsWith(r) ? t.slice(0, -r.length) : t; };
const shown = (e: HTMLElement | null) => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== "hidden";
const name = (b: HTMLElement) => b.getAttribute("aria-label") || b.textContent.trim();  // a key sign is no name
const enabled = (b: HTMLElement) => !(b instanceof HTMLButtonElement && b.disabled);
const place = (e: HTMLElement) => { const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.width)]; };
const pageRows = (cls: string, page: string, row: string) =>
  (document.body.classList.contains(cls) ? each(byId(page), ".ov-sec").map((x) => x.id + ":" + x.querySelectorAll(row).length).join(",") : "");
const chipOf = (id: number) => log.querySelector<HTMLElement>('.wchip[data-job="' + id + '"]');

// When anything last changed in the panel (the ticking live line aside), so a picture is taken only once the panel
// has been still, never after a longer sleep. See quiet().
let lastChange = Date.now();

function state() {
  return {
    busy: s.busy, mode: s.curMode, phase: v.curPhase, stopping: s.stopping, logoPlays: logoPlays(), restPlays: restPlays(),
    queue: s.queuedTasks.map((t) => ({ text: t.text, mode: t.mode, sent: t.sent })),
    paused: s.queuePaused,
    live: shown(document.getElementById("liveStatus")) ? flat(document.getElementById("liveStatus")).slice(0, 200) : "",
    stall: shown(byId("stallBar")),
    cards: each(log, ".card").map((c) => ({ text: flat(c).slice(0, 200), buttons: each(c, "button:not(.card-head)").filter(enabled).map(name) })),
    jobs: s.jobs.map((j) => {
      const chip = chipOf(j.id);
      return { id: j.id, title: j.title, status: j.status, chip: flat(chip), h: Math.round(chip?.getBoundingClientRect().height ?? 0),
        steps: jobSteps(j).map((x) => x.state + ":" + x.text), events: jobEvents.get(j.id)?.length ?? 0, branch: j.branch, cps: j.cps.map((c) => c.label),
        ack: itemEl.get(j.home)?.querySelector(".ack")?.textContent ?? "" };
    }),
    pop: s.pop ? flat(popEl()) : "",
    split: s.splitJob, editorJob: s.editorJob,
    context: pageRows("cx-open", "cxBody", ".cx-row:not(.cx-new)"),
    overview: pageRows("ov-open", "ovBody", ".ov-row"),
    ovBadge: byId("ovBtnN").textContent,
    worker: s.splitJob ? workerView.state() : null,
    workerShown: workerViewEl.getClientRects().length > 0,
    workerRect: s.splitJob ? place(workerViewEl) : null,
    logRect: place(log),
    messages: each(log, ".msg").map((m) => ({ role: m.classList.contains("user") ? "user" : "assistant", text: said(m).slice(0, 300),
      reaction: mark(m) })),
    editing: editBox()?.value ?? null,
    notes: all("rewound").map((n) => n.text),
    input: input.value, images: s.pendingImages.length, incognito: s.incognito,
    recent: s.pastChats.map((x) => x.title || "Untitled chat"),
    reHeads: each(log, ".re-head").map((h) => ({ text: h.textContent.trim(), h: Math.round(h.getBoundingClientRect().height), below: h.nextElementSibling?.textContent ?? "" })),
    flash: each(log, ".msg.user.re-flash").map((u) => u.textContent.trim()).join("|"),
    scroll: { away: Math.round(log.scrollHeight - log.scrollTop - log.clientHeight), auto: chat.auto },
  };
}

export function mountTestHook(): void {
  new MutationObserver((muts) => {
    const live = document.getElementById("turnLive");
    if (muts.some((m) => !live?.contains(m.target))) lastChange = Date.now();
  }).observe(document.body, { childList: true, subtree: true, attributes: true, characterData: true });
  window.__mentat = {
    /** Always show the first quote and count as looked at, so a screenshot is the same every run (scripts/mockups). */
    pin() { v.quotePin = 0; save({ quotePin: 0 }); pinWelcome(); pinLook(true); return true; },
    /** Is the person looking at the chat? null: VS Code says it. */
    look(on: boolean | null) { pinLook(on); return true; },
    /** True once the panel has been still for ms, the logo is at rest and the Overview badge matches the cards. */
    quiet(ms = 400) { ovBadge(); return !logoPlaying() && !restPlaying() && Date.now() - lastChange >= ms; },
    state,
    send(text: string) { setInput(text); sendTask(); },
    stop() { stopRun(); },
    /** The host's own new chat: nothing is typed in the panel. */
    clear() { post({ type: "clear" }); return true; },
    /** Takes the newest card out of the chat, unanswered. */
    dropCard() { const c = all("card").pop(); if (c) drop(c.id); return !!c; },
    replyWorker(text: string) { workerView.reply(text); },
    undoTo(label: string) {
      const row = each(document, ".wpop .wp-cp").find((r) => r.textContent.includes(label)), b = row?.querySelector<HTMLButtonElement>(".wp-undo");
      const can = !!b && !b.disabled;
      if (can) b.click();
      return can;
    },
    clickReHead(i: number) { const h = each(log, ".re-head")[i]; h?.click(); return !!h; },
    hoverJob(i: number) { const j = s.jobs[i]; if (j) showPop(j.id, true); return !!j; },
    context(m: { op: string }) { cxSend(m); return true; },
    openChat(i: number) { post({ type: "load_session", id: s.pastChats[i]?.id }); },
    clickCard(label: string) {
      const b = each(log, ".card button").reverse().find((x) => enabled(x) && name(x).startsWith(label));
      b?.click();
      return !!b;
    },
  };
}
