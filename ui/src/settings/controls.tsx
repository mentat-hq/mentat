// One control per kind of setting. Each gets its row's spec and writes back with setValue or send.
import { type Component, createEffect, createSignal, flush, For, onSettled, Show } from "solid-js";
import { type Option, send, sitesOf, type Spec } from "./messages";
import { DOWN, LineIcon } from "../shared/chat/icons";
import { ComboArrow, Turn, Icon, XIcon } from "./icons";
import { Prs } from "./prs";
import { list, rev, s, setValue, text, tf, visits } from "./store";

type Control = Component<{ spec: Spec }>;
type Key = KeyboardEvent & { currentTarget: HTMLElement };

const Toggle: Control = (p) => <button class="toggle" role="switch" aria-label={p.spec.label} aria-checked={tf(p.spec.value)} onClick={() => setValue(p.spec, !p.spec.value)} />;

function Input(p: { spec: Spec; ref?: (el: HTMLInputElement) => void; onKey?: (e: Key) => void }) {
  let input!: HTMLInputElement;
  const saved = () => (p.spec.value == null ? "" : String(p.spec.value));
  const commit = () => { const v = input.value.trim(); if (v !== text(p.spec.value)) setValue(p.spec, v); };
  // Never over what the person is typing.
  createEffect(() => [rev(), saved()] as const, ([, v]) => { if (document.activeElement !== input) input.value = v; });
  return <input class={["text", { mono: Boolean(p.spec.mono) }]} type="text" spellcheck="false" placeholder={p.spec.placeholder || ""} aria-label={p.spec.label}
    ref={(el) => { input = el; p.ref?.(el); }} onChange={commit}
    onKeyDown={(e) => { p.onKey?.(e); if (e.defaultPrevented) return; if (e.key === "Enter") { e.preventDefault(); commit(); input.blur(); } else if (e.key === "Escape" && input.value !== saved()) { e.preventDefault(); input.value = saved(); } }} />;
}

// Own dropdown instead of a datalist: a datalist filters by the current text (so only the saved
// model showed) and its native popup flickers in webviews.
const Combo: Control = (p) => {
  let wrap!: HTMLElement, input!: HTMLInputElement, box!: HTMLElement;
  const [open, setOpen] = createSignal(false);
  const opts = () => { const fixed = p.spec.fixed || []; return [...fixed, ...s.models.filter((m) => !fixed.includes(m))]; };
  const show = (on: boolean) => { setOpen(on); flush(); };
  const items = () => Array.from(box.querySelectorAll<HTMLElement>(".combo-opt"));
  onSettled(() => {
    const away = (e: MouseEvent) => { if (!(e.target instanceof Node && wrap.contains(e.target))) show(false); };
    document.addEventListener("click", away);
    return () => document.removeEventListener("click", away);
  });
  const pick = (e: Event, v: string) => {
    e.stopPropagation();
    input.value = v;
    show(false);
    if (v !== text(p.spec.value)) setValue(p.spec, v);
  };
  const onListKey = (e: Key) => {
    const all = items(), at = all.findIndex((o) => o === document.activeElement);
    if (e.key === "ArrowDown" && at < all.length - 1) { e.preventDefault(); all[at + 1]?.focus(); }
    if (e.key === "ArrowUp") { e.preventDefault(); (at > 0 ? all[at - 1] : input)?.focus(); }
  };
  // The dropdown has Esc first; the next one leaves Settings.
  const esc = (e: Key) => { if (e.key === "Escape" && open()) { e.preventDefault(); show(false); input.focus(); } };
  return <div class={["combo", { open: open() }]} ref={(el) => { wrap = el; }} onKeyDown={esc}>
    <Input spec={p.spec} ref={(el) => { input = el; }} onKey={(e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); show(true); items()[0]?.focus(); }
      esc(e);
    }} />
    <button class="combo-btn" aria-label={"Choose " + p.spec.label} tabindex="-1" onClick={(e) => { e.stopPropagation(); show(!open()); }}><ComboArrow /></button>
    <div class="combo-list" role="listbox" ref={(el) => { box = el; }} onKeyDown={onListKey}>
      <Show when={open()}>
        <For each={opts()} fallback={<span class="combo-empty">No models found</span>}>{(v) =>
          <button class={["combo-opt", { on: v === text(p.spec.value) }]} role="option" onClick={(e) => pick(e, v)}>{v || "default"}</button>}</For>
      </Show>
    </div>
  </div>;
};
const Text: Control = (p) => <Show when={p.spec.suggest === "models"} fallback={<Input spec={p.spec} />}><Combo spec={p.spec} /></Show>;

