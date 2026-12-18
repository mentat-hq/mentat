// Named regions of the mentat panel, dumped at every screenshot by scripts/uicheck/run.mjs (the mockup) and
// scripts/vscode-real-check.mjs (real VS Code), then paired by name in scripts/mockups/fidelity.py.
// A region is every visible element with an id, plus every visible match of the class selectors below.
// To score a new part of the UI, give it an id or add its selector here (docs/mockups.md).

export const REGION_SELECTORS = [
  // chat
  ".msg", ".msg-react", ".msg-edit", ".msg-imgs", ".mode-note", ".done-foot", ".mcp-note",
  // cards
  ".card", ".card-head", ".card-actions button", ".cmd-label", ".cmd-why", ".ask-input", ".edit-risks",
  // welcome
  ".welcome", ".welcome-title", ".welcome-sub", ".w-sigil-slot", ".starters .chip", ".recent-row", ".ghost-switch",
  // worker
  ".work", ".wchip", ".wc-title", ".wc-mark",
  // composer and strip
  ".composer-bar", ".mode-strip", ".mode-seg button", ".ctx-usage", ".img-chip", ".queue-item",
  // popovers, menus, tooltip
  ".mode-pop.open", ".usage-pop.open", ".allow-pop.open", ".model-menu.open", ".model-menu.open .m-row",
  ".m-tip.on", ".al-tag", ".up-row", ".stats-grid",
  // rail
  ".turn-dot",
  // Settings tab (settings/settings.html), scored when a recipe shoots it after {"frame": "settings"}
  ".top", ".top .glyph", ".top h1", ".section h2", ".row", ".row .label", ".toggle", ".act", ".chips-add button", ".badge",
];

// A JS expression, evaluated inside the panel document, that returns
// { w, h, theme, regions: [{ name, x, y, w, h, fg, bg, own, border, bw, size, weight, text, clip }] } in CSS px.
// own: the element itself holds text (not only its children), so its fg/bg pair is checked for contrast.
// fg/bg are computed colours: bg is the first mostly-opaque background up the tree, composited
// over the page background, so a region's colour is what a person sees behind its text.
export function regionsJS() {
  return `(() => {
  const SELS = ${JSON.stringify(REGION_SELECTORS)};
  const parse = (s) => {
    const m = /rgba?\\(([\\d.]+),\\s*([\\d.]+),\\s*([\\d.]+)(?:,\\s*([\\d.]+))?\\)/.exec(s || "");
    if (m) return [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : +m[4]];
    // color-mix() and friends compute to color(srgb r g b / a), channels 0-1
    const c = /color\\(srgb\\s+([\\d.e-]+)\\s+([\\d.e-]+)\\s+([\\d.e-]+)(?:\\s*\\/\\s*([\\d.]+))?\\)/.exec(s || "");
    return c ? [255 * c[1], 255 * c[2], 255 * c[3], c[4] === undefined ? 1 : +c[4]] : null;
  };
  const over = (top, under) => { const a = top[3]; return [0, 1, 2].map((i) => top[i] * a + under[i] * (1 - a)).concat(1); };
  const pageBg = (() => { const c = parse(getComputedStyle(document.body).backgroundColor); return c && c[3] > 0 ? c : (document.body.classList.contains("vscode-light") ? [255, 255, 255, 1] : [24, 24, 24, 1]); })();
  const bgOf = (el) => {
    const stack = [];
    for (let cur = el; cur && cur.nodeType === 1; cur = cur.parentElement) {
      const c = parse(getComputedStyle(cur).backgroundColor);
      if (c && c[3] > 0.02) { stack.push(c); if (c[3] > 0.98) break; }
    }
    let out = pageBg;
    for (const c of stack.reverse()) out = over(c, out);
    return out.slice(0, 3).map(Math.round);
  };
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return false;
    if (r.bottom < 0 || r.right < 0 || r.top > innerHeight || r.left > innerWidth) return false;
    for (let cur = el; cur && cur.nodeType === 1; cur = cur.parentElement) {
      const cs = getComputedStyle(cur);
      if (cs.display === "none" || cs.visibility === "hidden" || Number(cs.opacity) < 0.05) return false;
    }
    return true;
  };
  // Covered: an opaque surface that is no relative of the element lies over its centre (the Overview page over
  // the chat). A person cannot see it, and what it shows there depends on timing (the live strip's phase text
  // made overview-light-open score 85 against its own mockup), so it is no region. Elements that take no
  // pointer events cannot be hit-tested and stay.
  const covered = (el) => {
    if (getComputedStyle(el).pointerEvents === "none") return false;
    const r = el.getBoundingClientRect();
    const x = Math.min(Math.max(r.left + r.width / 2, 0), innerWidth - 1), y = Math.min(Math.max(r.top + r.height / 2, 0), innerHeight - 1);
    const hit = document.elementFromPoint(x, y);
    if (!hit || hit === el || el.contains(hit) || hit.contains(el)) return false;
    for (let cur = hit; cur && cur.nodeType === 1 && !cur.contains(el); cur = cur.parentElement) {
      const c = parse(getComputedStyle(cur).backgroundColor);
      if (c && c[3] > 0.98) return true;
    }
    return false;
  };
  const seen = new Set(), out = [];
  const add = (el, name) => {
    if (seen.has(el) || !visible(el) || covered(el)) return;
    seen.add(el);
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    const fg = parse(cs.color) || [0, 0, 0, 1], bg = bgOf(el);
    let alpha = fg[3];  // opacity up the tree dims the text a person sees
    for (let cur = el; cur && cur.nodeType === 1; cur = cur.parentElement) alpha *= Number(getComputedStyle(cur).opacity);
    const own = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    const text = (el.innerText || el.value || "").trim().replace(/\\s+/g, " ").slice(0, 60);
    // Clipped: the box cuts its own text off with no ellipsis (a person can't read the rest).
    const clip = !!text && cs.textOverflow !== "ellipsis" && cs.overflowX !== "visible" && el.scrollWidth > el.clientWidth + 1
      && !/auto|scroll/.test(cs.overflowX) && el.children.length === 0;
    out.push({ name, x: r.left, y: r.top, w: r.width, h: r.height,
      fg: over([fg[0], fg[1], fg[2], alpha], bg).slice(0, 3).map(Math.round), bg, own, border: (parse(cs.borderTopColor) || [0, 0, 0, 0]).map(Math.round),
      bw: parseFloat(cs.borderTopWidth) || 0, size: parseFloat(cs.fontSize) || 0, weight: parseInt(cs.fontWeight, 10) || 400, text, clip });
  };
  for (const el of document.querySelectorAll("[id]")) if (el.id && !/^m-?tip/.test(el.id)) add(el, "#" + el.id);
  for (const s of SELS) for (const el of document.querySelectorAll(s)) add(el, s);
  // The theme VS Code gave the panel, so a mockup can be drawn in exactly the same colours and fonts.
  const vars = {}, st = document.documentElement.style;
  for (let i = 0; i < st.length; i++) if (st[i].startsWith("--vscode-")) vars[st[i]] = st.getPropertyValue(st[i]).trim();
  const bodyClass = ["vscode-light", "vscode-dark", "vscode-high-contrast", "vscode-high-contrast-light"].filter((c) => document.body.classList.contains(c)).join(" ");
  return { w: innerWidth, h: innerHeight, light: document.body.classList.contains("vscode-light"), theme: { bodyClass, vars }, regions: out };
})()`;
}
