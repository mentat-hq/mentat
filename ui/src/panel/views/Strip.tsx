// The strip on top of the Overview: the pictures the person attached to this chat, and the plans and reports saved in it.
import { createSignal, For, Show } from "solid-js";
import type { JSX } from "@solidjs/web";
import { shortDur } from "../../shared/format";
import type { ContextSaved } from "../events";
import { all, ofLog, s } from "../store";
import { imgSrc } from "./Attach";
import { chatSaved, cxSend } from "./Context";
import { Icon, isIcon } from "./OvParts";
import type { IconName } from "./OvParts";

export interface Art { key: string; t: string; at: number; ico: IconName; img: string; open: () => void }

const [cols, setCols] = createSignal(2);
const [from, setFrom] = createSignal(0);
export function stripWidth(px: number): void { setCols(px < 380 ? 2 : px < 560 ? 3 : 4); }

/** A message's id starts with the time it was sent (newMid in chat.ts). 0 for any other id. */
function midTime(mid: string): number {
  const t = /^u[0-9a-z]{9,}$/.test(mid) ? parseInt(mid.slice(1, 9), 36) : 0;
  return t <= Date.now() ? t : 0;
}
/** "median-plan.md" is the plan "Median plan". Any other file keeps its name. */
function nameOf(x: ContextSaved): string {
  if (!/^(plan|report)$/.test(x.kind)) return x.name;
  const t = x.name.replace(/\.\w+$/, "").replace(/[-_]+/g, " ").trim();
  return t.charAt(0).toUpperCase() + t.slice(1);
}
/** Newest first. No clock in here: the pictures are long texts, so they are gathered only when the chat changes. */
export function artifacts(goTo: (id: number) => void): Art[] {
  const pics = ofLog(() => all("user")).flatMap((u) => u.images.map((b): Omit<Art, "t"> => ({ key: "", at: u.at || midTime(u.mid), ico: "screenshot", img: imgSrc(b), open: () => goTo(u.id) })));
  const saved = chatSaved().map((x): Art => ({ key: "saved:" + x.name, t: x.title || nameOf(x), at: x.at * 1000, img: "",
    ico: x.kind === "report" ? "rules" : isIcon(x.kind) ? x.kind : "file", open: () => cxSend({ op: "open", what: "saved", name: x.name }) }));
  return [...pics.map((x, i): Art => ({ ...x, key: "pic:" + i, t: pics.length > 1 ? "Picture " + (i + 1) : "Picture" })).reverse(), ...saved].sort((a, b) => b.at - a.at);
}

const Card = (p: { a: Art }): JSX.Element =>
  <button class="ov-card" data-act={p.a.key} onClick={() => p.a.open()}>
    <span class="im"><Show when={p.a.img} fallback={<Icon name={p.a.ico} w={1.4} />}><img src={p.a.img} alt="" /></Show></span>
    <span class="cp"><b>{p.a.t}</b><i>{p.a.at ? shortDur((s.now - p.a.at) / 1000) : ""}</i></span>
  </button>;

export function Strip(p: { arts: Art[] }): JSX.Element {
  const at = () => Math.max(0, Math.min(from(), p.arts.length - cols()));
  const Arrow = (q: { by: -1 | 1; name: string }) =>
    <button disabled={q.by < 0 ? !at() : at() + cols() >= p.arts.length} aria-label={q.name} data-tip={q.name} onClick={() => setFrom(Math.max(0, at() + q.by * cols()))}><Icon name="chev" w={1.6} /></button>;
  return <>
    <Show when={p.arts.length > cols()}><span class="ov-pg"><Arrow by={-1} name="Newer" /><Arrow by={1} name="Older" /></span></Show>
    <div class="ov-strip" style={{ "--cards": cols() }}><For each={p.arts.slice(at(), at() + cols())} keyed={(a) => a.key}>{(a) => <Card a={a()} />}</For></div>
  </>;
}
