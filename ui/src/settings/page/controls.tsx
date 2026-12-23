// One control per kind of setting. Each gets its row's spec and writes back with setValue or send.
import { type Component, createEffect, createSignal, flush, For, onSettled, Show } from "solid-js";
import { type Option, send, type Spec } from "./messages";
import { Chevron, ComboArrow, Icon, XIcon } from "./icons";
import { Prs } from "./prs";
import { list, rev, s, setValue, text, tf } from "./store";

type Control = Component<{ spec: Spec }>;
type Key = KeyboardEvent & { currentTarget: HTMLElement };

const Toggle: Control = (p) => <button class="toggle" role="switch" aria-label={p.spec.label} aria-checked={tf(p.spec.value)} onClick={() => setValue(p.spec, !p.spec.value)} />;

function Input(p: { spec: Spec; ref?: (el: HTMLInputElement) => void; onKey?: (e: Key) => void }) {
  let input!: HTMLInputElement;
  const commit = () => { const v = input.value.trim(); if (v !== text(p.spec.value)) setValue(p.spec, v); };
  // Never over what the person is typing.
  createEffect(() => [rev(), p.spec.value] as const, ([, v]) => { if (document.activeElement !== input) input.value = v == null ? "" : String(v); });
  return <input class={["text", { mono: Boolean(p.spec.mono) }]} type="text" spellcheck="false" placeholder={p.spec.placeholder || ""} aria-label={p.spec.label}
    ref={(el) => { input = el; p.ref?.(el); }} onChange={commit}
    onKeyDown={(e) => { p.onKey?.(e); if (e.key === "Enter") { e.preventDefault(); commit(); input.blur(); } }} />;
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
    if (e.key === "Escape") { show(false); input.focus(); }
  };
  return <div class={["combo", { open: open() }]} ref={(el) => { wrap = el; }}>
    <Input spec={p.spec} ref={(el) => { input = el; }} onKey={(e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); show(true); items()[0]?.focus(); }
      if (e.key === "Escape") show(false);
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

const Segmented: Control = (p) => {
  const [hover, setHover] = createSignal<string | null>(() => { rev(); return null; });  // looked at, not chosen
  const look = (v: string | null) => { setHover(v); flush(); };
  const now = () => hover() ?? text(p.spec.value);
  const about = () => p.spec.options?.find((o) => o.value === now())?.about || "";
  const Choices = () => <>
    <div class="seg" role="group" aria-label={p.spec.label}>
      <For each={p.spec.options} keyed={(o: Option) => o.value}>{(o) =>
        <button aria-pressed={tf(o().value === p.spec.value)} onMouseEnter={() => look(o().value)} onFocus={() => look(o().value)} onMouseLeave={() => look(null)}
          onClick={() => { if (p.spec.value !== o().value) { setValue(p.spec, o().value); look(null); } }}>{o().value}</button>}</For>
    </div>
    <div class="seg-about">{about()}</div>
  </>;
  return <Show when={p.spec.preview === "rail"} fallback={<div><Choices /></div>}>
    <div class="seg-wrap"><div><Choices /></div><div class="preview"><RailPreview value={now()} /></div></div>
  </Show>;
};

// Preview of the turn rail, built from the chat panel's own rail markup and CSS (media/rail.*).
// Shows the real rail's scrolled-up state (a middle turn active, jump-to-latest shown), the only
// state where both styles show all their parts. No "busy" pulse: the chat only pulses during a run.
function RailPreview(p: { value: string }) {
  return <Show when={p.value || "line"} keyed>{(v) => {
    const worm = v === "sandworm", isDots = v === "dots";
    const n = isDots ? 8 : 7;  // 8 is where the dots style starts its faded dashes; more overflow the box
    let dots!: HTMLElement;
    onSettled(() => { if (worm) shapeWorm(dots.children); else if (isDots) shapeDots(dots.children); });
    return <div class={"pv " + (worm ? "rail-worm rail-head" : isDots ? "rail-dots" : "rail-line")}>
      <div class="turn-rail on">
        <div class="turn-dots" ref={(el) => { dots = el; }}>
          <For each={[...Array(n).keys()]}>{(i) => <button class={["turn-dot", { active: i === n - 3 }]} />}</For>
        </div>
        <button class="jump-latest on"><Chevron /></button>
      </div>
      <div class="pv-bars">
        <For each={[{ w: 70, right: false }, { w: 50, right: true }, { w: 62, right: false }, { w: 56, right: true }, { w: 44, right: false }]}>{(b) =>
          <span style={{ width: b.w + "%", "margin-left": b.right ? "auto" : undefined }} />}</For>
      </div>
    </div>;
  }}</Show>;
}

