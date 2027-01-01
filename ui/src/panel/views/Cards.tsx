import type { JSX } from "@solidjs/web";
import { createMemo, createSignal, flush, For, Match, onSettled, Show, Switch } from "solid-js";
import { ENTER, LineIcon } from "../../shared/chat/icons";
import { nodes } from "../../shared/dom";
import { drawn } from "../../shared/filediff";
import type { DiffRow } from "../../shared/filediff";
import type { Bit } from "../../shared/linediff";
import { Struck } from "../../shared/Struck";
import { CHORD, CHORD_NAME, isChord, Keycap } from "../../shared/Keycap";
import { byKeys, inSight, typedAt } from "../../shared/typing";
import { cancelEdit, submitEdit, type EditCode } from "../edit";
import type { Ev } from "../events";
import { post } from "../host";
import { finishWork, resetAssistant } from "../run";
import { say } from "../say";
import type { CardEvent, Item, Waits } from "../store";
import { add, drop, itemEl, ovPending, putItem, s } from "../store";
import { READ_MS, takeKeys } from "./Composer";
import { personAnswered, waitingOnPerson } from "./LiveLine";
import { chat, scroll } from "./Log";
import { clearWelcome } from "./Welcome";

// The cards that wait on the person: an edit, a command, access outside the project, a question, an ssh prompt.
type Card = Extract<Item, { k: "card" }>;
const { renderMarkdown } = window.mentatMd;

const sshTitle = (ev: Ev<"ssh_prompt">) => {
  const who = (ev.user ? ev.user + "@" : "") + (ev.host || "");
  return ev.kind === "hostkey" ? "New host" + (ev.address && ev.address !== ev.host ? " " + ev.address : "") + ". Trust it only if this key is right."
    : ev.kind === "sudo" ? "sudo password for " + who : "Password for " + who;
};
const accessKind = (ev: Ev<"approve_access">) => (ev.kind === "credentials" ? "Credentials" : ev.kind === "env" ? "Secrets file" : "Outside the project");

