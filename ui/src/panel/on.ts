import { flush } from "solid-js";
import { cleanOut, shortTitle } from "../shared/format";
import { actionsSummary, addCharts, addError, addFoot, addNote, addReaction, addReply, addUserMsg, clearLog, lastUserText, midOf, noteAfter, renderHistory, userAfter, ensureReply } from "./chat";
import { cancelEdit, editConfirm } from "./edit";
import type { ChatRecord, Ev, Msg } from "./events";
import { post, save } from "./host";
import { closeDone, closeSplit, ensureJob, finishJob, jobChanged, jobEvent, startJob, stepWaiting, workerView } from "./jobs";
import { emptyChat, ensureWork, keepSaid, renderStable, resetAssistant, setBusy, settleReply, submitTask } from "./run";
import { add, all, curJob, drop, jobEvents, put, putItem, putJob, s, v } from "./store";
import { onAllowList, openAllow } from "./views/Allowed";
import { addPendingImage, onRepoHints, onStarters, onStartersMenuRequest } from "./views/Attach";
import { addCard, dropOpen, skipCard, typedAnswer } from "./views/Cards";
import { forgetPrompts, input, remember, sendTask, setInput, setReplyQuote, syncHint } from "./views/Composer";
import { cxOpen, onContext } from "./views/Context";
import { onDetails, onDetailsAct, ovNewChat, ovOpen } from "./views/Overview";
import { chatsAct, listChats, onSessions, takeKeyboard } from "./views/Side";
import { onHosts, onSshActivity } from "./views/Hosts";
import { onProgress, renderLive, TOOL_LABELS, waitingOnPerson } from "./views/LiveLine";
import { chat, scroll } from "./views/Log";
import { onAutoMenu, onHandsOffAdded, onHandsOffMenu } from "./views/ModePop";
import { setModel } from "./views/ModelMenu";
import { setFollowing, setIncognito, updatePlanBtn } from "./views/ModeStrip";
import { queueChanged, sendNextQueued } from "./views/QueueBar";
import { reportHtml } from "./views/Report";
import { closeSettings, onSettings, openSettings } from "./views/Settings";
import { onSecret } from "./views/Secret";
import { hidePop } from "./views/StepPop";
import { onStats, setRing } from "./views/Usage";
import { clearWelcome, flashWelcomeNote, showWelcome } from "./views/Welcome";
import { dropFirst, offerFirst, setFirst } from "./first";
import { look, newLine, replay } from "./fresh";
import { notify, seen } from "./notify";

// Every message from the extension host, by type.

const { renderMarkdown } = window.mentatMd;

// What a run says. Between the panel's own clear and the agent's "cleared" it is the old chat's run that says it: the
// agent reads the next message only after "cleared".
const OF_A_RUN = new Set<Msg["type"]>(["restored", "rewound", "edit_confirm", "reaction", "note", "orch_reply", "steered", "think", "say",
  "job_start", "checklist", "plan", "worktree", "checkpoint", "worker_reply", "info", "progress", "tool_start", "tool_end",
  "tool_output", "touched", "run_start", "secret_found", "heartbeat", "usage", "approve_edit", "approve_command", "approve_access", "ask", "ssh_prompt", "skipped", "card_answered",
  "cancelled", "error", "done"]);