// What a choice shows instead of its name, which is then its hover word: a drawing of icons.tsx, or fewer letters.
const SHORT: Record<string, string> = { "90 days": "90d", "30 days": "30d", "7 days": "7d" };
const drawn = (spec: Spec, v: string) => (spec.preview === "rail" ? "rail-" + v : v === "forever" ? v : "");
const Segmented: Control = (p) => {
  const tip = (o: Option) => (drawn(p.spec, o.value) || SHORT[o.value] ? [o.value[0]?.toUpperCase() + o.value.slice(1), o.about].filter(Boolean).join(" · ") : o.about || undefined);
  const [hover, setHover] = createSignal<string | null>(() => { rev(); return null; });  // looked at, not chosen
  const look = (v: string | null) => { setHover(v); flush(); };
  const now = () => hover() ?? text(p.spec.value);
  const Choices = () => <>
    <div class="seg" role="group" aria-label={p.spec.label}>
      <For each={p.spec.options} keyed={(o: Option) => o.value}>{(o) =>
        <button aria-pressed={tf(o().value === p.spec.value)} aria-label={o().value} data-tip={tip(o())} onMouseEnter={() => look(o().value)} onFocus={() => look(o().value)} onMouseLeave={() => look(null)}
          onClick={() => { if (p.spec.value !== o().value) { setValue(p.spec, o().value); look(null); } }}><Show when={drawn(p.spec, o().value)} fallback={SHORT[o().value] || o().value}>{(name) => <Icon name={name()} />}</Show></button>}</For>
    </div>
  </>;
  return <Show when={p.spec.preview === "rail"} fallback={<div><Choices /></div>}>
    <div class="seg-wrap"><div><Choices /></div><div class="preview"><RailPreview value={now()} /></div></div>
  </Show>;
};

/** A few positions, an icon each (icons.tsx, by the option's name): the knob slides to the chosen one. The words are in the tips. */
const Slide: Control = (p) => {
  const at = () => Math.max(0, (p.spec.options || []).findIndex((o) => o.value === p.spec.value));
  const onKey = (e: Key) => {
    const step = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 }[e.key], next = p.spec.options?.[at() + (step || 0)];
    if (!step) return;
    e.preventDefault();
    if (!next) return;
    e.currentTarget.querySelectorAll<HTMLElement>("button")[at() + step]?.focus();
    setValue(p.spec, next.value);
  };
  return <div class="slide" role="radiogroup" aria-label={p.spec.label} style={{ "--at": at() }} onKeyDown={onKey}>
    <For each={p.spec.options} keyed={(o: Option) => o.value}>{(o, i) =>
      <button role="radio" aria-checked={tf(i() === at())} tabindex={i() === at() ? "0" : "-1"} aria-label={o().about || o().value} data-tip={o().about || o().value}
        onClick={() => { if (p.spec.value !== o().value) setValue(p.spec, o().value); }}><Icon name={o().value} /></button>}</For>
  </div>;
};

// Preview of the turn rail, built from the chat panel's own rail markup and CSS (media/rail.*).
// Shows the real rail's scrolled-up state (a middle turn active, jump-to-latest shown), the only
// state where every style shows all its parts. No "busy" pulse: the chat only pulses during a run.
function RailPreview(p: { value: string }) {
  return <Show when={p.value || "line"} keyed>{(v) => {
    const n = v === "dots" ? 8 : 7;  // 8 is where the dots start to stretch; more overflow the box
    let dots!: HTMLElement;
    onSettled(() => { shapeMarks(dots.children); });
    return <div class={"pv rail-" + v}>
      <div class="turn-rail on">
        <div class="turn-dots" ref={(el) => { dots = el; }}>
          <For each={[...Array(n).keys()]}>{(i) => <button class={["turn-dot", { active: i === n - 3 }]} />}</For>
        </div>
        <button class="jump-latest on"><LineIcon d={DOWN} w={1.4} /></button>
      </div>
      <div class="pv-bars">
        <For each={[{ w: 70, right: false }, { w: 50, right: true }, { w: 62, right: false }, { w: 56, right: true }, { w: 44, right: false }]}>{(b) =>
          <span style={{ width: b.w + "%", "margin-left": b.right ? "auto" : undefined }} />}</For>
      </div>
    </div>;
  }}</Show>;
}

