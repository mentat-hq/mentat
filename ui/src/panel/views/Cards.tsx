import type { JSX } from "@solidjs/web";
import { createMemo, createSignal, flush, For, Match, onSettled, Show, Switch } from "solid-js";
import { nodes } from "../../shared/dom";
import { cancelEdit, submitEdit, type EditCode } from "../edit";
import type { Ev } from "../events";
import { post } from "../host";
import { finishWork, resetAssistant } from "../run";
import type { CardEvent, Item, Waits } from "../store";
import { add, drop, itemEl, ovPending, putItem, s } from "../store";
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

// ---- An edit: its diff, and Accept, Reject or Open diff.
// VS Code's own codicons (check, close, diff; CC BY 4.0), as its inline chat and diff editor use them.
const CODICON = {
  check: "M13.6572 3.13573C13.8583 2.9465 14.175 2.95614 14.3643 3.15722C14.5535 3.35831 14.5438 3.675 14.3428 3.86425L5.84277 11.8642C5.64597 12.0494 5.33756 12.0446 5.14648 11.8535L1.64648 8.35351C1.45121 8.15824 1.45121 7.84174 1.64648 7.64647C1.84174 7.45121 2.15825 7.45121 2.35351 7.64647L5.50976 10.8027L13.6572 3.13573Z",
  close: "M13.85 13.1502C14.05 13.3502 14.05 13.6602 13.85 13.8602C13.75 13.9602 13.62 14.0102 13.5 14.0102C13.38 14.0102 13.24 13.9602 13.15 13.8602L8 8.71023L2.85 13.8602C2.75 13.9602 2.62 14.0102 2.5 14.0102C2.38 14.0102 2.24 13.9602 2.15 13.8602C1.95 13.6602 1.95 13.3502 2.15 13.1502L7.3 8.00023L2.15 2.85023C1.95 2.65023 1.95 2.34023 2.15 2.14023C2.35 1.94023 2.66 1.94023 2.86 2.14023L8.01 7.29023L13.16 2.14023C13.36 1.94023 13.67 1.94023 13.87 2.14023C14.07 2.34023 14.07 2.65023 13.87 2.85023L8.72 8.00023L13.87 13.1502H13.85Z",
  diff: "M5.5 2H2.5C1.673 2 1 2.673 1 3.5V12.5C1 13.327 1.673 14 2.5 14H5.5C6.327 14 7 13.327 7 12.5V3.5C7 2.673 6.327 2 5.5 2ZM2.5 3H5.5C5.775 3 6 3.224 6 3.5V5H2V3.5C2 3.224 2.225 3 2.5 3ZM5.5 13H2.5C2.225 13 2 12.776 2 12.5V6H6V12.5C6 12.776 5.775 13 5.5 13ZM13.5 2H10.5C9.673 2 9 2.673 9 3.5V12.5C9 13.327 9.673 14 10.5 14H13.5C14.327 14 15 13.327 15 12.5V3.5C15 2.673 14.327 2 13.5 2ZM10.5 3H13.5C13.775 3 14 3.224 14 3.5V8H10V3.5C10 3.224 10.225 3 10.5 3ZM13.5 13H10.5C10.225 13 10 12.776 10 12.5V10H14V12.5C14 12.776 13.775 13 13.5 13Z",
};
const IconButton = (p: { kind: "primary" | "outline"; name: string; path: string; onPress: () => void }) => (
  <button class={[p.kind, "ic"]} aria-label={p.name} data-tip={p.name} onClick={() => p.onPress()}>
    <svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d={p.path} /></svg></button>
);
/** A diff's lines with their looks. "---" and "+++" are the header only before the first "@@": later a file's own line. */
function diffLines(diff: string): { text: string; cls: string }[] {
  let inside = false;
  return diff.split("\n").map((text) => {
    const hunk = text.startsWith("@@");
    inside = !text.startsWith("diff --git") && (inside || hunk || /^(-(?!--)|\+(?!\+\+))/.test(text));  // some diffs have no "@@"
    return { text, cls: hunk ? "diff-hunk" : inside && text.startsWith("+") ? "diff-add" : inside && text.startsWith("-") ? "diff-del" : "diff-ctx" };
  });
}