export function on(ev: Msg): void {
  // These come on their own clock and say nothing about the run.
  switch (ev.type) {
    case "hosts": onHosts(ev); return;
    case "ssh_activity": onSshActivity(ev); return;
    case "ssh_job_end": return;  // the extension shows a notice when the panel is hidden
    case "context": case "context_changed": onContext(ev); return;
    case "settings": onSettings(ev.msg); return;
    case "details": onDetails(ev); return;
    case "details_act": onDetailsAct(ev.key); return;
    case "details_show": if (ev.tab === "cx") cxOpen(); else ovOpen(ev.tab); return;
    case "diff_shown": put((x) => { x.shownDiff = ev.id; }); return;
    case "run_shown": put((x) => { x.shownRun = ev.mid; }); return;
    case "run_changes": onRunChanges(ev); return;
    case "follow": setFollowing(ev.on === undefined ? null : { on: ev.on, dot: !!ev.dot }); return;
    case "open_settings": openSettings(ev.key); return;
    case "close_settings": closeSettings(); return;
    case "looking": look(ev.on); if (ev.on) seen(); return;
    case "notify": notify(ev.title, ev.text, ev.ended); return;
  }
  v.lastEventAt = Date.now();
  if ((ev.type === "cancelled" || ev.type === "error" || ev.type === "info") && (ev.gone || ev.type === "cancelled" && ev.back)) v.clearsDrawn = 0;  // no "cleared" comes any more
  if (v.clearsDrawn && OF_A_RUN.has(ev.type)) return;
  switch (ev.type) {
    case "ready": onReady(ev); break;
    case "mode": onMode(ev); break;
    case "incognito": setIncognito(!!ev.on); break;
    case "sessions": onSessions(ev); save({ chats: !!ev.sessions?.length }); syncHint(); break;
    case "restored": onRestored(ev); break;
    case "asked":  // only inside a run that is drawn again
      if (ev.steered) { keepSaid(); resetAssistant(); }
      addUserMsg(ev.text, ev.images, ev.mid, ev.at);
      if (!s.busy) { setBusy(true); ensureWork(); v.runStart = v.workStart = ev.at; }
      else if (ev.steered) ensureWork();
      break;
    case "cleared":
      ovNewChat();
      if (!ev.fresh && v.clearsDrawn) {  // already emptied: a message sent since then stays
        v.clearsDrawn--;
        if (s.welcome) { if (ev.first !== undefined) setFirst(ev.first); offerFirst(); }
      } else { if (ev.first !== undefined) setFirst(ev.first); emptyChat(!!ev.fresh); if (ev.fresh) closeSettings(); }
      break;
    case "chats_act": chatsAct(ev.act, ev.id); return;
    case "sides": document.body.classList.toggle("split", ev.split); document.body.classList.toggle("swapped", ev.swapped); return;
    case "keyboard": takeKeyboard(ev.late); return;
    case "chats_shown": document.body.classList.toggle("chats-away", !ev.on); return;
    case "rail_style": onRailStyle(ev.value); break;

    case "starters": onStarters(ev); break;
    case "starters_menu_request": onStartersMenuRequest(); break;
    case "repo_hints": onRepoHints(ev); break;
    case "attach_image": if (ev.b64) void addPendingImage(ev.b64); break;
    case "insert_input": closeSettings(); dropFirst(); setInput(ev.text, true); toInput(); break;
    case "run_init": setInput("/init"); sendTask(); break;
    case "open_allow": closeSettings(); openAllow(); break;
    case "allow_list": onAllowList(ev); break;
    case "hands_off_menu": onHandsOffMenu(ev); break;
    case "hands_off_added": onHandsOffAdded(ev); break;
    case "auto_menu": onAutoMenu(ev); break;
    case "stats": if (ev.stats) onStats(ev.stats); break;
    case "usage": onUsage(ev); break;

    case "edit_confirm": editConfirm(ev); break;
    case "rewound": onRewound(ev); break;
    case "reaction": {
      const users = all("user"), at = ev.mid ? users.find((u) => u.mid === ev.mid) : users.pop();
      if (at) addReaction(at.id, ev.emoji ?? "");
      break;
    }
    case "note": addNote(ev.id, ev.text, ev.charts); break;
    case "orch_reply":
      if (!ev.text) break;
      addReply(renderMarkdown(ev.text, false), ev.text, newLine());
      v.isPlan = s.curMode === "ask";
      updatePlanBtn();
      break;
    case "mode_note": onModeNote(ev); break;
    case "steered": onSteered(ev.ids ?? []); break;

    case "think":
      put((x) => { x.curAction = "Thinking"; });
      if (s.curJob) jobEvent(s.curJob, ev);
      else if (s.busy) v.pendingThink = (v.pendingThink + (ev.text || "")).slice(-20000);
      break;
    case "say":
      // While a worker runs, its narration is transcript (split view), not chat: the chat gets the report at the end.
      if (s.busy && (s.curJob || s.hasOrchestrator)) { jobEvent(ensureJob(), ev); break; }
      ensureReply();
      v.curRaw += ev.text;
      renderStable();
      break;
    case "job_start": if (s.busy) startJob(ev.title || shortTitle(lastUserText()), ev.ack || "", ev.job, ev.at); break;
    case "checklist": case "plan": if (s.busy) jobEvent(ensureJob(), ev); break;
    case "worktree": case "checkpoint": {
      // Undo points: each lands on the job that made it; an undo after the run lands on the last one.
      const id = s.curJob || v.cpJob;
      if (id) { jobEvent(id, ev); if (ev.type === "checkpoint" || ev.branch) v.cpJob = id; }
      break;
    }
    case "worker_reply": jobEvent(Number(ev.job), { type: "reply", text: ev.text || "" }); break;
    case "split_closed": put((x) => { x.editorJob = 0; }); break;
    case "secret_found": onSecret(ev); break;
    case "touched": window.mentatMd.addFile(ev.path); break;
    case "info": onInfo(ev.text || ""); break;
    case "progress": onProgress(ev); break;
    case "tool_start":
      v.curPhase = "tool"; v.toolName = ev.name || ""; v.toolCmd = ev.detail || "";
      v.cmdOpen = /^(run_command|remote_exec)$/.test(v.toolName);
      put((x) => { x.curAction = TOOL_LABELS[v.toolName] || v.toolName; });
      if (s.busy) jobEvent(ensureJob(), ev);
      renderLive();
      break;
    case "tool_end": v.cmdOpen = false; jobEvent(s.curJob, ev); break;
    case "tool_output": { const text = cleanOut(ev.text); if (text) jobEvent(s.curJob, { type: "tool_output", text }); break; }
    case "run_start": dropOpen(); if (!s.busy) setBusy(true); jobEvent(ensureJob(), ev); break;  // not busy: a second message, whose run begins after the first one's answer
    case "heartbeat":
      if (ev.what === "person" && v.curPhase !== "person") waitingOnPerson();
      renderLive();
      stepWaiting(ev.what === "person");
      break;

    case "approve_edit": case "approve_command": case "approve_access": case "ask": case "ssh_prompt": addCard(ev); break;
    case "skipped": skipCard(ev.id); seen(); break;
    case "card_answered": typedAnswer(ev); seen(); break;
    case "cancelled": onCancelled(ev); break;
    case "error":
      if (s.editing) cancelEdit();
      putJob(s.curJob, (j) => { j.waited = ev.waited ?? 0; });
      endJob("failed", "Error", ev.text);
      setBusy(false);
      keepSaid();
      resetAssistant();
      addError(ev.text || "");
      break;
    case "done": onDone(ev); break;
  }
}

