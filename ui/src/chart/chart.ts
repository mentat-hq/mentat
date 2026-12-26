/** The trend and box chart: readings and their trend per group on the left, one box per group on the right, one y axis for both. */
import { axis, said, when } from "./axis";

/** Lowest and highest reading within 1.5 box heights, and the quartiles between them. */
export type Box = [low: number, q1: number, median: number, q3: number, high: number];
export type Group = {
  name: string; n: number; mean: number | null;  // none without readings, as under a filter
  box: Box | null;  // null under 5 readings: they are all in `far`
  out: number;  // readings beyond the whiskers, of which `far` holds some: value, sideways place from -0.5 to 0.5
  far: [number, number][];
  error: number | null; reach: number | null;  // the mean's standard error, and how far its 95% range goes to each side
  tone: number;  // 0 grey, 1 the warm color for what stands apart, 2 to 4 the others
  trend: [x: number, mean: number, n: number][];
};
/** Two groups, the higher one first, the difference of their means, its p as written, and whether that is clear. */
export type Pair = [high: number, low: number, gap: number, p: string, clear: boolean];
/** What mentat/erg/picture.py computes. Nothing is computed here but places on the screen. */
export type Picture = {
  title: string; about: string; yName: string; groupName: string; y: [number, number];
  x: { name: string; range: [number, number]; places: string[] | null; slot: number } | null;  // places: categories, x is their number
  each: number;  // milliseconds behind one point of a trend, 0: just its own time
  groups: Group[];
  mean: number;  // of all readings
  test: { name: string; clear: boolean; said: string[]; pairs: string; cells: [string, string][] } | null;
  pairs: Pair[];  // the largest difference first; with over 100 groups only clear ones
  dots: number[];  // x, y, group, x, y, group ...
  points: boolean;  // whether the readings show at first
  below: number; above: number;  // readings off the scale
  cells: [place: number, group: number, box: Box, n: number][];  // under 5 readings the box is flat, at their median
};

/** Marked readings, in the places they have in the picture: x (null without one), y, group, sideways place over the group's box. */
export type Layer = { n: number[]; points: [x: number | null, y: number, group: number, side: number][] };

const NS = "http://www.w3.org/2000/svg", GREY = "--quiet", TONES = [GREY, "--g1", "--g2", "--g3", "--g4"], TOP = 46, FOOT = 50;
type Attributes = Record<string, string | number>;

function add(to: Element, tag: string, attributes: Attributes, text = ""): Element {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attributes)) e.setAttribute(k, String(v));
  if (text) e.textContent = text;
  to.append(e);
  return e;
}

/** Numbers as the axis would write them. */
export function writer(p: Picture): (v: number) => string {
  const step = 10 ** Math.floor(Math.log10((p.y[1] - p.y[0]) / 200));
  return (v) => { const text = said(v, step); return /[1-9]/.test(text) ? text : text.replace(/^\u2212|^-/, ""); };
}

