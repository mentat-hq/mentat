// A chart as a list of marks with a name each, and the glide from one list to the next. A mark keeps its name while it stands for the
// same thing (a dryer's box, the 100 of an axis), so it moves; everything else fades. It knows no chart, tab or message.
type Of = Record<string, string | number>;
/** A point of a line: its place on the axis, where that is drawn, and whether the line goes through it. */
export type Stop = readonly [place: number, x: number, y: number, on: boolean];
/** An axis: where a value stands, and the pixels it covers. */
export interface Scale { at(v: number): number; from: number; to: number }
interface More {
  /** A line: two of them bend into each other at the same places. Its "d" comes from these. */
  stops?: readonly Stop[];
  /** What belongs to an axis comes from and goes to its place on the other chart's, if that has the same one. */
  on?: { scale: string; axis: "x" | "y"; v: number; where(p: number): Of };
  /** Where a new one starts, such as a dot with no size. */
  from?: Of;
  /** The marks that this one is a part of, the first that is there counts: one line splits into its groups, and they become one again. */
  par?: string | readonly string[];
  /** One of very many: above MOVES these fade all at once. */
  crowd?: boolean;
}
interface Mark { tag: string; of: Of; text: string; more: More }
/** What a chart is painted on: a part of the picture, from x, y on. `over` is on top, for what the pointer is on. */
export interface Sheet { x: number; y: number; w: number; h: number; over: SVGElement; scales: Map<string, Scale>; put(name: string, tag: string, of: Of, text?: string, more?: More): void; wide(text: string, of: string): number }
interface Live { e: SVGElement; m: Mark; now: Of; a: Of; b: Of; stops: readonly Stop[]; pair: readonly [readonly Stop[], readonly Stop[]] | null; seen: number; seen0: number; gone: boolean; still: boolean }

interface Crowd { g: SVGElement; from: number; to: number; now: number }

const GLIDE = 220, MOVES = 1500, NS = "http://www.w3.org/2000/svg", NUMBER = /-?\d*\.?\d+(?:e-?\d+)?/g;
const element = (tag: string): SVGElement => document.createElementNS(NS, tag);
export const calm = (): boolean => matchMedia("(prefers-reduced-motion: reduce)").matches;
const short = (v: number): string => String(Math.round(v * 100) / 100);
const pathOf = (stops: readonly Stop[]): string => stops.map((p, i) => (p[3] ? `${stops[i - 1]?.[3] ? "L" : "M"}${p[1].toFixed(1)} ${p[2].toFixed(1)}` : "")).join("");

/** Two lines cut at the places of both. */
function paired(a: readonly Stop[], b: readonly Stop[]): readonly [readonly Stop[], readonly Stop[]] {
  const places = [...new Set([...a, ...b].map((p) => p[0]))].sort((p, q) => p - q);
  const cut = (all: readonly Stop[]): Stop[] => {
    let i = 0;
    return places.flatMap((at): Stop[] => {
      while ((all[i + 1]?.[0] ?? Infinity) <= at) i++;
      const p = all[i], q = all[i + 1];
      if (!p) return [];
      if (at <= p[0] || !q) return [[at, p[1], p[2], p[3]]];
      const t = (at - p[0]) / (q[0] - p[0]);
      return [[at, p[1] + (q[1] - p[1]) * t, p[2] + (q[2] - p[2]) * t, p[3] && q[3]]];
    });
  };
  return [cut(a), cut(b)];
}