function onReady(ev: Ev<"ready">): void {
  v.clearsDrawn = 0;  // a restarted agent never answers the old one's clears
  if (typeof ev.orchestrator === "boolean") put((x) => { x.hasOrchestrator = ev.orchestrator === true; });
  if (typeof ev.incognito === "boolean") setIncognito(ev.incognito);
  if (!s.busy) post({ type: "list_sessions" });  // for a page that opens again: a starting agent sends the list by itself
  window.mentatMd.setRepo(ev.repo ?? null);
  setModel(ev.model || "");
  save({ model: s.modelName });
  // A ready without a mode means the host's saved mode was edit when it sent it; a click since then is newer.
  put((x) => { x.curMode = ev.mode || (ev.plan ? "ask" : v.pickedMode || "edit"); });
  v.isPlan = s.curMode === "ask";
  updatePlanBtn();  // the saved mode: its buttons, composer tint and accent, not just the variable
}
function onMode(ev: Ev<"mode">): void {
  put((x) => {
    if (ev.mode) x.curMode = ev.mode;
    if (ev.preset) x.autoPreset = ev.preset;
    x.handsOffFolders = x.curMode === "hands-off" && ev.folders ? ev.folders : null;
  });
  v.isPlan = !!ev.plan;
  updatePlanBtn();
}
function onRailStyle(value: string | undefined): void {
  for (const x of ["line", "dots", "stars", "resonance", "stitch"]) document.body.classList.toggle("rail-" + x, x === value);
  chat.sync();
  workerView.sync();
}
function onUsage(ev: Ev<"usage">): void {
  const used = Number(ev.prompt_tokens) || 0;
  put((x) => { x.ctxTotal = Number(ev.context) || x.ctxTotal; x.ctxEstimate = 0; });
  setRing(used, false);
  if (s.curJob) { putJob(s.curJob, (j) => { j.ctx = { used, total: s.ctxTotal }; }); jobChanged(s.curJob); }
}

