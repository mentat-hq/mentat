// What the Settings page shows. Rows are laid out once, from the first state; later states only change their values.
import { createSignal, createStore, flush } from "solid-js";
import { send, type Spec, type State } from "./messages";

/** Room for Settings as a box over the dimmed panel; in less it is a page over the chat. The only place with this limit. */
export const room = matchMedia("(min-width: 760px) and (min-height: 600px)");
export const [pop, setPop] = createSignal(room.matches);

export interface Card { name: string; keys: string[]; graph: boolean }
export interface Section { id: string; title: string; cards: Card[] }

export const [s, set] = createStore<{ rows: Record<string, Spec>; models: string[]; tab: string; changed: Record<string, boolean>; needsReload: Record<string, boolean> }>(
  { rows: {}, models: [], tab: "", changed: {}, needsReload: {} });
export const [layout, setLayout] = createSignal<Section[]>([]);
/** Goes up with every state from the host: what a control shows for a moment (typed text, a hovered choice) gives way to it. */
export const [rev, setRev] = createSignal(0);

/** Goes up each time the page opens. */
export const [visits, setVisits] = createSignal(0);

/** The first state lays the page out and returns true. */
export function applyState(m: State): boolean {
  const first = !layout().length;
  if (first) {
    setLayout(m.sections.map((sec) => {
      const cards: Card[] = [];  // in first-use order
      for (const r of sec.rows) {
        const name = r.card || sec.title;
        let c = cards.find((x) => x.name === name);
        if (!c) cards.push(c = { name, keys: [], graph: false });
        c.keys.push(r.key);
        if (r.control === "prs") c.graph = true;
      }
      return { id: "sec-" + sec.id, title: sec.title, cards };
    }));
  }
  set((d) => {
    d.models = m.models || d.models;
    for (const sec of m.sections) for (const r of sec.rows) {
      const old = d.rows[r.key];
      if (old) Object.assign(old, r);
      else if (first) d.rows[r.key] = r;
      d.changed[r.key] = Boolean(r.userSet) && !same(r.value, r.defaultValue);
    }
  });
  setRev((n) => n + 1);
  flush();
  return first;
}

export function setValue(spec: Spec, value: unknown): void {
  const { key, reload } = spec;
  set((d) => { const r = d.rows[key]; if (r) r.value = value; if (reload) d.needsReload[key] = true; });
  flush();
  send({ type: "set", key, value, reload: Boolean(reload) });
}

export const same = (a: unknown, b: unknown): boolean => JSON.stringify(a) === JSON.stringify(b);
export const text = (v: unknown): string => String(v || "");
export const list = (v: unknown): string[] => (Array.isArray(v) ? v.map(String) : []);
/** An aria state is the word, never a missing attribute. */
export const tf = (on: unknown): "true" | "false" => (on ? "true" : "false");
