/** The trend and box chart: readings and their trend per group on the left, one box per group on the right, one y axis for both. */
import { axis, said, when } from "./axis";

/** Lowest and highest reading within 1.5 box heights, and the quartiles between them. */
export type Box = [low: number, q1: number, median: number, q3: number, high: number];
export type Group = {
  name: string; n: number; mean: number;
  box: Box | null;  // null under 5 readings: they are all in `far`
  out: number;  // readings beyond the whiskers, of which `far` holds some: value, sideways place from -0.5 to 0.5
  far: [number, number][];
  letter: string; gap: number | null;  // to the middle of the other groups' means
  trend: [x: number, mean: number, n: number][];
};
/** What mentat/erg/picture.py computes. Nothing is computed here but places on the screen. */
export type Picture = {
  title: string; about: string; yName: string; y: [number, number];
  x: { name: string; range: [number, number]; places: string[] | null } | null;  // places: categories, x is their number
  each: number;  // milliseconds behind one point of a trend, 0: just its own time
  groups: Group[];
  colored: number[];  // groups with a color of their own, at most four; the rest is grey
  stands: number;  // the group that stands apart from all others, or -1
  dots: number[];  // x, y, group, x, y, group ...
  points: boolean;  // whether the readings show at first
  below: number; above: number;  // readings off the scale
  cells: [place: number, group: number, box: Box, n: number][];  // under 5 readings the box is flat, at their median
};

const NS = "http://www.w3.org/2000/svg", GREY = "--quiet", TOP = 62, FOOT = 46;
type Attributes = Record<string, string | number>;

function add(to: Element, tag: string, attributes: Attributes, text = ""): Element {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attributes)) e.setAttribute(k, String(v));
  if (text) e.textContent = text;
  to.append(e);
  return e;
}

function colors(p: Picture): string[] {
  const rest = p.stands < 0 ? ["--g2", "--g1", "--g3", "--g4"] : ["--g2", "--g3", "--g4"];  // the warm one is for the one that stands apart
  const calm = p.colored.filter((i) => i !== p.stands);
  return p.groups.map((_, i) => (!p.colored.includes(i) ? GREY : i === p.stands ? "--g1" : rest[calm.indexOf(i)] ?? GREY));
}