function setPastJobs(chat: ChatRecord | undefined): void { put((x) => { x.pastJobs = chat?.jobs ?? []; }); }
function dropRuns(): void {
  setReplyQuote("");
  closeSplit(); hidePop();
  v.cpJob = 0;
  jobEvents.clear();
  put((x) => { x.editing = null; x.curJob = 0; x.jobs = []; });
  resetAssistant();
  setBusy(false);
  put((x) => { x.queuedTasks = []; x.queuePaused = false; });
}
function onRunChanges(ev: Ev<"run_changes">): void {
  const files = ev.files ?? [], sum = (k: "added" | "removed") => files.reduce((n, f) => n + (f.at === "big" ? 0 : f[k] ?? 0), 0);
  put((x) => { x.runs[ev.mid] = { files: files.length, undone: files.filter((f) => f.at === "was").length, added: sum("added"), removed: sum("removed"), why: ev.why ?? "" }; });
}
function onRestored(ev: Ev<"restored">): void {
  // mentat starts (again, for a changed setting) with the saved chat, which lacks a message sent just before.
  const at = !ev.run && s.busy ? s.log.findIndex((i) => i.id === v.runAsk) : -1, sent = at < 0 ? [] : s.log.slice(at);
  if (at > 0 && s.log.slice(0, at).some((i) => i.k === "user")) return;  // the chat stands here already
  if (ev.run?.length) { dropRuns(); clearLog(); }  // this view just opened: what came before this answer is in the run too
  if (ev.run?.length || ev.messages?.length) dropFirst();
  window.mentatMd.setFiles(ev.chat?.files ?? []);
  if (ev.messages?.length) { setReplyQuote(""); renderHistory(ev.messages, sent); }
  setPastJobs(ev.chat);
  const off = ev.now ? Date.now() - ev.now : 0;  // the agent's clock can differ (Remote-SSH)
  replay(() => { for (const e of ev.run ?? []) on(Object.assign({}, e, { at: e.at + off })); });
  // With no run nothing takes them any more, so the person sends them.
  if (ev.queue?.length) put((x) => {
    x.queuedTasks = (ev.queue ?? []).map((t) => ({ ...t, sent: t.sent && s.busy }));
    x.queuePaused = !!ev.paused || !s.busy;
  });
}
/** The agent dropped the edited message and everything after it, and put the files back: redraw the chat as it now is,
 *  then send the edited text as a new message. */
function onRewound(ev: Ev<"rewound">): void {
  dropRuns();
  if (ev.messages?.length) renderHistory(ev.messages);
  else { clearWelcome(); clearLog(); forgetPrompts(); }
  setPastJobs(ev.chat);
  remember(ev.text || "");
  if (ev.note) add({ k: "rewound", text: ev.note.charAt(0).toUpperCase() + ev.note.slice(1) });
  submitTask(ev.text || "", ev.images ?? [], "");
}
function onModeNote(ev: Ev<"mode_note">): void {
  // On the new chat screen it must not start a chat: it shows for a moment in place of the tagline.
  if (s.welcome) { flashWelcomeNote(ev); return; }
  add({ k: "mode", text: ev.text || "", handsOff: ev.mode === "hands-off", folders: ev.folders ?? [] });
  scroll();
}
/** Queued messages the agent took in: each starts a new turn in the same run. */
function onSteered(ids: number[]): void {
  for (const id of ids) {
    const t = s.queuedTasks.find((x) => x.id === id);
    if (!t) continue;
    const text = t.text, images = [...t.images], started = v.runStart;
    put((x) => { x.queuedTasks = x.queuedTasks.filter((q) => q.id !== id); });
    keepSaid();
    resetAssistant();
    addUserMsg(text, images, "", Date.now());
    if (s.busy) v.runStart = started; else setBusy(true);
    ensureWork();
  }
  queueChanged();
}
function onInfo(text: string): void {
  if (!s.busy) { addReply(window.mentatMd.escHtml(text)); return; }
  // "→ tool(...)" and "$ cmd" lines duplicate tool_start, which draws the step row; the rest are notes.
  if (/^→ /.test(text)) { v.curPhase = "tool"; v.toolCmd = text.slice(2); v.toolName = v.toolCmd.split("(")[0] ?? ""; }
  else if (/^\$ /.test(text)) { v.curPhase = "tool"; v.toolName = "run_command"; v.toolCmd = text.slice(2); }
  // A command's output lines go to its tail, also when a progress event moved the phase meanwhile (issue 307).
  else if ((v.curPhase === "tool" || v.cmdOpen) && /^  /.test(text)) jobEvent(s.curJob, { type: "tool_output", text: cleanOut(text.slice(2)) });
  else if (text.trim()) jobEvent(ensureJob(), { type: "info", text: text.trim() });
  const action = (v.curPhase === "tool" && TOOL_LABELS[v.toolName]) || text.replace(/^[|]$/g, "").slice(0, 60);
  put((x) => { x.curAction = action; if (v.workStart) x.live.action = action; });
}

type End = "done" | "failed" | "stopped" | "unfinished";
/** The running job ends: its line goes home, then its transcript gets the last word. */
function endJob(status: End, how: string, text = ""): number {
  const id = s.curJob;
  if (id) { finishJob(id, status); jobEvent(id, { type: "end", how, text }); }
  return id;
}
/** Steer messages already handed to the agent run next on their own; "After" items go when nothing is pending. */
function nextInQueue(): void {
  if (!s.queuePaused && s.queuedTasks.length && !s.queuedTasks.some((t) => t.sent)) sendNextQueued();
  else queueChanged();
}
/** Nothing works on the message just sent: it goes back into the box, with its pictures, as if it was never sent.
 *  text: the message as mentat has it, for a page that loaded since then. */