const low = matchMedia("(max-height: 519px)"), LINES = () => (low.matches ? 2 : 4), LINE = 28;  // of commands in the box, and the height of one (settings.css .chips)
interface Chip { text: string; tip?: string; mark?: string }
/** A box of names with a field above it that adds one. `add` gets what was typed, in pieces, without what is there already;
 *  its answer is whether the field can be emptied. */
const ChipBox = (p: { items: Chip[]; what: string; label: string; placeholder?: string; turned?: string; add: (names: string[]) => boolean; remove: (at: number) => void; ref?: (el: HTMLInputElement) => void; off?: string }) => {
  let input!: HTMLInputElement, box!: HTMLElement;
  const items = () => p.items.map((x) => x.text);
  // The box never grows: it shows LINES() lines of the commands, and two arrows turn to the next ones.
  const [pages, setPages] = createSignal<number[]>([]);  // which page each command is on
  const [turned, setTurned] = createSignal<number>(() => { visits(); p.turned; return 0; });
  const last = () => Math.max(0, ...pages()), page = () => Math.min(turned(), last());
  const measure = () => {
    const tops = Array.from(box.querySelectorAll<HTMLElement>(".chip"), (c) => c.offsetTop), lines = [...new Set(tops)];
    setPages(tops.map((y) => Math.floor(lines.indexOf(y) / LINES())));
  };
  const turnTo = (at: number) => { measure(); flush(); setTurned(pages()[at] ?? 0); flush(); };
  createEffect(() => items().join("\n"), measure);
  onSettled(() => {
    const size = new ResizeObserver(measure);  // also when its tab shows: before that nothing has a place
    size.observe(box);
    return () => size.disconnect();
  });
  const range = () => `${pages().indexOf(page()) + 1}–${pages().lastIndexOf(page()) + 1} of ${pages().length}`;
  const Arrow = (q: { by: number; label: string }) => <button aria-label={q.label} aria-disabled={tf(page() + q.by < 0 || page() + q.by > last())}
    onClick={() => { setTurned(Math.min(last(), Math.max(0, page() + q.by))); flush(); }}><Turn back={q.by < 0} /></button>;
  const add = () => {
    const have = items(), fresh: string[] = [];
    for (const raw of input.value.split(/[\n,]/)) {
      const c = raw.trim().replace(/\s+/g, " ");
      if (!c) continue;
      const el = box.children[have.indexOf(c)];
      if (el) turnTo(have.indexOf(c));
      if (el) { el.classList.add("flash"); el.scrollIntoView({ block: "nearest" }); setTimeout(() => el.classList.remove("flash"), 700); }
      else if (!fresh.includes(c)) fresh.push(c);
    }
    input.focus();
    if (!fresh.length || p.add(fresh)) input.value = "";
    if (fresh.length && items().length > have.length) turnTo(items().length - 1);
  };
  const remove = (at: number) => {
    const gone = box.children[at];
    p.remove(at);  // the commands lose it at once, the sites when the agent has answered
    const left = [...box.querySelectorAll<HTMLElement>(".chip:not(.away) button")].filter((b) => b.parentElement !== gone);
    (left[Math.max(0, at - pages().indexOf(page()) - 1)] || input).focus();
  };
  return <div>
    <Show when={last() > 0}><span class="chips-turn"><Arrow by={-1} label={p.what + " before"} /><span>{range()}</span><Arrow by={1} label={"More " + p.what.toLowerCase()} /></span></Show>
    <div class={["chips-add", { off: Boolean(p.off) }]} data-tip={p.off || undefined}>
      <input type="text" disabled={Boolean(p.off)} spellcheck="false" autocomplete="off" placeholder={p.placeholder || ""} aria-label={"Add to " + p.label}
        ref={(el) => { input = el; p.ref?.(el); }} onKeyDown={(e) => {
          if (e.key === "Enter") { e.preventDefault(); add(); }
          else if (e.key === "Escape" && input.value) { e.preventDefault(); input.value = ""; }
        }} />
      <button disabled={Boolean(p.off)} aria-label="Add" data-tip="Add" onClick={add}><Icon name="plus" /></button>
    </div>
    <div class="chips" aria-live="polite" style={{ "--up": page() * -LINES() * LINE + "px" }} ref={(el) => { box = el; }}>
      <For each={items()}>{(name, i) => <span class={["chip", { away: pages()[i()] !== page() }]} data-tip={p.items[i()]?.tip || name}><Show when={p.items[i()]?.mark}>{(m) => <i class="mark"><Icon name={m()} /></i>}</Show><span>{name}</span>
        <button data-tip={"Remove " + name} aria-label={"Remove " + name} onClick={() => remove(i())}><XIcon /></button></span>}</For>
    </div>
  </div>;
};