export function trendBox(host: HTMLElement, p: Picture): { draw(): void; points(on: boolean): void } {
  const canvas = document.createElement("canvas"), svg = document.createElementNS(NS, "svg"), pen = canvas.getContext("2d");
  if (!pen) throw new Error("no canvas");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `${p.title}. ${p.about}`);
  host.replaceChildren(canvas, svg);
  const color = colors(p), k = p.groups.length, named = p.colored, few = named.length === k;
  const step = (p.y[1] - p.y[0]) / 200, value = (v: number) => said(v, 10 ** Math.floor(Math.log10(step))), count = (n: number) => n.toLocaleString("en");
  const signed = (v: number) => (!/[1-9]/.test(value(v)) ? "0" : (v > 0 ? "+" : "") + value(v));
  let points = p.points, only = -1, hover: (x: number, y: number) => void = () => {};
  const style = (name: string) => getComputedStyle(host).getPropertyValue(name).trim();
  const wide = (text: string) => pen.measureText(text).width;
  const short = (text: string, room: number) => {
    let n = text.length;
    while (n > 1 && wide(text.slice(0, n)) > room) n--;
    return n < text.length ? `${text.slice(0, n - 1)}\u2026` : text;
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
    const faded = (g: number) => (only >= 0 && only !== g ? 0.2 : 1);

    const inside = (id: string, from: number, to: number) => {  // what runs off the scale ends at the edge
      add(add(svg, "clipPath", { id }), "rect", { x: from, y: TOP - 2, width: Math.max(0, to - from), height: Math.max(0, B - TOP + 4) });
      return add(svg, "g", { "clip-path": `url(#${id})` });
    };
    const left = inside("left-part", LEFT, R), right = inside("right-part", X0, X0 + boxes);

    // the grid, then the readings on it
    pen.strokeStyle = style("--grid");
    pen.beginPath();
    for (const t of ay.ticks) for (const [from, to] of p.x ? [[LEFT, R], [X0, X0 + boxes]] : [[X0, X0 + boxes]]) {
      pen.moveTo(from ?? 0, sharp(Y(t.v)));
      pen.lineTo(to ?? 0, sharp(Y(t.v)));
    }
    pen.stroke();
    if (points) for (let i = 0; i < p.dots.length; i += 3) {
      const g = p.dots[i + 2] ?? 0;
      pen.globalAlpha = (color[g] === GREY ? 0.35 : 0.6) * faded(g);
      pen.fillStyle = style(color[g] ?? GREY);
      pen.beginPath();
      pen.arc(X(p.dots[i] ?? 0), Y(p.dots[i + 1] ?? 0), 2, 0, 7);
      pen.fill();
    }

    const box = (to: Element, x: number, w: number, q: Box, g: number) => {
      const [low, q1, mid, q3, high] = q.map((v) => sharp(Y(v))), c = sharp(x), l = sharp(x - w / 2), r = sharp(x + w / 2), a = sharp(x - w / 4), b = sharp(x + w / 4);
      add(to, "path", { d: `M${l} ${q1}H${r}V${q3}H${l}ZM${l} ${mid}H${r}M${c} ${q1}V${low}M${c} ${q3}V${high}M${a} ${low}H${b}M${a} ${high}H${b}`,
        style: `fill:var(${color[g]});stroke:var(${color[g]})`, class: "box", opacity: faded(g) });
    };
    if (places) {
      const slot = X(1) - X(0), w = (slot * 0.84) / k;
      for (const [at, g, q] of p.cells) box(left, X(at) + (g + 0.5) * w - slot * 0.42, w * 0.78, q, g);
    } else for (const g of p.groups.map((_, i) => i).sort((a, b) => named.indexOf(a) - named.indexOf(b))) {  // the grey ones first
      const d = (p.groups[g]?.trend ?? []).map((q, i) => `${i ? "L" : "M"}${X(q[0]).toFixed(1)} ${Y(q[1]).toFixed(1)}`).join("");
      if (!d) continue;
      if (color[g] !== GREY) add(left, "path", { d, class: "halo", opacity: faded(g) });
      add(left, "path", { d, class: "trend", style: `stroke:var(${color[g]});stroke-width:${color[g] === GREY ? 1.25 : 2.25}`, opacity: faded(g) });
    }

    // the boxes on the right: letter, gap, box, name
    const slot = boxes / k, w = Math.min(26, slot * 0.62), widest = Math.max(...p.groups.map((g) => wide(g.name))) + 6, rows = widest <= slot ? 1 : 2, lettered = p.groups.every((g) => wide(g.letter) + 4 < slot);
    p.groups.forEach((g, i) => {
      const x = X0 + (i + 0.5) * slot, important = color[i] !== GREY;
      if (g.box) box(right, x, w, g.box, i);
      for (const [v, side] of g.far) if (v >= p.y[0] && v <= p.y[1])
        add(right, "circle", { cx: x + side * w * 0.6, cy: Y(v), r: g.box ? 1.6 : 2.2, style: `fill:var(${color[i]})`, opacity: faded(i) * 0.8 });
      if (lettered) text(x, TOP - 28, g.letter, { class: "ink bold", "text-anchor": "middle" });
      if (g.gap !== null && important && wide(signed(g.gap)) < slot + 4) text(x, TOP - 15, signed(g.gap), { "text-anchor": "middle" });
      if (g.box && g.n < 10) text(x, Y(g.box[4]) - 5, `n=${g.n}`, { "text-anchor": "middle" });
      if (widest <= slot * 2 || few || important) {
        const all = widest <= slot * 2 || few, name = short(g.name, all ? slot * (rows > 1 ? 1.5 : 1) - 6 : Math.max(48, boxes / 2 - 6)), half = wide(name) / 2;
        text(Math.max(X0 + half, Math.min(x, W - half - 2)), B + 17 + ((all ? i : named.indexOf(i)) % rows) * 13, name, { "text-anchor": "middle" });
      }
    });

    // legend, scales and names
    let x = LEFT;
    for (const i of named) {
      const name = short(p.groups[i]?.name ?? "", 160), end = x + 15 + wide(name);
      if (end > W) break;
      const e = add(svg, "g", { class: "key", opacity: only >= 0 && only !== i ? 0.4 : 1 });
      add(e, "rect", { x: x - 4, y: 0, width: end - x + 8, height: 22, fill: "transparent" });
      add(e, "rect", { x, y: 6, width: 10, height: 10, rx: 2, style: `fill:var(${color[i]})` });
      add(e, "text", { x: x + 15, y: 15, class: "ink" }, name);
      e.addEventListener("click", () => { only = only === i ? -1 : i; draw(); });
      x = end + 18;
    }
    if (named.length < k && x + 90 < W) {
      add(svg, "rect", { x, y: 6, width: 10, height: 10, rx: 2, style: `fill:var(${GREY})` });
      text(x + 15, 15, named.length ? `${k - named.length} others` : `${k} groups`);
    }
    for (const t of ay.ticks) text(LEFT - 8, Y(t.v) + 4, t.label, { "text-anchor": "end" });
    if (places) places.forEach((name, i) => {
      const room = X(1) - X(0), every = Math.ceil(Math.min(90, Math.max(...places.map(wide)) + 8) / room);
      if (i % every === 0) text(X(i), B + 17, short(name, 90), { "text-anchor": "middle" });
    });
    else for (const t of ax?.ticks ?? []) if (X(t.v) + wide(t.label) / 2 < R) text(X(t.v), B + 17, t.label, { "text-anchor": "middle" });
    if (p.x) text((LEFT + R) / 2, H - 6, p.x.name, { "text-anchor": "middle" });
    text(12, (TOP + B) / 2, p.yName, { "text-anchor": "middle", transform: `rotate(-90 12 ${(TOP + B) / 2})` });
    for (const [n, y] of [[p.above, TOP - 3], [p.below, B - 5]]) if (n) text(LEFT + 4, y ?? 0, `${count(n)} reading${n > 1 ? "s" : ""} off scale`);

    // what is under the mouse
    const tip = add(svg, "g", {});
    hover = (mx, my) => {
      tip.replaceChildren();
      if (my < TOP || my > B || mx < LEFT || mx > W) return;
      let said: string[] = [], at = mx;
      if (p.x && mx <= R && !places) {
        const all = [...new Set(p.groups.flatMap((g) => g.trend.map((q) => q[0])))], near = all.reduce((a, b) => (Math.abs(X(b) - mx) < Math.abs(X(a) - mx) ? b : a), all[0] ?? 0);
        at = X(near);
        const day = 864e5, monday = 4 * day, from = p.each && Math.floor((near - monday) / p.each) * p.each + monday, dated = (t: number, last?: number) => when(t, p.each >= day || (!p.each && all.every((q) => q % day === 0)) ? day : p.each % 60e3 || all.some((q) => q % 60e3) ? 1e3 : 60e3, last);
        said = [(p.each ? `${dated(from)} to ${dated(from + p.each - (p.each >= day ? day : 0), from)}` : dated(near)) + ", mean",
          ...(named.length ? named : p.groups.map((_, i) => i).slice(0, 8)).flatMap((i) => { const q = p.groups[i]?.trend.find((c) => c[0] === near); return q ? [`${p.groups[i]?.name}: ${value(q[1])} (${count(q[2])})`] : []; })];
        add(tip, "path", { d: `M${sharp(at)} ${TOP}V${B}`, class: "cross" });
      } else if (p.x && mx <= R && places) {
        const place = Math.round(ax?.from(mx - LEFT) ?? 0);
        said = [places[place] ?? "", ...p.cells.filter((c) => c[0] === place).sort((a, b) => Number(named.includes(b[1])) - Number(named.includes(a[1]))).slice(0, 12).map((c) => `${p.groups[c[1]]?.name}: median ${value(c[2][2])} (${count(c[3])})`)];
      } else if (mx >= X0) {
        const g = p.groups[Math.min(k - 1, Math.floor((mx - X0) / slot))];
        if (!g) return;
        said = [g.name, ...(g.box ? [`median ${value(g.box[2])}, mean ${value(g.mean)}`, `middle half ${value(g.box[1])} to ${value(g.box[3])}`] : [`mean ${value(g.mean)}`]),
          `${count(g.n)} readings${g.out ? `, ${count(g.out)} outside` : ""}`, ...(g.gap === null ? [] : [`${signed(g.gap)} against the middle of the others`])];
      }
      if (!said.length) return;
      const width = Math.max(...said.map(wide)) + 18, left = Math.max(2, Math.min(W - width - 4, at > W / 2 ? at - width - 12 : at + 12)), top = Math.max(0, Math.min(my - 10, H - said.length * 16 - 12));
      add(tip, "rect", { x: left, y: top, width, height: said.length * 16 + 10, rx: 5, class: "tip" });
      said.forEach((line, i) => add(tip, "text", { x: left + 9, y: top + 17 + i * 16, class: i ? "ink" : "quiet" }, line));
    };
  }
  host.addEventListener("pointermove", (e) => { const r = host.getBoundingClientRect(); hover(e.clientX - r.left, e.clientY - r.top); });
  host.addEventListener("pointerleave", () => hover(-1, -1));
  new ResizeObserver(draw).observe(host);
  return { draw, points: (on) => { points = on; draw(); } };
}
