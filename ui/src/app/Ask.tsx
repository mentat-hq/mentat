// Under the chart in the builder: a sentence to mentat changes it, as a hand would (src/mentat/chartask.py). What mentat has to ask back stands above
// the box with the columns that could be meant. That line always keeps its room.
import { createSignal, flush, For, onSettled, Show, untrack } from "solid-js";
import type { JSX } from "@solidjs/web";
import type { Chart, Long } from "../shared/charts";
import type { Column } from "./building";
import { FileIcon } from "./fileicons";
import { ask } from "./host";

interface Told { what?: Chart["what"]; long?: Long; ask?: string; columns?: readonly string[]; dropped?: boolean }
export interface Asking { Line: (p: { text: string }) => JSX.Element; Box: () => JSX.Element; /** What is open here ends: a question, or one that mentat still reads. */ end(): boolean; waits(): boolean }
/** now: the chart on the screen as mentat describes it. take: a chart that mentat made, false if it is there already. */
export function askBox(o: { path: string; now: () => unknown; columns: () => readonly Column[]; take: (what: Chart["what"], long?: Long) => boolean; say: (text: string) => void }): Asking {
  const [typed, setTyped] = createSignal(""), [waits, setWaits] = createSignal(false), [open, setOpen] = createSignal<Told | null>(null);
  let turn = 0, talk: { role: "user" | "assistant"; text: string }[] = [], box: HTMLInputElement | undefined;
  const end = (): boolean => {
    const on = untrack(waits), had = on || Boolean(untrack(open));
    if (on) { turn++; void ask({ type: "chart_ask", path: o.path, talk: [] }); }  // the newest question is the only one that counts
    talk = []; setWaits(false); setOpen(null);
    return had;
  };
  async function send(text: string): Promise<void> {
    if (!text.trim() || untrack(waits)) return;
    const mine = ++turn;
    talk = [...talk, { role: "user", text: text.trim() }];
    o.say(""); setWaits(true); flush();
    const got = await ask<Told>({ type: "chart_ask", path: o.path, now: o.now(), talk });
    if (mine !== turn) return;
    setWaits(false); setOpen(null);
    if (got.ask) { talk = [...talk, { role: "assistant", text: JSON.stringify({ ask: got.ask, columns: got.columns }) }]; setOpen(got); setTyped(""); }
    else { talk = []; flush(); if (got.what) { if (o.take(got.what, got.long)) setTyped(""); } else if (got.why) o.say(got.why); }
    flush();
  }
  const Line = (p: { text: string }): JSX.Element => <div class="cb-line" role="status"><Show when={!waits() && !p.text && open()} fallback={<span>{waits() ? "mentat is reading it" : p.text}</span>}>{(q) => <><span>{q().ask}</span><For each={(q().columns ?? []).flatMap((name) => o.columns().filter((c) => c.name === name))}>{(c) =>
    <button type="button" class="cb-idea" onClick={() => { void send(c.name); box?.focus(); }}><FileIcon name={c.kind} /><span>{c.name}</span></button>}</For></>}</Show></div>;
  const Box = (): JSX.Element => {
    onSettled(() => () => { end(); });
    return <form class="cb-ask" onSubmit={(e) => { e.preventDefault(); void send(untrack(typed)); }}>
      <input ref={(el) => { box = el; }} type="text" autocomplete="off" maxlength="500" placeholder="Ask mentat..." aria-label="Ask mentat to change this chart" readonly={waits()} value={typed()} onInput={(e) => { setTyped(e.currentTarget.value); flush(); }} />
      <Show when={waits()} fallback={<button type="submit" class={["icon-btn", "send-btn", { ready: typed().trim() !== "" }]} data-tip="Ask (Enter)" aria-label="Ask"><FileIcon name="enter" /></button>}>
        <button type="button" class="icon-btn cb-stop" data-tip="Stop (Esc)" aria-label="Stop" onClick={() => { end(); flush(); box?.focus(); }}><FileIcon name="stop" /></button></Show></form>;
  };
  return { Line, Box, end, waits: () => untrack(waits) };
}