/** A command as its card shows it: a label for where it runs, and the text. */
function command(ev: Ev<"approve_command">): { label: string; body: string } {
  const cmd = ev.command || "";
  if (ev.host) return { label: ev.host, body: (/^(read|write) \//.test(cmd) ? "" : "$ ") + cmd };
  return { label: "", body: "$ " + cmd };
}

/** What the Overview says about a card. */
function about(ev: CardEvent): [kind: string, title: string] {
  switch (ev.type) {
    case "approve_edit": return ["Edit", ev.path];
    case "approve_command": return [ev.host ? "Command on " + ev.host : "Command", ev.command || ""];
    case "approve_access": return [accessKind(ev), ev.question || "Allow access?"];
    case "ssh_prompt": return ["SSH " + (ev.kind === "hostkey" ? "host key" : "password"), sshTitle(ev)];
    case "ask": {
      const t = document.createElement("div");
      t.innerHTML = renderMarkdown(ev.question || "", false);
      return ["Question", t.textContent];
    }
  }
}
export function addCard(ev: CardEvent): void {
  waitingOnPerson();
  finishWork();
  clearWelcome();
  const [kind, title] = about(ev);
  const job = s.jobs.filter((j) => j.status === "working" || j.status === "needs").pop();
  const waits: Waits = { kind, title: title.replace(/\s+/g, " ").trim().slice(0, 200), at: Date.now(), job: job?.title ?? "", shown: performance.now() };
  const id = add({ k: "card", ev, waits, state: "open", answer: "" });
  say(`mentat needs you. ${kind}: ${waits.title}`);
  scroll();
}

const HostIcon = () => (
  <svg class="host-ico" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><rect x="2" y="2.5" width="12" height="4.5" rx="1.2" /><rect x="2" y="9" width="12" height="4.5" rx="1.2" /></svg>
);

/** The buttons, or the line that took their place once the card was answered. */
const Buttons = (p: { item: Card; children: JSX.Element }) => (
  <div class="card-actions">
    <Switch fallback={p.children}>
      <Match when={p.item.state === "accepted"}><span style="font-size:11px;color:var(--m-teal);">✓ Accepted</span></Match>
      <Match when={p.item.state === "rejected"}><span style="font-size:11px;color:var(--m-danger);">✕ Rejected</span></Match>
      <Match when={p.item.state === "replied"}><span style="font-size:11px;color:var(--m-teal);">{"✓ Replied: " + (p.item.answer || "(empty)")}</span></Match>
      <Match when={p.item.state === "cancelled"}><Cancelled /></Match>
    </Switch>
  </div>
);
const Cancelled = () => <span style="font-size:11px;opacity:0.6;">Cancelled by Stop</span>;

// ---- The buttons: a tick and a cross; words only where a button says how far a yes goes.
const DRAWN = {
  tick: "M4.4 8.3 6.9 10.8 11.6 5.4", close: "M4 4l8 8M12 4l-8 8", stopped: "M3.5 8h9",
  diff: "M3.5 2.5h2a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-2a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1zM10.5 2.5h2a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-2a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1zM2.5 6h4M9.5 9.5h4",
};
/** Ctrl+Enter goes to a card: the only one that waits, and with nothing in the input box, which it would send. */
const keyCounts = () => ovPending().length === 1 && !s.drafting;
/** accept: `acceptKey` presses this one, and its key is drawn on it, faint while it doesn't count. enter: Enter in the field beside it does. */
const IconButton = (p: { kind: "primary" | "outline"; name: string; icon: "tick" | "close" | "diff"; tip?: string; accept?: boolean; enter?: boolean; off?: boolean; onPress: () => void }) => {
  const keys = () => (p.enter ? (p.off ? "" : "Enter") : p.accept && keyCounts() ? CHORD : "");
  return <button class={[p.kind, "ic", { accept: p.accept === true, go: p.enter === true }]} aria-label={p.name} data-tip={(p.tip ?? p.name) + (keys() ? ` (${keys().replace(" ", "+")})` : "")}
    aria-keyshortcuts={keys() === CHORD ? CHORD_NAME : keys() || undefined} onClick={() => p.onPress()}>
    <LineIcon d={DRAWN[p.icon]} w={1.4} /><Show when={p.accept || p.enter}><span class={["key", { off: !keys() }]}><Keycap keys={p.enter ? "Enter" : CHORD} /></span></Show></button>;
};
const PAUSE = 600;
let pressed = 0, brought = { id: 0, at: 0 };
/** Ctrl+Enter, VS Code's key for the same: yes, this once, to the only card that waits. Its button must be in sight, and
 *  the card there for a second: a key meant for something else says yes to nothing. */
export function acceptKey(e: KeyboardEvent): void {
  if (["Control", "Meta", "Shift", "Alt"].includes(e.key)) return;
  const rest = e.timeStamp - pressed;  // since the last key: a second press of the one that sent a message is no yes
  pressed = e.timeStamp;
  if (!isChord(e) || e.defaultPrevented || !keyCounts()) return;
  const on = document.activeElement;
  if (on?.id !== "input" && on?.closest("button, a, input, textarea, select, [contenteditable]")) return;
  const card = ovPending()[0], field = card && itemEl.get(card.id)?.querySelector<HTMLElement>("input");
  const yes = card && itemEl.get(card.id)?.querySelector<HTMLElement>("button.accept");
  const to = field ?? yes;
  if (!card || !to || to.closest("[inert]")) return;
  e.preventDefault();
  if (e.repeat || rest < PAUSE) return;
  if (field || !yes) { to.focus(); return; }  // a question or a password: the way there
  if (!inSight(yes)) {
    yes.scrollIntoView({ block: "nearest" });
    brought = { id: card.id, at: e.timeStamp };
  } else if (e.timeStamp - Math.max(card.waits.shown, brought.id === card.id ? brought.at : 0) > READ_MS) yes.click();
}

// ---- An edit: its diff, and Accept, Reject or Open diff.
/** A diff's lines with their looks. "---" and "+++" are the header only before the first "@@": later a file's own line. */
function diffLines(diff: string): { text: string; cls: string }[] {
  let inside = false;
  return diff.split("\n").map((text) => {
    const hunk = text.startsWith("@@");
    inside = !text.startsWith("diff --git") && (inside || hunk || /^(-(?!--)|\+(?!\+\+))/.test(text));  // some diffs have no "@@"
    return { text, cls: hunk ? "diff-hunk" : inside && text.startsWith("+") ? "diff-add" : inside && text.startsWith("-") ? "diff-del" : "diff-ctx" };
  });
}

/** Before the buttons of a card go away: the keyboard that is on one of them goes to the message box, not to nowhere. */
function handOn(id: number): void { if (byKeys() && itemEl.get(id)?.contains(document.activeElement)) takeKeys(); }

/** The person's yes or no to an edit. */
function answerEdit(id: number, req: string, approved: boolean): void {
  handOn(id);
  chat.still(() => { putItem(id, "card", (c) => { c.state = approved ? "accepted" : "rejected"; }); flush(); });
  personAnswered();
  post({ type: "approval", id: req, approved });
}
// A card shows a change without a box that scrolls: about ROWS rows, counted for a narrow panel, then a row that opens the rest.
const ROWS = 24, COLS = 40, LONGEST = COLS * 8;
interface CardLine { text: string; cls: string; bits?: readonly Bit[]; second?: boolean }  // second: the new self of the line above
interface CardDiff { lines: CardLine[]; more: string }
const KINDS: Record<string, DiffRow["kind"]> = { "diff-add": "add", "diff-del": "del", "diff-hunk": "gap" };
/** Small edits as one line, an old line and its new self together. One too long to show stays two. */
const together = (all: CardLine[]): CardLine[] => drawn(all.map((l): DiffRow => ({ kind: KINDS[l.cls] ?? "same", old: 0, now: 0, text: l.text.replace(/^[-+ ]/, "") }))).flatMap((r): CardLine[] => {
  if (r.kind !== "edit") return [{ text: r.kind === "gap" ? r.text : (r.kind === "add" ? "+" : r.kind === "del" ? "-" : " ") + r.text, cls: r.kind === "gap" ? "diff-hunk" : r.kind === "same" ? "diff-ctx" : "diff-" + r.kind, second: r.kind === "add" && !!r.words }];
  if (r.text.length < LONGEST) return [{ text: " " + r.text, cls: "diff-edit", bits: r.bits }];
  const side = (not: Bit["as"]): string => r.bits.filter((b) => b.as !== not && (not === "now" || b.as !== "cut")).map((b) => b.text).join("");
  return [{ text: "-" + side("now"), cls: "diff-del" }, { text: "+" + side("old"), cls: "diff-add", second: true }];
});
/** What the card draws of a change. The file is named above it, so the "---", "+++" and first "@@" go; a later "@@" is a gap. */
function cardDiff(all: { text: string; cls: string }[]): CardDiff {
  const rows = (t: string) => Math.ceil(Math.min(t.length || 1, LONGEST) / COLS);
  let body: CardLine[] = all.slice(all.findIndex((l) => l.cls !== "diff-ctx" || !/^(---|\+\+\+) /.test(l.text)))
    .filter((l, i) => !(i === 0 && l.cls === "diff-hunk") && !l.text.startsWith("\\"))
    .map((l) => (l.cls === "diff-hunk" ? { ...l, text: "⋯" } : { ...l, text: l.text.replace(/\t/g, "    ") }));
  const blank = (l?: { text: string }) => !!l && !l.text.trim();
  const last = body.findLastIndex((l) => /diff-(add|del)/.test(l.cls)), tail = last < 0 ? -1 : body.findIndex((l, i) => i > last && blank(l));
  if (tail > 0) body.length = tail;  // what follows a blank line after the last change says nothing about it
  while (blank(body.at(-1))) body.pop();
  while (blank(body[0])) body.shift();
  body = together(body);
  let used = 0, end = body.findIndex((l) => (used += rows(l.text)) > ROWS);  // the first line that has no room
  if (end < 0) end = body.length;
  if (body.length - end <= 3 && body.slice(end).every((l) => rows(l.text) === 1)) end = body.length;  // sooner read than opened
  end = Math.min(body.length, Math.max(end, 1));
  if (body[end]?.second) end += end > 1 ? -1 : 1;  // an old line alone looks as if it were gone for good
  const gap = body.slice(0, end).findLastIndex((l) => l.cls === "diff-hunk");
  if (end < body.length && gap > 0 && body.slice(gap + 1, end).every((l) => l.cls === "diff-ctx")) end = gap;  // no change after that gap yet
  const lines = body.slice(0, end), rest = body.length - end, long = lines.some((l) => l.text.length > LONGEST);
  return {
    lines: lines.map((l) => (l.text.length > LONGEST ? { ...l, text: l.text.slice(0, LONGEST) + "…" } : l)),
    more: rest ? rest + (rest === 1 ? " more line" : " more lines") : long ? "Whole change" : "",
  };
}
/** Where a wrapped line goes on: two columns in from where its text starts. */
const wrapAt = (text: string) => { const n = Math.min(text.search(/[^-+\s]|$/) + 2, 16) + "ch"; return { "padding-left": n, "text-indent": "-" + n }; };
/** A long call breaks after a bracket or comma, or before a dot, not inside a name. */
const pieces = (text: string) => text.split(/(?<=[([{,])(?![)\]}])|(?=\.[a-z_])/i);
const Text = (p: { of: string }) => <For each={pieces(p.of)} keyed={false}>{(part, i) => <><Show when={i}><wbr /></Show>{part()}</>}</For>;
/** An edited line. A short old piece and its new one stay on one line. */
const Edited = (p: { bits: readonly Bit[] }) => <> <For each={p.bits.map((b, i) => ({ b, next: b.as === "old" && p.bits[i + 1]?.as === "now" ? p.bits[i + 1] : undefined, done: b.as === "now" && p.bits[i - 1]?.as === "old" }))}>{({ b, next, done }) =>
  done ? null : b.as === "same" ? <Text of={b.text} /> : b.as === "cut" ? <del class="cut" role="img" aria-label="spaces removed" />
    : <span class={{ swap: b.text.length + (next?.text.length ?? 0) <= COLS / 2 }}>{b.as === "old" ? <Struck text={b.text} rest={(n) => b.text.slice(n)} /> : <ins>{b.text}</ins>}<Show when={next}>{(n) => <ins>{n().text}</ins>}</Show></span>}</For></>;
/** How an answered change ended: a small mark beside the file, its word on hover and for a screen reader. */
const Verdict = (p: { state: Card["state"] }) => {
  const word = () => (p.state === "accepted" ? "Accepted" : p.state === "rejected" ? "Rejected" : "Cancelled by Stop");
  return <span class={["verdict", p.state]} role="img" aria-label={word()} data-tip={word()}>
    <LineIcon d={p.state === "accepted" ? DRAWN.tick : p.state === "rejected" ? DRAWN.close : DRAWN.stopped} w={1.8} /></span>;
};
const EditCard = (p: { item: Card; ev: Ev<"approve_edit"> }) => {
  const lines = createMemo(() => diffLines(p.ev.diff || ""));
  const shown = createMemo(() => cardDiff(lines()));
  const count = (cls: string) => lines().filter((l) => l.cls === cls).length;
  const showDiff = () => post({ type: "show_diff", id: p.ev.id });
  const resolve = (approved: boolean) => answerEdit(p.item.id, p.ev.id, approved);
  // Once answered it folds to its first line, which stays where it was; a click there opens it again.
  const [open, setOpen] = createSignal(false);
  const waits = () => p.item.state === "open";
  const head = () => <>
    <strong>{p.ev.path}</strong><Show when={!waits()}><Verdict state={p.item.state} /></Show>
    <span class="stats"><Show when={count("diff-add")}><span class="stat-add">{"+" + count("diff-add")}</span></Show>{" "}<Show when={count("diff-del")}><span class="stat-del">{"-" + count("diff-del")}</span></Show></span></>;
  return (
    <div class="card" ref={(e) => { itemEl.set(p.item.id, e); }}>
      <Show when={waits()} fallback={<button type="button" class="card-head" aria-expanded={open() ? "true" : "false"} onClick={() => chat.still(() => { setOpen(!open()); flush(); })}>{head()}</button>}><div class="card-head">{head()}</div></Show>
      <Show when={waits() || open()}>
        <pre class="edit edit-bits"><For each={shown().lines} keyed={false}>{(l) => <span class={l().cls} style={wrapAt(l().text)}><Show when={l().bits} fallback={<Text of={l().text || " "} />}>{(bits) => <Edited bits={bits()} />}</Show></span>}</For></pre>
        <Show when={shown().more}><button type="button" class="more-lines" disabled={!waits()} onClick={showDiff}>{shown().more}</button></Show>
      </Show>
      <Show when={waits()}><div class="card-actions">
        <IconButton kind="primary" name="Accept" icon="tick" accept onPress={() => resolve(true)} />
        <IconButton kind="outline" name="Reject" icon="close" onPress={() => resolve(false)} />
        <Show when={s.shownDiff !== p.ev.id}><IconButton kind="outline" name="Open diff" icon="diff" onPress={showDiff} /></Show>
      </div></Show>
    </div>
  );
};

/** The answer to a card that goes away with it. */
function answered(id: number, m: { id: string; approved: boolean; [field: string]: unknown }): void {
  handOn(id);
  drop(id);
  personAnswered();
  post({ type: "approval", ...m });
}

// Hands-off waits 15 s for a card, counted from the last sign of the person: reading one or typing an answer takes longer.
let hereAt = 0;
const here = () => {
  if (Date.now() - hereAt < 2000 || !s.log.some((i) => i.k === "card" && i.state === "open")) return;
  hereAt = Date.now();
  post({ type: "here" });
};
for (const what of ["pointerdown", "keydown", "wheel"]) window.addEventListener(what, here, { passive: true });
window.addEventListener("keydown", acceptKey);
window.addEventListener("pointermove", (e) => { if (Math.abs(e.movementX) + Math.abs(e.movementY) > 2) here(); });  // not a mouse at rest

/** Hands-off went on without an answer: the step is in the list under the report. */
export function skipCard(req: string): void {
  const card = s.log.find((i) => i.k === "card" && i.ev.id === req);
  if (card) drop(card.id);
  personAnswered();
}

/** The person answered by typing in the chat: the card ends as its own buttons end it. */
export function typedAnswer(ev: Ev<"card_answered">): void {
  const card = s.log.find((i) => i.k === "card" && i.ev.id === ev.id && i.state === "open");
  if (card?.k !== "card") return;
  const type = card.ev.type;
  if (type === "approve_edit" || type === "ask") chat.still(() => { putItem(card.id, "card", (c) => { c.state = ev.state; c.answer = ev.text ?? ""; }); flush(); });
  else drop(card.id);
  if (type === "ask") resetAssistant();
  personAnswered();
}
/** A new worker starts: nobody waits on the cards of the one before. */
export function dropOpen(): void {
  for (const c of ovPending()) drop(c.id);
}

// ---- A command: once, for this chat, always, or not.
const CommandCard = (p: { item: Card; ev: Ev<"approve_command"> }) => {
  const rule = () => p.ev.remember?.project, prefix = () => (rule()?.kind === "prefix" ? rule()?.rule : undefined);
  const resolve = (approved: boolean, remember?: string) => answered(p.item.id, { id: p.ev.id, approved, ...(remember ? { remember } : {}) });
  const chatTip = () => (p.ev.host ? "Allow on " + p.ev.host + " this chat" : prefix() !== undefined ? "Allow in this chat:\n" + prefix() : "Allow this command in this chat");
  const alwaysTip = () => (p.ev.host ? "Always allow on " + p.ev.host + ":\n" + rule()?.rule + (prefix() !== undefined ? " ..." : "")
    : prefix() !== undefined ? "Always allow in this project:\n" + prefix() : "Always allow this command here");
  return (
    <div class="card" ref={(e) => { itemEl.set(p.item.id, e); }}>
      <Show when={command(p.ev).label}><div class={["cmd-label", { "host-label": !!p.ev.host }]}><Show when={p.ev.host}><HostIcon /></Show>{command(p.ev).label}</div></Show>
      <pre class="wrap">{command(p.ev).body}</pre>
      <Show when={p.ev.remember?.why}><div class="cmd-why">{p.ev.remember?.why}</div></Show>
      <Show when={p.ev.remember?.site}><div class="cmd-site">{p.ev.remember?.site}</div></Show>
      <Buttons item={p.item}>
        <IconButton kind="primary" name="Once" icon="tick" accept onPress={() => resolve(true)} />
        <Show when={p.ev.remember?.site}><button class="outline" data-tip="Always send there, this project" onClick={() => resolve(true, "site")}>Trust site</button></Show>
        <Show when={p.ev.remember?.chat}><button class="outline" data-tip={chatTip()} onClick={() => resolve(true, "chat")}>Session</button></Show>
        <Show when={rule()}><button class="outline" data-tip={alwaysTip()} onClick={() => resolve(true, "project")}>Always</button></Show>
        <IconButton kind="outline" name="Decline" icon="close" onPress={() => resolve(false)} />
      </Buttons>
    </div>
  );
};

// ---- Access outside the project, to a secrets file or to credentials.
const ACCESS_NAME: Record<string, string> = { always: "Always" };
const AccessCard = (p: { item: Card; ev: Ev<"approve_access"> }) => {
  const resolve = (choice: string) => answered(p.item.id, { id: p.ev.id, approved: choice !== "no", choice });
  const tip = (c: string) => (c === "once" ? "Allow this access once" : c !== "always" ? undefined : p.ev.kind === "env" ? "Always allow .env files here" : "Always allow this folder");
  return (
    <div class="card" ref={(e) => { itemEl.set(p.item.id, e); }}>
      <div class="cmd-label">{accessKind(p.ev)}</div>
      <div>{p.ev.question || "Allow access?"}</div>
      <Buttons item={p.item}>
        <For each={p.ev.choices ?? ["once"]} keyed={false}>{(c, i) => <Show when={c() === "once"} fallback={<button class={i === 0 ? "primary" : "outline"} data-tip={tip(c())} onClick={() => resolve(c())}>{ACCESS_NAME[c()] || c()}</button>}>
          <IconButton kind="primary" name="Once" icon="tick" tip={tip("once")} accept={p.ev.kind !== "credentials"} onPress={() => resolve("once")} /></Show>}</For>
        <IconButton kind="outline" name="Decline" icon="close" onPress={() => resolve("no")} />
      </Buttons>
    </div>
  );
};

// ---- A field on a card: the answer to a question, or a password.
/** It takes the keyboard from an empty message box or a button, never from another field, nor within a second of a key:
 *  somebody is typing. Enter sends while `lit` says so: the keyboard is here, and the words were begun when the card could be read. */
const Field = (p: { item: Card; class?: string; secret?: string; lit: (on: boolean) => void; send: () => void; box: (el: HTMLInputElement) => void }) => {
  let el: HTMLInputElement | undefined, began = 0, spent = 0;
  const came = performance.now(), early = () => !spent && began > 0 && began < came + READ_MS;
  const key = (e: KeyboardEvent) => {
    if (e.key !== "Enter" || e.isComposing) return;
    e.preventDefault();
    if (e.repeat) return;
    if (early()) { spent = e.timeStamp; p.lit(true); say("Not sent yet. Press Enter again to send it."); return; }  // for something else: it only lights the key
    if (spent && e.timeStamp - spent < PAUSE) return;
    const go = el?.closest(".card")?.querySelector<HTMLElement>("button.go");
    if (go && !inSight(go)) { go.scrollIntoView({ block: "nearest" }); return; }
    p.send();
  };
  onSettled(() => {
    const on = document.activeElement, free = on?.id === "input" || !on?.closest("input, textarea, [contenteditable], #term, #dialogs");
    if (free && !s.drafting && performance.now() - typedAt() > READ_MS) { el?.focus(); p.lit(document.activeElement === el); }
  });
  return <input ref={(e) => { el = e; p.box(e); }} class={p.class} type={p.secret ? "password" : "text"} autocomplete="off" spellcheck={p.secret ? "false" : undefined} aria-label={p.secret ?? "Your reply"} placeholder={p.secret ? undefined : "Your reply"}
    onFocus={() => p.lit(!early())} onBlur={() => p.lit(false)} onKeyDown={key}
    onInput={(e) => { if (!e.currentTarget.value) began = spent = 0; else began ||= performance.now(); p.lit(!early()); }} />;
};

// ---- A question.
const AskCard = (p: { item: Card; ev: Ev<"ask"> }) => {
  let ans: HTMLInputElement | undefined;
  const submit = () => {
    const text = ans?.value.trim() ?? "";
    if (!text) { ans?.focus(); return; }
    handOn(p.item.id);
    putItem(p.item.id, "card", (c) => { c.state = "replied"; c.answer = text; });
    resetAssistant();
    personAnswered();
    post({ type: "answer", id: p.ev.id, text });
  };
  const [lit, setLit] = createSignal(false);
  return (
    <div class="card ask-card" ref={(e) => { itemEl.set(p.item.id, e); }}>
      <div class="ask-label">Question</div>
      <div class="ask-q">{nodes(renderMarkdown(p.ev.question || "", false))}</div>
      <Buttons item={p.item}>
        <Field item={p.item} class="ask-input" lit={setLit} send={submit} box={(e) => { ans = e; }} />
        <IconButton kind="primary" name="Reply" icon="tick" enter off={!lit()} onPress={submit} />
      </Buttons>
    </div>
  );
};

// ---- ssh asks: trust a new host key, or a login / sudo password. The password goes to the agent once and is never
// kept: not in the chat, the store, the session file or any log.
const SshCard = (p: { item: Card; ev: Ev<"ssh_prompt"> }) => {
  let pw: HTMLInputElement | undefined;
  const isKey = () => p.ev.kind === "hostkey";
  // The strongest fingerprint ("256 SHA256:x addr (ED25519)" -> type + hash); the rest on hover.
  const prints = () => (isKey() ? p.ev.fingerprints ?? [] : []).map((f) => { const m = /(SHA256:\S+).*\((\w+)\)\s*$/.exec(f); return { kind: m?.[2] ?? "", hash: m?.[1] ?? f }; });
  const resolve = (approved: boolean) => {
    const secret = pw?.value;
    if (pw) pw.value = "";
    answered(p.item.id, { id: p.ev.id, approved, ...(approved && secret !== undefined ? { secret } : {}) });
  };
  const send = () => { if (pw?.value) resolve(true); };
  const [lit, setLit] = createSignal(false);
  return (
    <div class="card ssh-card" ref={(e) => { itemEl.set(p.item.id, e); }}>
      <div class="cmd-label host-label"><HostIcon />{p.ev.host || ""}</div>
      <div class="ssh-q">{sshTitle(p.ev)}</div>
      <Show when={isKey() || (p.ev.kind === "sudo" && p.ev.command)}>
        <pre class="wrap ssh-fp" data-tip={prints().length > 1 ? prints().slice(1).map((x) => x.kind + " " + x.hash).join("\n") : undefined}>
          <Show when={prints()[0]} fallback={isKey() ? "(no key)" : "$ " + p.ev.command}>{(x) => <><span class="ssh-kt">{x().kind}</span>{x().hash}</>}</Show></pre>
      </Show>
      <Show when={!isKey()}>
        <div class="ssh-pw">
          <Field item={p.item} secret={sshTitle(p.ev)} lit={setLit} send={send} box={(e) => { pw = e; }} />
          <button class={["icon-btn ssh-go go", { off: !lit() }]} data-tip={"Send once, never saved" + (lit() ? " (Enter)" : "")} aria-label="Send password" onClick={send}>
            <LineIcon d={ENTER} w={1.4} /></button>
        </div>
      </Show>
      <Buttons item={p.item}>
        <Show when={isKey()}><IconButton kind="primary" name="Trust" icon="tick" tip={"Save this key for " + (p.ev.host || "host")} onPress={() => resolve(true)} /></Show>
        <IconButton kind="outline" name="Decline" icon="close" onPress={() => resolve(false)} />
      </Buttons>
    </div>
  );
};

function pick<T extends CardEvent["type"]>(ev: CardEvent, t: T): Extract<CardEvent, { type: T }> | undefined { return is(ev, t) ? ev : undefined; }
function is<T extends CardEvent["type"]>(ev: CardEvent, t: T): ev is Extract<CardEvent, { type: T }> { return ev.type === t; }

export const ApprovalCard = (p: { item: Card }) => (
  <Switch>
    <Match when={pick(p.item.ev, "approve_edit")}>{(ev) => <EditCard item={p.item} ev={ev()} />}</Match>
    <Match when={pick(p.item.ev, "approve_command")}>{(ev) => <CommandCard item={p.item} ev={ev()} />}</Match>
    <Match when={pick(p.item.ev, "approve_access")}>{(ev) => <AccessCard item={p.item} ev={ev()} />}</Match>
    <Match when={pick(p.item.ev, "ask")}>{(ev) => <AskCard item={p.item} ev={ev()} />}</Match>
    <Match when={pick(p.item.ev, "ssh_prompt")}>{(ev) => <SshCard item={p.item} ev={ev()} />}</Match>
  </Switch>
);

/** Files changed outside mentat since the message being edited: what should happen to them? */
export const EditConfirm = (p: { item: Extract<Item, { k: "confirm" }> }) => {
  const choose = (code: EditCode) => { handOn(p.item.id); drop(p.item.id); submitEdit(code); };
  return (
    <div class="card edit-card" ref={(e) => { itemEl.set(p.item.id, e); }}>
      <div class="card-head">{p.item.ev.keep_only ? "Files can't be rolled back" : "Roll back files too?"}</div>
      <ul class="edit-risks"><For each={p.item.ev.risks ?? []} keyed={false}>{(r) => <li>{r()}</li>}</For></ul>
      <div class="card-actions">
        <Show when={!p.item.cancelled} fallback={<Cancelled />}>
          <Show when={!p.item.ev.keep_only}><button class="primary" data-tip="Saved first, can be undone" onClick={() => choose("rollback")}>Roll back</button></Show>
          <button class="outline" data-tip="Rewind the chat only" onClick={() => choose("keep")}>Keep files</button>
          <IconButton kind="outline" name="Cancel" icon="close" onPress={() => { handOn(p.item.id); cancelEdit(); }} />
        </Show>
      </div>
    </div>
  );
};