const Chips: Control = (p) => {
  let input!: HTMLInputElement, box!: HTMLElement;
  const items = () => list(p.spec.value);
  const add = () => {
    const have = items(), fresh: string[] = [];
    for (const raw of input.value.split(/[\n,]/)) {
      const c = raw.trim().replace(/\s+/g, " ");
      if (!c) continue;
      const el = box.children[have.indexOf(c)];
      if (el) { el.classList.add("flash"); el.scrollIntoView({ block: "nearest" }); setTimeout(() => el.classList.remove("flash"), 700); }
      else if (!fresh.includes(c)) fresh.push(c);
    }
    input.value = "";
    input.focus();
    if (!fresh.length) return;
    setValue(p.spec, [...have, ...fresh]);
    box.scrollTop = box.scrollHeight;
  };
  return <div>
    <div class="chips-add">
      <input type="text" spellcheck="false" autocomplete="off" placeholder={p.spec.placeholder || ""} aria-label={"Add to " + p.spec.label}
        ref={(el) => { input = el; }} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} />
      <button onClick={add}>Add</button>
    </div>
    <div class="chips" aria-live="polite" hidden={!items().length} ref={(el) => { box = el; }}>
      <For each={items()}>{(cmd, i) => <span class="chip" data-tip={cmd}><span>{cmd}</span>
        <button data-tip={"Remove " + cmd} aria-label={"Remove " + cmd} onClick={() => setValue(p.spec, items().filter((_, at) => at !== i()))}><XIcon /></button></span>}</For>
    </div>
  </div>;
};

// One-shot actions (pickers, Ollama service): a button, no stored value.
// Row buttons are neutral with an icon; the accent is kept for what is on or chosen (toggles, segments, Add).
// A destructive one is in the danger tone and asks once in place before it acts (issue 323).
function ActBtn(p: { label: string; icon: string; danger?: boolean; disabled?: boolean; hidden?: boolean; tip?: string; onGo: () => void }) {
  const [width, setWidth] = createSignal("");  // set while it asks: keeps the button's width, so the row doesn't shift
  let timer: number | undefined;
  const arm = (w: string) => { clearTimeout(timer); setWidth(w); flush(); };
  return <button class={["act", { danger: Boolean(p.danger), armed: Boolean(width()) }]} style={{ "min-width": width() || undefined }} disabled={p.disabled} hidden={p.hidden} data-tip={p.tip}
    onClick={(e) => {
      if (p.danger && !width()) {
        arm(e.currentTarget.getBoundingClientRect().width + "px");
        timer = window.setTimeout(() => arm(""), 3000);
        return;
      }
      if (width()) arm("");
      p.onGo();
    }}><Icon name={p.icon} /><span>{width() ? "Sure?" : p.label}</span></button>;
}
const act = (action: string) => () => send({ type: "action", action });

const Action: Control = (p) => <div class="acts"><ActBtn label={p.spec.button || "Open"} icon={p.spec.icon || "edit"} danger={p.spec.danger} onGo={() => send({ type: "action", action: p.spec.action || "" })} /></div>;

// Ollama: one button for what can be done now (Start when it is down, Stop when it is up).
const Service: Control = (p) => <div class="acts">
  <Show when={p.spec.ollama?.running} fallback={<ActBtn label="Start" icon="play" onGo={act("start")} />}><ActBtn label="Stop" icon="stop" danger onGo={act("stop")} /></Show>
</div>;

// Unload: names the model it frees, and is off when nothing is in memory.
const Unload: Control = (p) => {
  const loaded = () => p.spec.ollama?.loaded || [];
  const off = () => Boolean(p.spec.ollama?.known) && !loaded().length;
  return <div class="acts"><ActBtn label="Unload" icon="eject" onGo={act("unload")} disabled={off()} tip={off() ? "Nothing loaded" : "Unload " + (p.spec.model || loaded()[0] || "the model")} /></div>;
};

// Version (read-only): one mono chip; when the running agent lags the extension, both and an Update button.
const Version: Control = (p) => {
  const differs = () => Boolean(p.spec.agentVersion && p.spec.agentVersion !== p.spec.value);
  return <div class="acts">
    <span class={["ver", { off: differs() }]}>{differs() ? `ext ${text(p.spec.value)} · agent ${p.spec.agentVersion}` : text(p.spec.value)}</span>
    <ActBtn label="Update" icon="download" hidden={!differs()} onGo={act("update")} />
  </div>;
};

// Model sources: separate pills, each on or off on its own, numbered by the order the on ones are tried.
// The last one on stays on.
const Sources: Control = (p) => {
  const on = () => list(p.spec.value);
  const stuck = (v: string) => Boolean(p.spec.locked) || (on().includes(v) && on().length === 1);
  return <div>
    <div class="pills" role="group" aria-label={p.spec.label}>
      <For each={p.spec.options} keyed={(o: Option) => o.value}>{(o) =>
        <button class="pill" data-source={o().value} aria-pressed={tf(on().includes(o().value))} aria-disabled={stuck(o().value) ? "true" : undefined}
          onClick={() => { const v = o().value; if (!stuck(v)) send({ type: "source", source: v, on: !on().includes(v) }); }}>
          <span class="pill-n">{on().includes(o().value) ? on().indexOf(o().value) + 1 : ""}</span><span>{o().label}</span>
        </button>}</For>
    </div>
    <div class="pill-about" role="status">{!p.spec.locked && on().length === 1 ? "One must stay on" : ""}</div>
  </div>;
};

export const CONTROLS: Record<string, Control> = { toggle: Toggle, text: Text, segmented: Segmented, chips: Chips, action: Action, version: Version, service: Service, unload: Unload, sources: Sources, prs: Prs };
