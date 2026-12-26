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
  var TONES = [GREY, "--g1", "--g2", "--g3", "--g4"];
  var TOP = 46;
  var FOOT = 50;
  function add(to, tag, attributes, text = "") {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attributes)) e.setAttribute(k, String(v));
    if (text) e.textContent = text;
    to.append(e);
    return e;
  }
  function writer(p2) {
    const step = 10 ** Math.floor(Math.log10((p2.y[1] - p2.y[0]) / 200));
    return (v) => {
      const text = said(v, step);
      return /[1-9]/.test(text) ? text : text.replace(/^\u2212|^-/, "");
    };
  }
  function trendBox(host, p2, chose) {
    const canvas = document.createElement("canvas"), svg = document.createElementNS(NS, "svg"), pen = canvas.getContext("2d");
    if (!pen) throw new Error("no canvas");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", `${p2.title}. ${p2.about}`);
    host.replaceChildren(canvas, svg);
    const color = p2.groups.map((g) => TONES[g.tone] ?? GREY), k = p2.groups.length, few = k <= 4;
    const named = p2.groups.map((_, i) => i).filter((i) => color[i] !== GREY), value = writer(p2), count = (n) => n.toLocaleString("en");
    const different = p2.groups.map(() => /* @__PURE__ */ new Set());
    for (const [a, b, , , clear] of p2.pairs) if (clear) {
      different[a]?.add(b);
      different[b]?.add(a);
    }
    const tested = p2.groups.filter((g) => g.n > 1).length;
    let points2 = p2.points, only = -1, over = -1, layer = null, hover = () => {
    }, show2 = () => {
    };
    const style = (name) => getComputedStyle(host).getPropertyValue(name).trim();
    const wide = (text) => pen.measureText(text).width;
    const short = (text, room) => {
      if (wide(text) <= room) return text;
      let n = text.length - 1;
      const cut = () => `${text.slice(0, Math.ceil(n / 2))}…${text.slice(text.length - Math.floor(n / 2))}`;
      while (n > 2 && wide(cut()) > room) n--;
      return cut();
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
      const text = (x2, y, words2, more = {}) => add(svg, "text", { x: x2, y, class: "quiet", ...more }, words2);
      let about = -1;
      const faded = (g) => about >= 0 && different[about]?.has(g) ? 0.18 : 1;
      const parts = [], own = (g, e, strength = 1) => {
        parts.push([e, g, strength]);
        return e;
      };
      const inside = (id, from, to) => {
        add(add(svg, "clipPath", { id }), "rect", { x: from, y: TOP - 2, width: Math.max(0, to - from), height: Math.max(0, B - TOP + 4) });
        return add(svg, "g", { "clip-path": `url(#${id})` });
      };
      const left = inside("left-part", LEFT, R), right = inside("right-part", X0, X0 + boxes);
      const paint = () => {
        const paints = color.map(style), dot = (x2, y, r, g, alpha) => {
          pen.globalAlpha = alpha * faded(g);
          pen.fillStyle = paints[g] ?? "";
          pen.beginPath();
          pen.arc(x2, y, r, 0, 7);
          pen.fill();
        };
        pen.globalAlpha = 1;
        pen.clearRect(0, 0, W, H);
        pen.strokeStyle = style("--grid");
        pen.beginPath();
        for (const t of ay.ticks) for (const [from, to] of p2.x ? [[LEFT, R], [X0, X0 + boxes]] : [[X0, X0 + boxes]]) {
          pen.moveTo(from ?? 0, sharp(Y(t.v)));
          pen.lineTo(to ?? 0, sharp(Y(t.v)));
        }
        pen.stroke();
        if (points2) for (let i = 0; i < p2.dots.length; i += 3) {
          const g = p2.dots[i + 2] ?? 0;
          dot(X(p2.dots[i] ?? 0), Y(p2.dots[i + 1] ?? 0), 2, g, layer ? 0.15 : color[g] === GREY ? 0.35 : 0.6);
        }
        for (const [x2, y, g, side] of layer?.points ?? []) {
          if (x2 !== null) dot(X(x2), Y(y), 2.6, g, 0.95);
          dot(X0 + (g + 0.5) * slot + side * w * 0.6, Y(y), 2, g, 0.6);
        }
        pen.globalAlpha = 1;
      };
      const box = (to, x2, w2, q, g) => {
        const [low, q1, mid, q3, high] = q.map((v) => sharp(Y(v))), c = sharp(x2), l = sharp(x2 - w2 / 2), r = sharp(x2 + w2 / 2), a = sharp(x2 - w2 / 4), b = sharp(x2 + w2 / 4);
        own(g, add(to, "path", {
          d: `M${l} ${q1}H${r}V${q3}H${l}ZM${l} ${mid}H${r}M${c} ${q1}V${low}M${c} ${q3}V${high}M${a} ${low}H${b}M${a} ${high}H${b}`,
          style: `fill:var(${color[g]});stroke:var(${color[g]})`,
          class: "box"
        }));
      };
      if (places) {
        const room = X(1) - X(0), w2 = room * 0.84 / k;
        for (const [at, g, q] of p2.cells) box(left, X(at) + (g + 0.5) * w2 - room * 0.42, w2 * 0.78, q, g);
      } else for (const g of p2.groups.map((_, i) => i).sort((a, b) => named.indexOf(a) - named.indexOf(b))) {
        const d = (p2.groups[g]?.trend ?? []).map((q, i) => `${i ? "L" : "M"}${X(q[0]).toFixed(1)} ${Y(q[1]).toFixed(1)}`).join("");
        if (!d) continue;
        if (color[g] !== GREY) own(g, add(left, "path", { d, class: "halo" }));
        own(g, add(left, "path", { d, class: "trend", style: `stroke:var(${color[g]});stroke-width:${color[g] === GREY ? 1.25 : 2.25}` }));
      }
      const slot = boxes / k, w = Math.min(26, slot * 0.62), widest = Math.max(...p2.groups.map((g) => wide(g.name))) + 6, rows = widest <= slot ? 1 : 2, all = widest <= slot * 2 || few;
      add(right, "path", { d: `M${X0} ${sharp(Y(p2.mean))}H${X0 + boxes}`, class: "all" });
      p2.groups.forEach((g, i) => {
        const x2 = X0 + (i + 0.5) * slot, c = sharp(x2);
        if (g.box) box(right, x2, w, g.box, i);
        for (const [v, side] of g.far) if (v >= p2.y[0] && v <= p2.y[1])
          own(i, add(right, "circle", { cx: x2 + side * w * 0.6, cy: Y(v), r: g.box ? 1.6 : 2.2, style: `fill:var(${color[i]})` }), 0.8);
        if (g.box && g.mean !== null && g.reach !== null) own(i, add(right, "path", { d: `M${c} ${Y(g.mean - g.reach)}V${Y(g.mean + g.reach)}`, class: "range" }));
        if (g.box && g.mean !== null) own(i, add(right, "circle", { cx: c, cy: Y(g.mean), r: Math.min(3, w / 4), class: "mean" }));
      });
      const words = add(svg, "g", {});
      const names = () => {
        const taken = [0, 0];
        words.replaceChildren();
        p2.groups.forEach((g, i) => {
          if (!all && i !== about && (about >= 0 || color[i] === GREY)) return;
          const name = short(g.name, all ? slot * (rows > 1 ? 1.5 : 1) - 6 : Math.max(48, boxes / 2 - 6)), half = wide(name) / 2, row = (all ? i : named.indexOf(i)) % rows, at = Math.max(X0 + half, Math.min(X0 + (i + 0.5) * slot, W - half - 2));
          if (at - half < (taken[row] ?? 0)) return;
          taken[row] = at + half + 4;
          add(words, "text", { x: at, y: B + 17 + row * 13, "text-anchor": "middle", class: i === about ? "ink bold" : about >= 0 && faded(i) === 1 ? "ink" : "quiet" }, name);
        });
        if (p2.pairs.length) add(words, "text", { x: W - 8, y: 32, "text-anchor": "end", class: about < 0 ? "quiet" : "ink" }, about < 0 ? "Hover or click a group to compare it" : `faded: clearly different from ${short(p2.groups[about]?.name ?? "", 160)}`);
      };
      text(X0 + boxes / 2, H - 4, p2.groupName, { "text-anchor": "middle" });
      let x = LEFT;
      const swatch = (name, tone, i = -1) => {
        const e = add(svg, "g", i < 0 ? {} : { class: "key" });
        if (i >= 0) own(i, e);
        add(e, "rect", { x: x - 4, y: 0, width: wide(name) + 23, height: 22, fill: "transparent" });
        add(e, "rect", { x, y: 6, width: 10, height: 10, rx: 2, style: `fill:var(${tone})` });
        add(e, "text", { x: x + 15, y: 15, class: "ink" }, name);
        if (i >= 0) e.addEventListener("click", () => choose(i === only ? -1 : i));
        x += wide(name) + 33;
      };
      const marks = "mean, with its 95% range", mean = "mean of all readings", end = W - wide(marks) - wide(mean) - 70;
      if (p2.x) for (const i of named) {
        const name = short(p2.groups[i]?.name ?? "", 160);
        if (x + wide(name) + 15 > W) break;
        swatch(name, color[i] ?? GREY, i);
      }
      if (p2.x && named.length < k && x + 90 < W) swatch(named.length ? `${k - named.length} others` : `${k} groups`, GREY);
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
      if (p2.x) text((LEFT + R) / 2, H - 4, p2.x.name, { "text-anchor": "middle" });
      text(12, (TOP + B) / 2, p2.yName, { "text-anchor": "middle", transform: `rotate(-90 12 ${(TOP + B) / 2})` });
      for (const [n, y] of [[p2.above, TOP - 3], [p2.below, B - 5]]) if (n) text(LEFT + 4, y ?? 0, `${count(n)} reading${n > 1 ? "s" : ""} off scale`);
      show2 = () => {
        about = over >= 0 ? over : only;
        for (const [e, g, strength] of parts) {
          e.setAttribute("opacity", String(faded(g) * strength));
          if (e.classList.contains("box")) e.classList.toggle("chosen", g === about);
        }
        names();
        paint();
      };
      show2();
      const tip = add(svg, "g", {});
      hover = (mx, my) => {
        const g = mx >= X0 && mx < X0 + boxes && my > TOP && my < B + 32 ? Math.min(k - 1, Math.floor((mx - X0) / slot)) : -1;
        if (g !== over) {
          over = g;
          show2();
        }
        tip.replaceChildren();
        if (my < TOP || my > B || mx < LEFT || mx > W) return;
        let said2 = [], at = mx, aside = 12;
        if (p2.x && mx <= R && !places) {
          const all2 = [...new Set(p2.groups.flatMap((g2) => g2.trend.map((q) => q[0])))], near = all2.reduce((a, b) => Math.abs(X(b) - mx) < Math.abs(X(a) - mx) ? b : a, all2[0] ?? 0);
          at = X(near);
          const day = 864e5, monday = 4 * day, from = p2.each && Math.floor((near - monday) / p2.each) * p2.each + monday, dated = (t, last) => when(t, p2.each >= day || !p2.each && all2.every((q) => q % day === 0) ? day : p2.each % 6e4 || all2.some((q) => q % 6e4) ? 1e3 : 6e4, last);
          said2 = [
            (p2.each && p2.each !== day ? `${dated(from)} to ${dated(from + p2.each - (p2.each >= day ? day : 0), from)}` : dated(p2.each ? from : near)) + ", mean",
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
          const g2 = p2.groups[over], differ = different[over]?.size ?? 0;
          if (!g2 || g2.mean === null) return;
          at = X0 + (over + 0.5) * slot;
          aside = 0;
          said2 = [
            `${p2.groupName} ${g2.name}`,
            `mean ${value(g2.mean)}${g2.reach === null ? "" : ` (95% range ${value(g2.mean - g2.reach)} to ${value(g2.mean + g2.reach)})`}`,
            ...g2.box ? [`median ${value(g2.box[2])}, middle half ${value(g2.box[1])} to ${value(g2.box[3])}`] : [],
            `${count(g2.n)} reading${g2.n > 1 ? "s" : ""}${g2.out ? `, ${count(g2.out)} outside` : ""}`,
            ...p2.test ? [g2.n < 2 ? "too few to test" : differ ? tested < 3 ? "clearly different from the other" : `clearly different from ${differ} of the ${tested - 1} others` : "not clearly different from any other"] : [],
            ...g2.n > 1 && !g2.box ? ["with so few readings, take this with care"] : []
          ];
        }
        if (!said2.length) return;
        const width = Math.max(...said2.map(wide)) + 18, height = said2.length * 16 + 10;
        const left2 = Math.max(2, Math.min(W - width - 4, !aside ? at - width / 2 : at > W / 2 ? at - width - aside : at + aside));
        const highest = aside ? 0 : Y(Math.max(...[p2.groups[over]?.box?.[4] ?? [], (p2.groups[over]?.far ?? []).map((q) => q[0])].flat())), lowest = aside ? 0 : Y(Math.min(...[p2.groups[over]?.box?.[0] ?? [], (p2.groups[over]?.far ?? []).map((q) => q[0])].flat()));
        const top = Math.max(0, aside ? Math.min(my - 10, H - height - 2) : highest - height - 10 >= TOP ? TOP : Math.min(B - height, lowest + 10) > lowest ? B - height : TOP);
        add(tip, "rect", { x: left2, y: top, width, height, rx: 5, class: "tip" });
        said2.forEach((line, i) => add(tip, "text", { x: left2 + 9, y: top + 17 + i * 16, class: i ? "ink" : "quiet" }, line));
      };
    }
    host.addEventListener("pointermove", (e) => {
      const r = host.getBoundingClientRect();
      hover(e.clientX - r.left, e.clientY - r.top);
    });
    host.addEventListener("pointerleave", () => hover(-1, -1));
    host.addEventListener("click", () => {
      if (over >= 0) choose(over === only ? -1 : over);
    });
    function choose(group) {
      only = group;
      show2();
      chose(group);
    }
    new ResizeObserver(draw).observe(host);
    return { draw, points: (on2) => {
      points2 = on2;
      show2();
    }, choose, mark: (marks) => {
      layer = marks;
      show2();
    } };
  }

  // src/chart/host.ts
  var picture = (json) => JSON.parse(json);

  // src/chart/numbers.ts
  var MOST = 8;
  function make(tag, name = "", text = "", ...inside) {
    const e = document.createElement(tag);
    if (name) e.className = name;
    if (text) e.textContent = text;
    e.append(...inside);
    return e;
  }
  function table(rows) {
    const lines = rows.map((row, i) => make("tr", "", "", ...row.map((cell) => {
      const e = make(i ? "td" : "th", "", typeof cell === "string" ? cell : "");
      if (typeof cell !== "string") e.append(cell);
      return e;
    })));
    return make("table", "", "", make("thead", "", "", ...lines.slice(0, 1)), make("tbody", "", "", ...lines.slice(1)));
  }
  var chance = (p2, clear) => make("span", clear ? "clear" : "", clear ? `${p2}*` : p2);
  function numbers2(host, p2, choose) {
    const value = writer(p2), fine = (v) => v === null ? "" : value(v), name = (i) => p2.groups[i]?.name ?? "";
    const few = p2.groups.filter((g) => g.box).length < 2;
    const exact = 10 ** (Math.floor(Math.log10(Math.min(...p2.groups.flatMap((g) => g.error || [])))) - 1);
    let chosen = -1;
    const names = p2.groups.map((g, i) => {
      const e = make("button", "name", g.name);
      e.addEventListener("click", () => choose(i === chosen ? -1 : i));
      return e;
    });
    const means = make(
      "section",
      "",
      "",
      make("h2", "", "Means"),
      table([
        [p2.groupName, "Readings", "Mean", "Std error", "Lower 95%", "Upper 95%"],
        ...p2.groups.flatMap((g, i) => g.mean === null ? [] : [[names[i] ?? "", g.n.toLocaleString("en"), value(g.mean), g.error ? said(g.error, exact) : fine(g.error), fine(g.reach === null ? null : g.mean - g.reach), fine(g.reach === null ? null : g.mean + g.reach)]])
      ]),
      make("p", "note", "The 95% range comes from each group's own spread, with 5 readings or more.")
    );
    const test = p2.test, pairs = make("section", "pairs");
    if (test) host.replaceChildren(
      make(
        "section",
        "",
        "",
        make("h2", "", test.name),
        table([test.cells.map(([label]) => label), test.cells.map(([label, said2]) => label === "p" ? chance(said2, test.clear) : said2)]),
        ...test.said.map((line) => make("p", "", line)),
        make("p", "note", `Method: ${test.name}, 95% level.`)
      ),
      pairs,
      means
    );
    else host.replaceChildren(means);
    const show2 = (group) => {
      chosen = group;
      names.forEach((e, i) => e.setAttribute("aria-pressed", String(i === group)));
      if (!test || !p2.pairs.length) return;
      const sure = (i) => p2.groups[i]?.box, clear = p2.pairs.filter((q) => q[4] && (few || sure(q[0]) && sure(q[1]))), mine = group < 0 ? clear.slice(0, MOST) : p2.pairs.filter((q) => q[0] === group || q[1] === group);
      const title = group >= 0 ? `${p2.groupName} ${name(group)} against the others` : clear.length > MOST ? `The ${MOST} largest of ${clear.length.toLocaleString("en")} clear differences` : "Clear differences";
      const rows = group < 0 ? mine.map((q) => [`${name(q[0])} above ${name(q[1])}`, value(q[2]), chance(q[3], q[4])]) : mine.map((q) => [q[0] === group ? q[1] : q[0], q[0] === group ? q[2] : -q[2], q[3], q[4]]).sort((a, b) => a[1] - b[1]).map(([other, gap, chances, sure2]) => [name(other), `${gap > 0 ? "+" : ""}${value(gap)}`, chance(chances, sure2)]);
      pairs.replaceChildren(
        make("h2", "", title),
        ...rows.length ? [table([[p2.groupName, "Difference", "p"], ...rows])] : [make("p", "", "No two groups are clearly different.")],
        make("p", "note", `${test.pairs}${test.pairs && " "}* below 0.05. ${group < 0 ? "Click a group to see it against all others." : ""}`)
      );
    };
    show2(-1);
    return show2;
  }

  // src/chart/page.ts
  var p = picture(byId("picture").textContent ?? "");
  var button = byId("points");
  byId("title").textContent = p.title;
  byId("about").textContent = p.about;
  var show = numbers2(byId("numbers"), p, (group) => chart.choose(group));
  var chart = trendBox(byId("chart"), p, show);
  var on = p.points;
  var points = () => {
    button.setAttribute("aria-pressed", String(on));
    chart.points(on);
  };
  button.hidden = !p.dots.length;
  button.addEventListener("click", () => {
    on = !on;
    points();
  });
  matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => chart.draw());
  points();
})();