/** `chose` hears which group is clicked, or -1. */
export function trendBox(host: HTMLElement, p: Picture, chose: (group: number) => void): { draw(): void; points(on: boolean): void; choose(group: number): void; mark(layer: Layer | null): void } {
  const canvas = document.createElement("canvas"), svg = document.createElementNS(NS, "svg"), pen = canvas.getContext("2d");
  if (!pen) throw new Error("no canvas");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `${p.title}. ${p.about}`);
  host.replaceChildren(canvas, svg);
  const color = p.groups.map((g) => TONES[g.tone] ?? GREY), k = p.groups.length, few = k <= 4;
  const named = p.groups.map((_, i) => i).filter((i) => color[i] !== GREY), value = writer(p), count = (n: number) => n.toLocaleString("en");
  const different = p.groups.map(() => new Set<number>());  // per group those that clearly differ from it
  for (const [a, b, , , clear] of p.pairs) if (clear) { different[a]?.add(b); different[b]?.add(a); }
  const tested = p.groups.filter((g) => g.n > 1).length;
  let points = p.points, only = -1, over = -1, layer: Layer | null = null, hover: (x: number, y: number) => void = () => {}, show = () => {};
  const style = (name: string) => getComputedStyle(host).getPropertyValue(name).trim();
  const wide = (text: string) => pen.measureText(text).width;
  const short = (text: string, room: number) => {
    if (wide(text) <= room) return text;
    let n = text.length - 1;  // both ends stay, since names often differ only in the last sign
    const cut = () => `${text.slice(0, Math.ceil(n / 2))}\u2026${text.slice(text.length - Math.floor(n / 2))}`;
    while (n > 2 && wide(cut()) > room) n--;
    return cut();
  };

  function draw(): void {
    if (!pen) return;
    const D = devicePixelRatio, W = host.clientWidth, H = host.clientHeight;
    canvas.width = Math.round(W * D);
    canvas.height = Math.round(H * D);
    pen.setTransform(D, 0, 0, D, 0, 0);
    pen.font = `11px ${getComputedStyle(host).fontFamily}`;
    svg.replaceChildren();
    const B = H - FOOT, ay = axis("number", p.y[0], p.y[1], B - TOP, () => 28), LEFT = Math.max(56, 32 + Math.max(...ay.ticks.map((t) => wide(t.label))));
    const boxes = p.x ? Math.min(W * (k > 8 ? 0.45 : 0.36), Math.max(110, k * 56)) : W - LEFT - 12;
    const R = W - boxes - 12, X0 = p.x ? R + 12 : LEFT, places = p.x?.places;
    const Y = (v: number) => B - ay.at(v);
    const ax = p.x && axis(places ? "number" : "time", p.x.range[0], p.x.range[1], R - LEFT, (t) => wide(t) + 14), X = (v: number) => LEFT + (ax ? ax.at(v) : 0);
    const sharp = (v: number) => (Math.round(v * D) + 0.5) / D;
    const text = (x: number, y: number, words: string, more: Attributes = {}) => add(svg, "text", { x, y, class: "quiet", ...more }, words);
    let about = -1;  // the group under the mouse, or the clicked one: what differs from it fades
    const faded = (g: number) => (about >= 0 && different[about]?.has(g) ? 0.18 : 1);
    const parts: [Element, group: number, strength: number][] = [], own = (g: number, e: Element, strength = 1) => { parts.push([e, g, strength]); return e; };

    const inside = (id: string, from: number, to: number) => {  // what runs off the scale ends at the edge
      add(add(svg, "clipPath", { id }), "rect", { x: from, y: TOP - 2, width: Math.max(0, to - from), height: Math.max(0, B - TOP + 4) });
      return add(svg, "g", { "clip-path": `url(#${id})` });
    };
    const left = inside("left-part", LEFT, R), right = inside("right-part", X0, X0 + boxes);

    // the grid, then the readings on it, and over them the marked ones
    const paint = () => {
      const paints = color.map(style), dot = (x: number, y: number, r: number, g: number, alpha: number) => {
        pen.globalAlpha = alpha * faded(g);
        pen.fillStyle = paints[g] ?? "";
        pen.beginPath();
        pen.arc(x, y, r, 0, 7);
        pen.fill();
      };
      pen.globalAlpha = 1;
      pen.clearRect(0, 0, W, H);
      pen.strokeStyle = style("--grid");
      pen.beginPath();
      for (const t of ay.ticks) for (const [from, to] of p.x ? [[LEFT, R], [X0, X0 + boxes]] : [[X0, X0 + boxes]]) {
        pen.moveTo(from ?? 0, sharp(Y(t.v)));
        pen.lineTo(to ?? 0, sharp(Y(t.v)));
      }
      pen.stroke();
      if (points) for (let i = 0; i < p.dots.length; i += 3) {
        const g = p.dots[i + 2] ?? 0;
        dot(X(p.dots[i] ?? 0), Y(p.dots[i + 1] ?? 0), 2, g, layer ? 0.15 : color[g] === GREY ? 0.35 : 0.6);
      }
      for (const [x, y, g, side] of layer?.points ?? []) {
        if (x !== null) dot(X(x), Y(y), 2.6, g, 0.95);
        dot(X0 + (g + 0.5) * slot + side * w * 0.6, Y(y), 2, g, 0.6);  // as far to the side as the readings outside a box
      }
      pen.globalAlpha = 1;
    };

    const box = (to: Element, x: number, w: number, q: Box, g: number) => {
      const [low, q1, mid, q3, high] = q.map((v) => sharp(Y(v))), c = sharp(x), l = sharp(x - w / 2), r = sharp(x + w / 2), a = sharp(x - w / 4), b = sharp(x + w / 4);
      own(g, add(to, "path", { d: `M${l} ${q1}H${r}V${q3}H${l}ZM${l} ${mid}H${r}M${c} ${q1}V${low}M${c} ${q3}V${high}M${a} ${low}H${b}M${a} ${high}H${b}`,
        style: `fill:var(${color[g]});stroke:var(${color[g]})`, class: "box" }));
    };
    if (places) {
      const room = X(1) - X(0), w = (room * 0.84) / k;
      for (const [at, g, q] of p.cells) box(left, X(at) + (g + 0.5) * w - room * 0.42, w * 0.78, q, g);
    } else for (const g of p.groups.map((_, i) => i).sort((a, b) => named.indexOf(a) - named.indexOf(b))) {  // the grey ones first
      const d = (p.groups[g]?.trend ?? []).map((q, i) => `${i ? "L" : "M"}${X(q[0]).toFixed(1)} ${Y(q[1]).toFixed(1)}`).join("");
      if (!d) continue;
      if (color[g] !== GREY) own(g, add(left, "path", { d, class: "halo" }));
      own(g, add(left, "path", { d, class: "trend", style: `stroke:var(${color[g]});stroke-width:${color[g] === GREY ? 1.25 : 2.25}` }));
    }

    // the boxes on the right with their means, and the mean of all readings across them
    const slot = boxes / k, w = Math.min(26, slot * 0.62), widest = Math.max(...p.groups.map((g) => wide(g.name))) + 6, rows = widest <= slot ? 1 : 2, all = widest <= slot * 2 || few;
    add(right, "path", { d: `M${X0} ${sharp(Y(p.mean))}H${X0 + boxes}`, class: "all" });
    p.groups.forEach((g, i) => {
      const x = X0 + (i + 0.5) * slot, c = sharp(x);
      if (g.box) box(right, x, w, g.box, i);
      for (const [v, side] of g.far) if (v >= p.y[0] && v <= p.y[1])
        own(i, add(right, "circle", { cx: x + side * w * 0.6, cy: Y(v), r: g.box ? 1.6 : 2.2, style: `fill:var(${color[i]})` }), 0.8);
      if (g.box && g.mean !== null && g.reach !== null) own(i, add(right, "path", { d: `M${c} ${Y(g.mean - g.reach)}V${Y(g.mean + g.reach)}`, class: "range" }));
      if (g.box && g.mean !== null) own(i, add(right, "circle", { cx: c, cy: Y(g.mean), r: Math.min(3, w / 4), class: "mean" }));
    });
    const words = add(svg, "g", {});
    const names = () => {
      const taken = [0, 0];  // how far to the right each row of names goes
      words.replaceChildren();
      p.groups.forEach((g, i) => {
        if (!all && i !== about && (about >= 0 || color[i] === GREY)) return;
        const name = short(g.name, all ? slot * (rows > 1 ? 1.5 : 1) - 6 : Math.max(48, boxes / 2 - 6)), half = wide(name) / 2, row = (all ? i : named.indexOf(i)) % rows, at = Math.max(X0 + half, Math.min(X0 + (i + 0.5) * slot, W - half - 2));
        if (at - half < (taken[row] ?? 0)) return;
        taken[row] = at + half + 4;
        add(words, "text", { x: at, y: B + 17 + row * 13, "text-anchor": "middle", class: i === about ? "ink bold" : about >= 0 && faded(i) === 1 ? "ink" : "quiet" }, name);
      });
      if (p.pairs.length) add(words, "text", { x: W - 8, y: 32, "text-anchor": "end", class: about < 0 ? "quiet" : "ink" }, about < 0 ? "Hover or click a group to compare it" : `faded: clearly different from ${short(p.groups[about]?.name ?? "", 160)}`);
    };
    text(X0 + boxes / 2, H - 4, p.groupName, { "text-anchor": "middle" });

    // legend: whose color it is while that is short, and the marks
    let x = LEFT;
    const swatch = (name: string, tone: string, i = -1) => {
      const e = add(svg, "g", i < 0 ? {} : { class: "key" });
      if (i >= 0) own(i, e);
      add(e, "rect", { x: x - 4, y: 0, width: wide(name) + 23, height: 22, fill: "transparent" });
      add(e, "rect", { x, y: 6, width: 10, height: 10, rx: 2, style: `fill:var(${tone})` });
      add(e, "text", { x: x + 15, y: 15, class: "ink" }, name);
      if (i >= 0) e.addEventListener("click", () => choose(i === only ? -1 : i));
      x += wide(name) + 33;
    };
    const marks = "mean, with its 95% range", mean = "mean of all readings", end = W - wide(marks) - wide(mean) - 70;
    if (p.x) for (const i of named) {
      const name = short(p.groups[i]?.name ?? "", 160);
      if (x + wide(name) + 15 > W) break;
      swatch(name, color[i] ?? GREY, i);
    }
    if (p.x && named.length < k && x + 90 < W) swatch(named.length ? `${k - named.length} others` : `${k} groups`, GREY);
    if (x < end + 1) {
      const at = Math.max(x, end);
      add(svg, "path", { d: `M${at + 4} 4V18`, class: "range" });
      add(svg, "circle", { cx: at + 4, cy: 11, r: 3, class: "mean" });
      text(at + 14, 15, marks);
      add(svg, "path", { d: `M${at + wide(marks) + 32} 11h18`, class: "all" });
      text(at + wide(marks) + 56, 15, mean);
    }
    for (const t of ay.ticks) text(LEFT - 8, Y(t.v) + 4, t.label, { "text-anchor": "end" });
    if (places) places.forEach((name, i) => {
      const room = X(1) - X(0), every = Math.ceil(Math.min(90, Math.max(...places.map(wide)) + 8) / room);
      if (i % every === 0) text(X(i), B + 17, short(name, 90), { "text-anchor": "middle" });
    });
    else for (const t of ax?.ticks ?? []) if (X(t.v) + wide(t.label) / 2 < R) text(X(t.v), B + 17, t.label, { "text-anchor": "middle" });
    if (p.x) text((LEFT + R) / 2, H - 4, p.x.name, { "text-anchor": "middle" });
    text(12, (TOP + B) / 2, p.yName, { "text-anchor": "middle", transform: `rotate(-90 12 ${(TOP + B) / 2})` });
    for (const [n, y] of [[p.above, TOP - 3], [p.below, B - 5]]) if (n) text(LEFT + 4, y ?? 0, `${count(n)} reading${n > 1 ? "s" : ""} off scale`);

    show = () => {  // what a hover, a click or a mark changes; the rest stays as it is
      about = over >= 0 ? over : only;
      for (const [e, g, strength] of parts) {
        e.setAttribute("opacity", String(faded(g) * strength));
        if (e.classList.contains("box")) e.classList.toggle("chosen", g === about);
      }
      names();
      paint();
    };
    show();

    // what is under the mouse
    const tip = add(svg, "g", {});
    hover = (mx, my) => {
      const g = mx >= X0 && mx < X0 + boxes && my > TOP && my < B + 32 ? Math.min(k - 1, Math.floor((mx - X0) / slot)) : -1;
      if (g !== over) {
        over = g;
        show();
      }
      tip.replaceChildren();
      if (my < TOP || my > B || mx < LEFT || mx > W) return;
      let said: string[] = [], at = mx, aside = 12;
      if (p.x && mx <= R && !places) {
        const all = [...new Set(p.groups.flatMap((g) => g.trend.map((q) => q[0])))], near = all.reduce((a, b) => (Math.abs(X(b) - mx) < Math.abs(X(a) - mx) ? b : a), all[0] ?? 0);
        at = X(near);
        const day = 864e5, monday = 4 * day, from = p.each && Math.floor((near - monday) / p.each) * p.each + monday, dated = (t: number, last?: number) => when(t, p.each >= day || (!p.each && all.every((q) => q % day === 0)) ? day : p.each % 60e3 || all.some((q) => q % 60e3) ? 1e3 : 60e3, last);
        said = [(p.each && p.each !== day ? `${dated(from)} to ${dated(from + p.each - (p.each >= day ? day : 0), from)}` : dated(p.each ? from : near)) + ", mean",
          ...(named.length ? named : p.groups.map((_, i) => i).slice(0, 8)).flatMap((i) => { const q = p.groups[i]?.trend.find((c) => c[0] === near); return q ? [`${p.groups[i]?.name}: ${value(q[1])} (${count(q[2])})`] : []; })];
        add(tip, "path", { d: `M${sharp(at)} ${TOP}V${B}`, class: "cross" });
      } else if (p.x && mx <= R && places) {
        const place = Math.round(ax?.from(mx - LEFT) ?? 0);
        said = [places[place] ?? "", ...p.cells.filter((c) => c[0] === place).sort((a, b) => Number(named.includes(b[1])) - Number(named.includes(a[1]))).slice(0, 12).map((c) => `${p.groups[c[1]]?.name}: median ${value(c[2][2])} (${count(c[3])})`)];
      } else if (mx >= X0) {
        const g = p.groups[over], differ = different[over]?.size ?? 0;
        if (!g || g.mean === null) return;
        at = X0 + (over + 0.5) * slot;
        aside = 0;
        said = [`${p.groupName} ${g.name}`, `mean ${value(g.mean)}${g.reach === null ? "" : ` (95% range ${value(g.mean - g.reach)} to ${value(g.mean + g.reach)})`}`,
          ...(g.box ? [`median ${value(g.box[2])}, middle half ${value(g.box[1])} to ${value(g.box[3])}`] : []), `${count(g.n)} reading${g.n > 1 ? "s" : ""}${g.out ? `, ${count(g.out)} outside` : ""}`,
          ...(p.test ? [g.n < 2 ? "too few to test" : differ ? tested < 3 ? "clearly different from the other" : `clearly different from ${differ} of the ${tested - 1} others` : "not clearly different from any other"] : []), ...(g.n > 1 && !g.box ? ["with so few readings, take this with care"] : [])];
      }
      if (!said.length) return;
      const width = Math.max(...said.map(wide)) + 18, height = said.length * 16 + 10;
      // over a box: above or below it, so that its neighbours stay in sight
      const left = Math.max(2, Math.min(W - width - 4, !aside ? at - width / 2 : at > W / 2 ? at - width - aside : at + aside));
      const highest = aside ? 0 : Y(Math.max(...[p.groups[over]?.box?.[4] ?? [], (p.groups[over]?.far ?? []).map((q) => q[0])].flat())), lowest = aside ? 0 : Y(Math.min(...[p.groups[over]?.box?.[0] ?? [], (p.groups[over]?.far ?? []).map((q) => q[0])].flat()));
      const top = Math.max(0, aside ? Math.min(my - 10, H - height - 2) : highest - height - 10 >= TOP ? TOP : Math.min(B - height, lowest + 10) > lowest ? B - height : TOP);
      add(tip, "rect", { x: left, y: top, width, height: height, rx: 5, class: "tip" });
      said.forEach((line, i) => add(tip, "text", { x: left + 9, y: top + 17 + i * 16, class: i ? "ink" : "quiet" }, line));
    };
  }
  host.addEventListener("pointermove", (e) => { const r = host.getBoundingClientRect(); hover(e.clientX - r.left, e.clientY - r.top); });
  host.addEventListener("pointerleave", () => hover(-1, -1));
  host.addEventListener("click", () => { if (over >= 0) choose(over === only ? -1 : over); });
  function choose(group: number): void {
    only = group;
    show();
    chose(group);
  }
  new ResizeObserver(draw).observe(host);
  return { draw, points: (on) => { points = on; show(); }, choose, mark: (marks) => { layer = marks; show(); } };
}