function takeBack(text: string): void {
  const at = s.log.findIndex((i) => i.id === v.runAsk), tail = at < 0 ? [] : s.log.slice(at), back = tail.filter((i) => i.k === "user");
  const images = back.flatMap((i) => i.images), words = back.map((i) => i.text).join("\n") || (back.length ? "" : text);
  for (const i of tail) drop(i.id);  // one by one: the messages above stay as they are drawn
  resetAssistant();
  setBusy(false);
  put((x) => {
    x.pendingImages.unshift(...images);
    for (const t of x.queuedTasks) t.sent = false;  // nobody has them
    x.queuePaused = x.queuedTasks.length > 0;
  });
  flush();
  if (!s.log.length) showWelcome(false);
  chat.sync();
  listChats();
  if (words) setInput(words, true);
  toInput();
}
/** Not while somebody types in the terminal (app/Terminal.tsx): the rest of it would go to the model. */
const toInput = (): void => { if (!document.activeElement?.closest("#term")) input.focus(); };
function onCancelled(ev: Ev<"cancelled">): void {
  if (ev.idle && !s.busy) return;
  if (ev.back) { takeBack(ev.text || ""); return; }
  keepSaid();
  chat.still(() => {
    put((x) => {
      for (const i of x.log) {
        if (i.k === "card" && i.state === "open") i.state = "cancelled";
        if (i.k === "confirm") i.cancelled = true;
      }
    });
    flush();
  });
  const acts = actionsSummary(ev.actions), hadWork = v.workStart > 0, start = v.runStart || v.workStart, waited = ev.waited ?? 0, mid = midOf(v.runAsk);
  putJob(s.curJob, (j) => { j.acts = acts; j.waited = waited; j.pr = ev.actions?.findLast((a) => a.url)?.url ?? ""; });
  const ran = endJob("stopped", "Stopped", ev.text);
  setBusy(false);
  resetAssistant();
  if (ran || hadWork || ev.text) addFoot("Stopped", start && start + waited, ran ? undefined : ev.actions, mid);
  put((x) => { x.queuePaused = x.queuedTasks.length > 0; });
}
function onDone(ev: Ev<"done">): void {
  const text = (ev.text || "").trim();
  if (ev.reacted && !text) {
    // A reaction was the whole answer: drop the empty reply bubble, no footer.
    if (v.curReply && !v.curRaw.trim() && !s.curJob) drop(v.curReply);
    closeDone(endJob("done", "Done"));
    setBusy(false);
    resetAssistant();
    nextInQueue();
    return;
  }
  const job = curJob();
  const wrote = !!v.curReply && userAfter(v.curReply);
  if (job && text && v.curReply && (wrote || noteAfter(v.curReply))) {
    // The report goes to the bottom, under what came meanwhile. When the person wrote again, a header ties it to its ask.
    const said = v.curRaw.trim();
    settleReply(said ? renderMarkdown(said, false) : "", said);
    const fresh = newLine();
    if (wrote) add({ k: "head", title: job.title, ask: job.ask, fresh });
    addReply(reportHtml(text, job), text, wrote ? undefined : fresh);
  } else if (v.curReply) {
    let out = v.curRaw.trim();
    if (text && !out.endsWith(text)) out = (out ? out + "\n\n" : "") + text;
    settleReply(reportHtml(out, job), out);
  } else if (text) addReply(reportHtml(text, job), text, newLine());
  if (text) addCharts(ev.charts);

  const left = ev.unfinished ?? [], unfinished = left.length > 0 || /^(\*\*)?not finished/i.test(text);
  const acts = actionsSummary(ev.actions), hadWork = v.workStart > 0, start = v.runStart || v.workStart, waited = ev.waited ?? 0, mid = midOf(v.runAsk);
  putJob(s.curJob, (j) => { j.acts = acts; j.waited = waited; j.pr = ev.actions?.findLast((a) => a.url)?.url ?? ""; });
  closeDone(endJob(unfinished ? "unfinished" : "done", unfinished ? "Not finished" : "Done", text));
  setBusy(false);
  resetAssistant();
  if (job || hadWork || ev.actions?.length || left.length) addFoot(unfinished ? "Not finished" : "Done", start && start + waited, job ? undefined : ev.actions, mid);
  nextInQueue();
}