/** The person's yes or no to an edit. */
function answerEdit(id: number, req: string, approved: boolean): void {
  chat.still(() => { putItem(id, "card", (c) => { c.state = approved ? "accepted" : "rejected"; }); flush(); });
  personAnswered();
  post({ type: "approval", id: req, approved });
}
// A card shows a change without a box that scrolls: about ROWS rows, counted for a narrow panel, then a row that opens the rest.
const ROWS = 24, COLS = 40, LONGEST = COLS * 8;
interface CardDiff { lines: { text: string; cls: string }[]; more: string }
/** What the card draws of a change. The file is named above it, so the "---", "+++" and first "@@" go; a later "@@" is a gap. */
function cardDiff(all: { text: string; cls: string }[]): CardDiff {
  const rows = (t: string) => Math.ceil(Math.min(t.length || 1, LONGEST) / COLS);
  const body = all.slice(all.findIndex((l) => l.cls !== "diff-ctx" || !/^(---|\+\+\+) /.test(l.text)))
    .filter((l, i) => !(i === 0 && l.cls === "diff-hunk") && !l.text.startsWith("\\"))
    .map((l) => (l.cls === "diff-hunk" ? { ...l, text: "⋯" } : { ...l, text: l.text.replace(/\t/g, "    ") }));
  const blank = (l?: { text: string }) => !!l && !l.text.trim();
  const last = body.findLastIndex((l) => /diff-(add|del)/.test(l.cls)), tail = last < 0 ? -1 : body.findIndex((l, i) => i > last && blank(l));
  if (tail > 0) body.length = tail;  // what follows a blank line after the last change says nothing about it
  while (blank(body.at(-1))) body.pop();
  while (blank(body[0])) body.shift();
  let used = 0, end = body.findIndex((l) => (used += rows(l.text)) > ROWS);  // the first line that has no room
  if (end < 0) end = body.length;
  if (body.length - end <= 3 && body.slice(end).every((l) => rows(l.text) === 1)) end = body.length;  // sooner read than opened
  end = Math.min(body.length, Math.max(end, 1));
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
/** How an answered change ended: a small mark beside the file, its word on hover and for a screen reader. */
const Verdict = (p: { state: Card["state"] }) => {
  const word = () => (p.state === "accepted" ? "Accepted" : p.state === "rejected" ? "Rejected" : "Cancelled by Stop");
  return <span class={["verdict", p.state]} role="img" aria-label={word()} data-tip={word()}>
    <svg width="12" height="12" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d={p.state === "accepted" ? CODICON.check : p.state === "rejected" ? CODICON.close : "M3 7.5h10v1H3z"} /></svg></span>;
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
        <pre class="edit"><For each={shown().lines} keyed={false}>{(l) => <span class={l().cls} style={wrapAt(l().text)}><For each={pieces(l().text || " ")} keyed={false}>{(part) => <>{part()}<wbr /></>}</For></span>}</For></pre>
        <Show when={shown().more}><button type="button" class="more-lines" disabled={!waits()} onClick={showDiff}>{shown().more}</button></Show>
      </Show>
      <Show when={waits()}><div class="card-actions">
        <IconButton kind="primary" name="Accept" path={CODICON.check} onPress={() => resolve(true)} />
        <IconButton kind="outline" name="Reject" path={CODICON.close} onPress={() => resolve(false)} />
        <Show when={s.shownDiff !== p.ev.id}><IconButton kind="outline" name="Open diff" path={CODICON.diff} onPress={showDiff} /></Show>
      </div></Show>
    </div>
  );
};

/** The answer to a card that goes away with it. */
function answered(id: number, m: { id: string; approved: boolean; [field: string]: unknown }): void {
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
        <button class="primary" onClick={() => resolve(true)}>Once</button>
        <Show when={p.ev.remember?.site}><button class="outline" data-tip="Always send there, this project" onClick={() => resolve(true, "site")}>Trust site</button></Show>
        <Show when={p.ev.remember?.chat}><button class="outline" data-tip={chatTip()} onClick={() => resolve(true, "chat")}>Session</button></Show>
        <Show when={rule()}><button class="outline" data-tip={alwaysTip()} onClick={() => resolve(true, "project")}>Always</button></Show>
        <button class="outline" onClick={() => resolve(false)}>Decline</button>
      </Buttons>
    </div>
  );
};