const Chips: Control = (p) => <ChipBox items={list(p.spec.value).map((text) => ({ text }))} what="Commands" label={p.spec.label} placeholder={p.spec.placeholder}
  add={(names) => { setValue(p.spec, [...list(p.spec.value), ...names]); return true; }} remove={(at) => setValue(p.spec, list(p.spec.value).filter((_, i) => i !== at))} />;

// Whether commands run in the sandbox. The line under it is always there, so the reason moves nothing.
const State: Control = (p) => {
  const why = () => sitesOf(p.spec)?.sandbox;
  return <><span class={["state", { off: Boolean(why()) }]}>{why() === undefined ? "…" : why() ? "Off" : "On"}</span><p class="why">{why()}</p></>;
};

// Whether sites can be added, and for how many more minutes. The agent ends it, this only counts along.
const [minutes, setMinutes] = createSignal(0);
let end = 0, seen = "", tick: number | undefined;
const count = () => {
  clearTimeout(tick);
  const left = Math.max(0, end - Date.now());
  setMinutes(Math.ceil(left / 60000));
  if (left) tick = window.setTimeout(() => { count(); flush(); }, left % 60000 + 50);
};
const Trust: Control = (p) => {
  let asked = 0;
  createEffect(() => { const now = sitesOf(p.spec); return [now?.open || 0, now?.id] as const; }, ([open, id]) => {
    const news = `${id} ${open}`;  // the same one again when this part is shown again: it counts from when it came
    if (news !== seen) { seen = news; end = Date.now() + open * 1000; }
    count();
  });
  return <span class="trust"><Show when={minutes()}><span class="left">{minutes()} min</span></Show>
    <button class="toggle" role="switch" aria-label={p.spec.label} aria-checked={tf(minutes() > 0)} onClick={() => send({ type: "sites", act: "allow", on: !minutes(), id: "allow" + ++asked })} /></span>;
};

// The trusted sites. The agent keeps both lists and checks each name, so a chip shows once it has answered.
const TrustedSites: Control = (p) => {
  let input: HTMLInputElement | undefined;
  const all = () => sitesOf(p.spec);
  const [where, setWhere] = createSignal<"project" | "every">("project");
  const [error, setError] = createSignal("");
  let asked = 0, typed: string | undefined;
  createEffect(all, (now) => {
    if (typed === undefined || now?.id !== String(asked)) return;
    const [first, ...more] = now.refused;
    setError(first ? `${first.site}: ${first.why}${more.length ? `, and ${more.length} more` : ""}` : "");
    if (typed && input?.value === typed) input.value = now.refused.map((x) => x.site).join(", ");
    typed = undefined;
  });
  const change = (act: "add" | "remove", names: string[]) => {
    typed = act === "add" ? input?.value || "" : "";
    send({ type: "sites", act, names, every: where() === "every", id: String(++asked) });
  };
  return <div class="sites">
    <div class="seg" role="group" aria-label="Which projects">
      <For each={["project", "every"] as const}>{(w) => <button aria-pressed={tf(where() === w)} onClick={() => { setWhere(w); setError(""); flush(); }}>
        {(w === "project" ? "This project " : "Every project ") + (all()?.[w].length ?? "")}</button>}</For>
    </div>
    <ChipBox items={(all()?.[where()] || []).map((x) => ({ text: x.site, ...(x.remote ? { tip: "This project's git remote", mark: "build" } : {}) }))} what="Sites" label={p.spec.label}
      placeholder={p.spec.placeholder} off={minutes() ? "" : "Allow trusting new sites first"} turned={where()} ref={(el) => { input = el; el.addEventListener("input", () => { setError(""); flush(); }); }}
      add={(names) => { change("add", names); return false; }} remove={(at) => change("remove", [all()?.[where()][at]?.site || ""])} />
    <Show when={error()}><p class="sites-no" role="alert">{error()}</p></Show>
  </div>;
};