/** Halfway values. Words change at once, and so does a path that is built another way. */
function between(a: Of, b: Of, t: number): Of {
  const out: Of = {};
  for (const [k, to] of Object.entries(b)) {
    const from = a[k] ?? to;
    if (typeof to === "number") out[k] = typeof from === "number" ? from + (to - from) * t : to;
    else if (k === "d" && typeof from === "string" && from !== to && from.replace(NUMBER, "") === to.replace(NUMBER, "")) {
      const was = from.match(NUMBER) ?? [];
      let i = 0;
      out[k] = to.replace(NUMBER, (n) => { const p = Number(was[i++] ?? n); return short(p + (Number(n) - p) * t); });
    } else out[k] = to;
  }
  return out;
}
const numbers = (of: Of): Of => Object.fromEntries(Object.entries(of).filter(([, v]) => typeof v === "number"));
/** The mark that `m` comes from or goes into. */
const above = <T>(m: Mark, all: ReadonlyMap<string, T>): T | undefined => { const { par = [] } = m.more; for (const one of typeof par === "string" ? [par] : par) { const up = all.get(one); if (up) return up; } return undefined; };
const moved = (a: Of, b: Of): boolean => Object.entries(b).some(([k, v]) => a[k] !== v);

export interface Glider { show<T>(label: string, paint: (on: Sheet) => T, glide?: boolean): T | undefined; end(): void }
/** Draws into `host`. A new list starts from where everything stands right now, so that no step waits for the one before. */
export function glider(host: HTMLElement): Glider {
  const svg = element("svg"), over = element("g"), ruler = element("text"), live = new Map<string, Live>();
  let frame = 0, began = 0, scales = new Map<string, Scale>(), crowds: Crowd[] = [];
  svg.setAttribute("role", "img");
  svg.append(over);
  host.replaceChildren(svg);

  const fade = (e: SVGElement, seen: number): void => { e.style.opacity = seen >= 1 ? "" : seen.toFixed(3); };
  const write = (l: Live): void => {
    for (const [k, v] of Object.entries(l.now)) { const said = typeof v === "number" ? short(v) : v; if (l.e.getAttribute(k) !== said) l.e.setAttribute(k, said); }
    if (l.m.more.stops) l.e.setAttribute("d", pathOf(l.stops));
  };
  const place = (l: Live, t: number): void => {
    if (!l.still) {
      l.now = between(l.a, l.b, t);
      if (l.pair) { const [a, b] = l.pair; l.stops = b.map((q, i): Stop => { const p = a[i] ?? q; return [q[0], p[1] + (q[1] - p[1]) * t, p[2] + (q[2] - p[2]) * t, q[3]]; }); }
      if (t >= 1 && !l.gone) { l.now = l.m.of; l.stops = l.m.more.stops ?? []; }
      write(l);
      if (t >= 1) l.still = true;
    }
    const on = l.m.more.on, its = on && scales.get(on.scale), at = on ? Number(l.now[on.axis] ?? l.now[on.axis + "1"]) : 0;
    fade(l.e, its && (at < its.from - 7 || at > its.to + 7) ? 0 : l.seen);  // a number that leaves its axis ends there
  };
  const step = (now: number): void => {
    const p = now < 0 ? 1 : Math.min(1, Math.max(0, (now - began) / GLIDE)), t = 1 - (1 - p) ** 3;
    for (const [name, l] of live) {
      const late = l.m.tag === "text" ? 0.45 : 0.15;  // old words are gone before new ones come
      l.seen = p >= 1 ? Number(!l.gone) : l.gone ? l.seen0 * Math.max(0, 1 - p / (l.m.tag === "text" ? 0.45 : 0.7)) : l.seen0 + (1 - l.seen0) * Math.min(1, Math.max(0, p - late) / (0.9 - late));
      if (l.gone && l.seen <= 0) { l.e.remove(); live.delete(name); } else if (p >= 1 || !l.still || l.seen0 < 1) place(l, t);
    }
    for (const c of crowds) { c.now = c.from + (c.to - c.from) * p; fade(c.g, c.now); if (p >= 1 && !c.to) c.g.remove(); }
    crowds = crowds.filter((c) => c.g.parentNode);
    frame = p < 1 ? requestAnimationFrame(step) : 0;
  };

  return {
    show: (label, paint, glide = true) => {
      const w = host.clientWidth, h = host.clientHeight, marks = new Map<string, Mark>(), was = scales;
      if (!w || !h) return undefined;
      const quick = !glide || calm() || !live.size;
      over.replaceChildren();
      for (const [k, v] of [["width", w], ["height", h], ["aria-label", label]] satisfies [string, string | number][]) svg.setAttribute(k, String(v));
      scales = new Map();
      const done = paint({ x: 0, y: 0, w, h, over, scales,
        put: (name, tag, of, text = "", more = {}) => {
          let key = text ? `${name}:${text}` : name;
          while (marks.has(key)) key += "'";
          marks.set(key, { tag, of, text, more });
        },
        wide: (text, of) => { ruler.setAttribute("class", of); ruler.textContent = text; svg.append(ruler); const n = ruler instanceof SVGTextElement ? ruler.getComputedTextLength() : 0; ruler.remove(); return n; } });

      const before = (m: Mark, on: Map<string, Scale>): Of | undefined => { const its = m.more.on && on.get(m.more.on.scale); return its && m.more.on ? { ...m.of, ...m.more.on.where(its.at(m.more.on.v)) } : undefined; };
      const changes = [...marks].filter(([k, m]) => { const l = live.get(k); return !l || moved(l.now, m.of); }).length + [...live.keys()].filter((k) => !marks.has(k)).length;
      const many = !quick && changes > MOVES, old = element("g"), fresh = element("g"), stood = crowds.find((c) => c.to)?.now ?? 1;
      for (const [name, l] of live) {
        const m = marks.get(name);
        if (many && l.m.more.crowd) { old.append(l.e); live.delete(name); continue; }
        if (m?.tag === l.m.tag) continue;
        if (m) { l.e.remove(); live.delete(name); continue; }
        const up = above(l.m, marks);
        Object.assign(l, { gone: true, still: false, seen0: l.seen, a: l.now, b: up ? { ...l.now, ...numbers(up.of) } : before(l.m, scales) ?? l.now, pair: up?.more.stops ? paired(l.stops, up.more.stops) : null });
      }
      for (const [name, m] of marks) {
        let l = live.get(name);
        const stops = m.more.stops ?? [], crowd = many && Boolean(m.more.crowd);
        if (l) {
          for (const k of Object.keys(l.now)) if (!(k in m.of)) l.e.removeAttribute(k);
          const group = crowds.find((c) => c.g === l?.e.parentNode), still = !moved(l.now, m.of) && pathOf(l.stops) === pathOf(stops);
          Object.assign(l, { m, gone: false, seen0: group?.now ?? l.seen, a: l.now, b: m.of, pair: stops.length && !still ? paired(l.stops, stops) : null, still });
        }
        else {
          const up = above(m, live), a = up ? { ...m.of, ...numbers(up.now) } : crowd ? m.of : before(m, was) ?? { ...m.of, ...m.more.from };
          l = { e: element(m.tag), m, now: a, a, b: m.of, stops, pair: up && stops.length ? paired(up.stops, stops) : null, seen: crowd ? 1 : 0, seen0: crowd ? 1 : 0, gone: false, still: false };
          if (m.text) l.e.textContent = m.text;
          live.set(name, l);
        }
        if (crowd) { if (!fresh.parentNode) over.before(fresh); fresh.append(l.e); } else over.before(l.e);
      }
      for (const c of crowds) { c.from = c.now; if (!c.g.childNodes.length) c.g.remove(); }
      if (old.childNodes.length) { svg.prepend(old); crowds.push({ g: old, from: stood, to: 0, now: stood }); }
      if (fresh.parentNode) crowds.push({ g: fresh, from: 0, to: 1, now: 0 });
      cancelAnimationFrame(frame);
      began = performance.now();
      step(quick ? -1 : began);
      return done;
    },
    end: () => { cancelAnimationFrame(frame); frame = 0; },
  };
}
