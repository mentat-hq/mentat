// The worker's timeline: its messages, its tool calls as one quiet line per group, the person's replies.
import { createMemo, For, Match, Show, Switch } from "solid-js";
import type { JSX } from "@solidjs/web";
import { LineIcon, MORE } from "../shared/chat/icons";
import { Markdown } from "../shared/Markdown";
import { groupLine } from "./model";
import type { CallRow, EndItem, GroupItem, Item, NoteRow, ReplyItem, Row, RunItem, SayItem, ThinkRow } from "./model";

// The command's last lines, one row each (cut with an ellipsis), or a quiet note while it prints nothing.
const Tail = (p: { lines: string[] }): JSX.Element =>
  <div class={["tail", { quiet: !p.lines.length }]}>
    <For each={p.lines} keyed={false} fallback={<div class="tl">No output yet</div>}>{(x) => <div class="tl" data-tip={x()}>{x()}</div>}</For>
  </div>;

const Call = (p: { row: CallRow }): JSX.Element => <>
  <div class={["st", { cur: p.row.cur }]} data-tip={p.row.rowTip}>
    <span class={["ic", p.row.look]}>{p.row.mark}</span>
    <span class="v">{p.row.verb}</span>
    <span class="tg" data-tip={p.row.tip}>{p.row.target}</span>
    <span class="d" data-tip={p.row.timeTip}>{p.row.time}</span>
  </div>
  <Show when={p.row.tail}>{(lines) => <Tail lines={lines()} />}</Show>
</>;
const Note = (p: { row: NoteRow }): JSX.Element =>
  <div class="st note"><span class="ic dim">·</span><span class="tg" data-tip={p.row.text}>{p.row.text}</span></div>;

const callRow = (r: Row): CallRow | undefined => (r.kind === "call" ? r : undefined);
const noteRow = (r: Row): NoteRow | undefined => (r.kind === "note" ? r : undefined);
const thinkRow = (r: Row): ThinkRow | undefined => (r.kind === "think" ? r : undefined);

function Group(p: { item: GroupItem; toggle: (id: number) => void }): JSX.Element {
  const line = createMemo(() => groupLine(p.item.rows));
  return <div class={["wk-group", { open: p.item.open }]}>
    <button aria-expanded={p.item.open ? "true" : "false"} onClick={() => p.toggle(p.item.id)}>
      <span><For each={line()} keyed={false}>{(part) => <>{part().text}<Show when={part().bad}>{" "}<span class="bad">{part().bad}</span></Show></>}</For></span>
      <LineIcon d={MORE} w={2} />
    </button>
    <div class="wk-steps">
      <For each={p.item.rows} keyed={(r) => r.id}>{(row) => <Switch>
        <Match when={callRow(row())}>{(r) => <Call row={r()} />}</Match>
        <Match when={noteRow(row())}>{(r) => <Note row={r()} />}</Match>
        <Match when={thinkRow(row())}>{(r) => <pre class="wk-think">{r().text}</pre>}</Match>
      </Switch>}</For>
    </div>
  </div>;
}

const run = (x: Item): RunItem | undefined => (x.kind === "run" ? x : undefined);
const say = (x: Item): SayItem | undefined => (x.kind === "say" ? x : undefined);
const group = (x: Item): GroupItem | undefined => (x.kind === "group" ? x : undefined);
const reply = (x: Item): ReplyItem | undefined => (x.kind === "reply" ? x : undefined);
const end = (x: Item): EndItem | undefined => (x.kind === "end" ? x : undefined);

export const Transcript = (p: { items: Item[]; toggle: (id: number) => void }): JSX.Element =>
  <For each={p.items} keyed={(x) => x.id}>{(item) => <Switch>
    <Match when={say(item())}>{(x) => <Markdown class="msg assistant" html={mentatMd.renderMarkdown(x().raw, x().streaming)} />}</Match>
    <Match when={group(item())}>{(x) => <Group item={x()} toggle={p.toggle} />}</Match>
    <Match when={reply(item())}>{(x) => <div class="msg user" data-turn={x().text}><span class="via">you to worker</span>{x().text}</div>}</Match>
    <Match when={run(item())}>{(x) => <div class="wk-run" data-tip={x().tip}>{x().text}</div>}</Match>
    <Match when={end(item())}>{(x) => <div class={["wk-end", x().look]}>{x().text}</div>}</Match>
  </Switch>}</For>;