// One-shot actions (pickers, Ollama service): a button, no stored value.
// Row buttons are neutral, an icon with its word on hover; the accent is kept for what is on or chosen (toggles, segments, Add).
// A destructive one is in the danger tone and asks once in place before it acts (issue 323). twice: it asks too, in the neutral tone.
function ActBtn(p: { tip: string; icon: string; danger?: boolean; twice?: boolean; disabled?: boolean; hidden?: boolean; onGo: () => void }) {
  const [asks, setAsks] = createSignal(false);
  let timer: number | undefined, since = 0;
  const arm = (on: boolean) => { clearTimeout(timer); setAsks(on); flush(); }, careful = () => p.danger || p.twice;
  return <button class={["act", { danger: Boolean(p.danger), armed: asks() }]} disabled={p.disabled} hidden={p.hidden} aria-label={asks() ? "Press again: " + p.tip : p.tip} data-tip={asks() ? "Press again" : p.tip}
    onKeyDown={(e) => { if (e.repeat && careful()) e.preventDefault(); }}
    onClick={() => {
      if (careful() && !asks()) {
        arm(true);
        since = performance.now();
        timer = window.setTimeout(() => arm(false), 3000);
        return;
      }
      if (asks() && performance.now() - since < 300) return;  // the second half of a double-click
      if (asks()) arm(false);
      p.onGo();
    }}><Icon name={p.icon} /></button>;
}
const act = (action: string) => () => send({ type: "action", action });

// The hover word: "Edit agent rules". A row that already starts with the button's word is its own.
const verb = ({ button = "Open", label }: Spec) => (label.startsWith(button) ? label : `${button} ${label[0]?.toLowerCase()}${label.slice(1)}`);
const Action: Control = (p) => <div class="acts"><ActBtn tip={verb(p.spec)} icon={p.spec.icon || "edit"} danger={p.spec.danger} onGo={() => send({ type: "action", action: p.spec.action || "" })} /></div>;

// Ollama: one button for what can be done now (Start when it is down, Stop when it is up).
const Service: Control = (p) => <div class="acts">
  <Show when={p.spec.ollama?.running} fallback={<ActBtn tip="Start" icon="play" onGo={act("start")} />}><ActBtn tip="Stop" icon="stop" danger onGo={act("stop")} /></Show>
</div>;

// Unload: names the model it frees, and is off when nothing is in memory.
const Unload: Control = (p) => {
  const loaded = () => p.spec.ollama?.loaded || [];
  const off = () => Boolean(p.spec.ollama?.known) && !loaded().length;
  return <div class="acts"><ActBtn icon="eject" onGo={act("unload")} disabled={off()} tip={off() ? "The GPU is free" : "Unload " + (loaded().join(", ") || "the model")} /></div>;
};

// Version (read-only): one mono chip; when the running agent lags the extension, both and an Update button.
const Version: Control = (p) => {
  const differs = () => Boolean(p.spec.agentVersion && p.spec.agentVersion !== p.spec.value);
  return <div class="acts">
    <span class={["ver", { off: differs() }]}>{differs() ? `ext ${text(p.spec.value)} · agent ${p.spec.agentVersion}` : text(p.spec.value)}</span>
    <ActBtn tip="What's new" icon="out" hidden={!p.spec.notes} onGo={() => window.mentatLink?.(p.spec.notes || "")} />
    <ActBtn tip={"Go back to " + text(p.spec.back)} icon="undo" twice hidden={!p.spec.back} onGo={act("update_back")} />
    <ActBtn tip="Update" icon="download" hidden={!differs()} onGo={act("update")} />
  </div>;
};

export const CONTROLS: Record<string, Control> = { toggle: Toggle, text: Text, segmented: Segmented, slide: Slide, chips: Chips, state: State, trust: Trust, sites: TrustedSites, action: Action, version: Version, service: Service, unload: Unload, prs: Prs };
