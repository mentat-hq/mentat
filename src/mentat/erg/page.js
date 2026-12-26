/* Built by ui/build.mjs from ui/src/chart: change the source, not this file. */
"use strict";
(() => {
  // src/shared/dom.ts
  function byId(id, kind = HTMLElement) {
    const e = document.getElementById(id);
    if (!(e instanceof kind)) throw new Error("no #" + id + " on this page");
    return e;
  }

  // src/chart/axis.ts
  var nice = (raw) => {
    const p2 = 10 ** Math.floor(Math.log10(raw));
    return ([1, 2, 5, 10].find((m) => m * p2 >= raw * 0.999999) ?? 10) * p2;
  };
  function said(v, step) {
    const a = Math.abs(v), exact = -Math.floor(Math.log10(step) + 1e-9);
    if (a < step * 1e-6) return "0";
    const digits = (n) => Math.min(12, Math.max(0, n));
    if (a >= 1e6 || a < 1e-4) return v.toExponential(digits(Math.floor(Math.log10(a) + 1e-9) + exact)).replace("e+", "e").replace("-", "−");
    return v.toFixed(digits(exact)).replace("-", "−");
  }
  function numbers(lo, hi, px, fits) {
    for (let step = nice((hi - lo) / Math.max(2, Math.min(8, px / 45))); ; step = nice(step * 1.5)) {
      const first = Math.ceil(lo / step - 1e-9), n = Math.max(0, Math.floor((hi - first * step) / step + 1e-9) + 1);
      const ticks = Array.from({ length: Math.min(n, 50) }, (_, i) => ({ v: (first + i) * step, label: said((first + i) * step, step) }));
      if (fits(ticks)) return ticks;
    }
  }
  var MIN = 6e4;
  var HOUR = 60 * MIN;
  var DAY = 24 * HOUR;
  var MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
  var SHORT = [1e3, 5e3, 15e3, 3e4, MIN, 5 * MIN, 15 * MIN, 30 * MIN, HOUR, 3 * HOUR, 6 * HOUR, 12 * HOUR, DAY, 2 * DAY, 7 * DAY, 14 * DAY];
  var MONTHLY = [1, 3, 6, 12, 24, 60, 120, 240, 600, 1200, 6e3, 12e3, 24e3];
  var MONDAY = 4 * DAY;
  var two = (n) => String(n).padStart(2, "0");
  function when(t, step, last) {
    const d = new Date(t), before = last === void 0 ? void 0 : new Date(last), year = d.getUTCFullYear(), newYear = before?.getUTCFullYear() !== year;
    if (step >= 360 * DAY) return String(year);
    if (step >= 28 * DAY) return MONTHS[d.getUTCMonth()] + (newYear ? ` ${year}` : "");
    const date = `${MONTHS[d.getUTCMonth()]} ${d.getUTCDate()}${newYear ? ` ${year}` : ""}`;
    if (step >= DAY) return date;
    const clock = `${two(d.getUTCHours())}:${two(d.getUTCMinutes())}${step < MIN ? `:${two(d.getUTCSeconds())}` : ""}`;
    return before && Math.floor(t / DAY) === Math.floor(before.getTime() / DAY) ? clock : `${date} ${clock}`;
  }
  function times(lo, hi, fits) {
    const label = (at, step) => at.map((v, i) => ({ v, label: when(v, step, at[i - 1]) }));
    for (const step of SHORT.filter((s) => (hi - lo) / s <= 12)) {
      const at = [], shift = step >= 7 * DAY ? MONDAY : 0;
      for (let t = Math.ceil((lo - shift) / step) * step + shift; t <= hi; t += step) at.push(t);
      const ticks = label(at, step);
      if (fits(ticks) && ticks.length) return ticks;
    }
    for (const months of MONTHLY.filter((m) => (hi - lo) / (m * 30 * DAY) <= 12)) {
      const at = [], first = new Date(lo), from = first.getUTCFullYear() * 12 + first.getUTCMonth();
      for (let m = Math.floor(from / months) * months; ; m += months) {
        const t = Date.UTC(Math.floor(m / 12), m % 12, 1);
        if (t > hi) break;
        if (t >= lo) at.push(t);
      }
      const ticks = label(at, months * 30 * DAY);
      if (fits(ticks)) return ticks;
    }
    return [];
  }
  function axis(kind, lo, hi, px, wide) {
    if (!(hi > lo)) {
      const m = kind === "time" ? DAY : Math.abs(lo) * 0.05 || 0.5;
      [lo, hi] = [lo - m, hi + m];
    }
    const at = (v) => (v - lo) / (hi - lo) * px;
    const fits = (ticks) => ticks.every((t, i) => {
      const before = ticks[i - 1];
      return !before || at(t.v) - at(before.v) >= (wide(t.label) + wide(before.label)) / 2;
    });
    return { at, from: (p2) => lo + p2 / px * (hi - lo), ticks: kind === "time" ? times(lo, hi, fits) : numbers(lo, hi, px, fits) };
  }

  // src/chart/chart.ts
  var NS = "http://www.w3.org/2000/svg";
  var GREY = "--quiet";
  var TOP = 62;
  var FOOT = 46;
  function add(to, tag, attributes, text = "") {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attributes)) e.setAttribute(k, String(v));
    if (text) e.textContent = text;
    to.append(e);
    return e;
  }
  function colors(p2) {
    const rest = p2.stands < 0 ? ["--g2", "--g1", "--g3", "--g4"] : ["--g2", "--g3", "--g4"];
    const calm = p2.colored.filter((i) => i !== p2.stands);
    return p2.groups.map((_, i) => !p2.colored.includes(i) ? GREY : i === p2.stands ? "--g1" : rest[calm.indexOf(i)] ?? GREY);
  }
  function trendBox(host, p2) {
    const canvas = document.createElement("canvas"), svg = document.createElementNS(NS, "svg"), pen = canvas.getContext("2d");
    if (!pen) throw new Error("no canvas");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", `${p2.title}. ${p2.about}`);
    host.replaceChildren(canvas, svg);
    const color = colors(p2), k = p2.groups.length, named = p2.colored, few = named.length === k;
    const step = (p2.y[1] - p2.y[0]) / 200, value = (v) => said(v, 10 ** Math.floor(Math.log10(step))), count = (n) => n.toLocaleString("en");
    const signed = (v) => !/[1-9]/.test(value(v)) ? "0" : (v > 0 ? "+" : "") + value(v);
    let points = p2.points, only = -1, hover = () => {
    };
    const style = (name) => getComputedStyle(host).getPropertyValue(name).trim();
    const wide = (text) => pen.measureText(text).width;
    const short = (text, room) => {
      let n = text.length;
      while (n > 1 && wide(text.slice(0, n)) > room) n--;
      return n < text.length ? `${text.slice(0, n - 1)}…` : text;
    };
    function draw() {
      if (!pen) return;
      const D = devicePixelRatio, W = host.clientWidth, H = host.clientHeight;
      canvas.width = Math.round(W * D);
      canvas.height = Math.round(H * D);
      pen.setTransform(D, 0, 0, D, 0, 0);
      pen.font = `11px ${getComputedStyle(host).fontFamily}`;
      svg.replaceChildren();
      const B = H - FOOT, ay = axis("number", p2.y[0], p2.y[1], B - TOP, () => 28), LEFT = Math.max(56, 32 + Math.max(...ay.ticks.map((t) => wide(t.label))));
      const boxes = p2.x ? Math.min(W * (k > 8 ? 0.45 : 0.36), Math.max(110, k * 56)) : W - LEFT - 12;
      const R = W - boxes - 12, X0 = p2.x ? R + 12 : LEFT, places = p2.x?.places;
      const Y = (v) => B - ay.at(v);
      const ax = p2.x && axis(places ? "number" : "time", p2.x.range[0], p2.x.range[1], R - LEFT, (t) => wide(t) + 14), X = (v) => LEFT + (ax ? ax.at(v) : 0);
      const sharp = (v) => (Math.round(v * D) + 0.5) / D;
      const text = (x2, y, words, more = {}) => add(svg, "text", { x: x2, y, class: "quiet", ...more }, words);
      const faded = (g) => only >= 0 && only !== g ? 0.2 : 1;
      const inside = (id, from, to) => {
        add(add(svg, "clipPath", { id }), "rect", { x: from, y: TOP - 2, width: Math.max(0, to - from), height: Math.max(0, B - TOP + 4) });
        return add(svg, "g", { "clip-path": `url(#${id})` });
      };
      const left = inside("left-part", LEFT, R), right = inside("right-part", X0, X0 + boxes);
      pen.strokeStyle = style("--grid");
      pen.beginPath();
      for (const t of ay.ticks) for (const [from, to] of p2.x ? [[LEFT, R], [X0, X0 + boxes]] : [[X0, X0 + boxes]]) {
        pen.moveTo(from ?? 0, sharp(Y(t.v)));
        pen.lineTo(to ?? 0, sharp(Y(t.v)));
      }
      pen.stroke();
      if (points) for (let i = 0; i < p2.dots.length; i += 3) {
        const g = p2.dots[i + 2] ?? 0;
        pen.globalAlpha = (color[g] === GREY ? 0.35 : 0.6) * faded(g);
        pen.fillStyle = style(color[g] ?? GREY);
        pen.beginPath();
        pen.arc(X(p2.dots[i] ?? 0), Y(p2.dots[i + 1] ?? 0), 2, 0, 7);
        pen.fill();
      }
      const box = (to, x2, w2, q, g) => {
        const [low, q1, mid, q3, high] = q.map((v) => sharp(Y(v))), c = sharp(x2), l = sharp(x2 - w2 / 2), r = sharp(x2 + w2 / 2), a = sharp(x2 - w2 / 4), b = sharp(x2 + w2 / 4);
        add(to, "path", {
          d: `M${l} ${q1}H${r}V${q3}H${l}ZM${l} ${mid}H${r}M${c} ${q1}V${low}M${c} ${q3}V${high}M${a} ${low}H${b}M${a} ${high}H${b}`,
          style: `fill:var(${color[g]});stroke:var(${color[g]})`,
          class: "box",
          opacity: faded(g)
        });
      };
      if (places) {
        const slot2 = X(1) - X(0), w2 = slot2 * 0.84 / k;
        for (const [at, g, q] of p2.cells) box(left, X(at) + (g + 0.5) * w2 - slot2 * 0.42, w2 * 0.78, q, g);
      } else for (const g of p2.groups.map((_, i) => i).sort((a, b) => named.indexOf(a) - named.indexOf(b))) {
        const d = (p2.groups[g]?.trend ?? []).map((q, i) => `${i ? "L" : "M"}${X(q[0]).toFixed(1)} ${Y(q[1]).toFixed(1)}`).join("");
        if (!d) continue;
        if (color[g] !== GREY) add(left, "path", { d, class: "halo", opacity: faded(g) });
        add(left, "path", { d, class: "trend", style: `stroke:var(${color[g]});stroke-width:${color[g] === GREY ? 1.25 : 2.25}`, opacity: faded(g) });
      }
      const slot = boxes / k, w = Math.min(26, slot * 0.62), widest = Math.max(...p2.groups.map((g) => wide(g.name))) + 6, rows = widest <= slot ? 1 : 2, lettered = p2.groups.every((g) => wide(g.letter) + 4 < slot);
      p2.groups.forEach((g, i) => {
        const x2 = X0 + (i + 0.5) * slot, important = color[i] !== GREY;
        if (g.box) box(right, x2, w, g.box, i);
        for (const [v, side] of g.far) if (v >= p2.y[0] && v <= p2.y[1])
          add(right, "circle", { cx: x2 + side * w * 0.6, cy: Y(v), r: g.box ? 1.6 : 2.2, style: `fill:var(${color[i]})`, opacity: faded(i) * 0.8 });
        if (lettered) text(x2, TOP - 28, g.letter, { class: "ink bold", "text-anchor": "middle" });
        if (g.gap !== null && important && wide(signed(g.gap)) < slot + 4) text(x2, TOP - 15, signed(g.gap), { "text-anchor": "middle" });
        if (g.box && g.n < 10) text(x2, Y(g.box[4]) - 5, `n=${g.n}`, { "text-anchor": "middle" });
        if (widest <= slot * 2 || few || important) {
          const all = widest <= slot * 2 || few, name = short(g.name, all ? slot * (rows > 1 ? 1.5 : 1) - 6 : Math.max(48, boxes / 2 - 6)), half = wide(name) / 2;
          text(Math.max(X0 + half, Math.min(x2, W - half - 2)), B + 17 + (all ? i : named.indexOf(i)) % rows * 13, name, { "text-anchor": "middle" });
        }
      });
      let x = LEFT;
      for (const i of named) {
        const name = short(p2.groups[i]?.name ?? "", 160), end = x + 15 + wide(name);
        if (end > W) break;
        const e = add(svg, "g", { class: "key", opacity: only >= 0 && only !== i ? 0.4 : 1 });
        add(e, "rect", { x: x - 4, y: 0, width: end - x + 8, height: 22, fill: "transparent" });
        add(e, "rect", { x, y: 6, width: 10, height: 10, rx: 2, style: `fill:var(${color[i]})` });
        add(e, "text", { x: x + 15, y: 15, class: "ink" }, name);
        e.addEventListener("click", () => {
          only = only === i ? -1 : i;
          draw();
        });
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
      if (p2.x) text((LEFT + R) / 2, H - 6, p2.x.name, { "text-anchor": "middle" });
      text(12, (TOP + B) / 2, p2.yName, { "text-anchor": "middle", transform: `rotate(-90 12 ${(TOP + B) / 2})` });
      for (const [n, y] of [[p2.above, TOP - 3], [p2.below, B - 5]]) if (n) text(LEFT + 4, y ?? 0, `${count(n)} reading${n > 1 ? "s" : ""} off scale`);
      const tip = add(svg, "g", {});
      hover = (mx, my) => {
        tip.replaceChildren();
        if (my < TOP || my > B || mx < LEFT || mx > W) return;
        let said2 = [], at = mx;
        if (p2.x && mx <= R && !places) {
          const all = [...new Set(p2.groups.flatMap((g) => g.trend.map((q) => q[0])))], near = all.reduce((a, b) => Math.abs(X(b) - mx) < Math.abs(X(a) - mx) ? b : a, all[0] ?? 0);
          at = X(near);
          const day = 864e5, monday = 4 * day, from = p2.each && Math.floor((near - monday) / p2.each) * p2.each + monday, dated = (t, last) => when(t, p2.each >= day || !p2.each && all.every((q) => q % day === 0) ? day : p2.each % 6e4 || all.some((q) => q % 6e4) ? 1e3 : 6e4, last);
          said2 = [
            (p2.each ? `${dated(from)} to ${dated(from + p2.each - (p2.each >= day ? day : 0), from)}` : dated(near)) + ", mean",
            ...(named.length ? named : p2.groups.map((_, i) => i).slice(0, 8)).flatMap((i) => {
              const q = p2.groups[i]?.trend.find((c) => c[0] === near);
              return q ? [`${p2.groups[i]?.name}: ${value(q[1])} (${count(q[2])})`] : [];
            })
          ];
          add(tip, "path", { d: `M${sharp(at)} ${TOP}V${B}`, class: "cross" });
        } else if (p2.x && mx <= R && places) {
          const place = Math.round(ax?.from(mx - LEFT) ?? 0);
          said2 = [places[place] ?? "", ...p2.cells.filter((c) => c[0] === place).sort((a, b) => Number(named.includes(b[1])) - Number(named.includes(a[1]))).slice(0, 12).map((c) => `${p2.groups[c[1]]?.name}: median ${value(c[2][2])} (${count(c[3])})`)];
        } else if (mx >= X0) {
          const g = p2.groups[Math.min(k - 1, Math.floor((mx - X0) / slot))];
          if (!g) return;
          said2 = [
            g.name,
            ...g.box ? [`median ${value(g.box[2])}, mean ${value(g.mean)}`, `middle half ${value(g.box[1])} to ${value(g.box[3])}`] : [`mean ${value(g.mean)}`],
            `${count(g.n)} readings${g.out ? `, ${count(g.out)} outside` : ""}`,
            ...g.gap === null ? [] : [`${signed(g.gap)} against the middle of the others`]
          ];
        }
        if (!said2.length) return;
        const width = Math.max(...said2.map(wide)) + 18, left2 = Math.max(2, Math.min(W - width - 4, at > W / 2 ? at - width - 12 : at + 12)), top = Math.max(0, Math.min(my - 10, H - said2.length * 16 - 12));
        add(tip, "rect", { x: left2, y: top, width, height: said2.length * 16 + 10, rx: 5, class: "tip" });
        said2.forEach((line, i) => add(tip, "text", { x: left2 + 9, y: top + 17 + i * 16, class: i ? "ink" : "quiet" }, line));
      };
    }
    host.addEventListener("pointermove", (e) => {
      const r = host.getBoundingClientRect();
      hover(e.clientX - r.left, e.clientY - r.top);
    });
    host.addEventListener("pointerleave", () => hover(-1, -1));
    new ResizeObserver(draw).observe(host);
    return { draw, points: (on2) => {
      points = on2;
      draw();
    } };
  }

  // src/chart/host.ts
  var picture = (json) => JSON.parse(json);

  // src/chart/page.ts
  var p = picture(byId("picture").textContent ?? "");
  var button = byId("points");
  byId("title").textContent = p.title;
  byId("about").textContent = p.about;
  var chart = trendBox(byId("chart"), p);
  var on = p.points;
  var show = () => {
    button.setAttribute("aria-pressed", String(on));
    chart.points(on);
  };
  button.hidden = !p.dots.length;
  button.addEventListener("click", () => {
    on = !on;
    show();
  });
  matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => chart.draw());
  show();
})();