// ---- Access outside the project, to a secrets file or to credentials.
const ACCESS_NAME: Record<string, string> = { once: "Once", always: "Always" };
const AccessCard = (p: { item: Card; ev: Ev<"approve_access"> }) => {
  const resolve = (choice: string) => answered(p.item.id, { id: p.ev.id, approved: choice !== "no", choice });
  const tip = (c: string) => (c === "once" ? "Allow this access once" : c !== "always" ? undefined : p.ev.kind === "env" ? "Always allow .env files here" : "Always allow this folder");
  return (
    <div class="card" ref={(e) => { itemEl.set(p.item.id, e); }}>
      <div class="cmd-label">{accessKind(p.ev)}</div>
      <div>{p.ev.question || "Allow access?"}</div>
      <Buttons item={p.item}>
        <For each={p.ev.choices ?? ["once"]} keyed={false}>{(c, i) => <button class={i === 0 ? "primary" : "outline"} data-tip={tip(c())} onClick={() => resolve(c())}>{ACCESS_NAME[c()] || c()}</button>}</For>
        <button class="outline" onClick={() => resolve("no")}>Decline</button>
      </Buttons>
    </div>
  );
};

// ---- A question.
const AskCard = (p: { item: Card; ev: Ev<"ask"> }) => {
  let ans: HTMLInputElement | undefined;
  const submit = () => {
    const text = ans?.value.trim() ?? "";
    putItem(p.item.id, "card", (c) => { c.state = "replied"; c.answer = text; });
    resetAssistant();
    personAnswered();
    post({ type: "answer", id: p.ev.id, text });
  };
  onSettled(() => { ans?.focus(); });
  return (
    <div class="card ask-card" ref={(e) => { itemEl.set(p.item.id, e); }}>
      <div class="ask-label">Question</div>
      <div class="ask-q">{nodes(renderMarkdown(p.ev.question || "", false))}</div>
      <Buttons item={p.item}>
        <input ref={(e) => { ans = e; }} class="ask-input" placeholder="Type your reply and press Enter..." onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); submit(); } }} />
        <button class="ask-reply-btn" onClick={submit}>Reply</button>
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
  onSettled(() => { setTimeout(() => pw?.focus(), 0); });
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
          <input ref={(e) => { pw = e; }} type="password" autocomplete="off" spellcheck="false" aria-label={sshTitle(p.ev)} onKeyDown={(e) => { if (e.key === "Enter" && pw?.value) { e.preventDefault(); send(); } }} />
          <button class="icon-btn ssh-go" data-tip="Send once, never saved" aria-label="Send password" onClick={send}>
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8h9.5M8.5 4l4 4-4 4" /></svg></button>
        </div>
      </Show>
      <Buttons item={p.item}>
        <Show when={isKey()}><button class="primary" data-tip={"Save this key for " + (p.ev.host || "host")} onClick={() => resolve(true)}>Trust</button></Show>
        <button class="outline" onClick={() => resolve(false)}>Decline</button>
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
  const choose = (code: EditCode) => { drop(p.item.id); submitEdit(code); };
  return (
    <div class="card edit-card" ref={(e) => { itemEl.set(p.item.id, e); }}>
      <div class="card-head">{p.item.ev.keep_only ? "Files can't be rolled back" : "Roll back files too?"}</div>
      <ul class="edit-risks"><For each={p.item.ev.risks ?? []} keyed={false}>{(r) => <li>{r()}</li>}</For></ul>
      <div class="card-actions">
        <Show when={!p.item.cancelled} fallback={<Cancelled />}>
          <Show when={!p.item.ev.keep_only}><button class="primary" data-tip="Saved first, can be undone" onClick={() => choose("rollback")}>Roll back</button></Show>
          <button class="outline" data-tip="Rewind the chat only" onClick={() => choose("keep")}>Keep files</button>
          <button class="outline" onClick={() => cancelEdit()}>Cancel</button>
        </Show>
      </div>
    </div>
  );
};
