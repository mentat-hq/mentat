// mentat Settings panel (webview side). Builds rows once from the host's state, then updates values
// in place, so a save or an outside settings.json edit never rebuilds or moves the layout.
(function () {
  "use strict";
  const vscode = acquireVsCodeApi();
  const sectionsEl = document.getElementById("sections");
  const statusEl = document.getElementById("status");
  const rows = new Map(); // key -> { spec, el, update(spec) }
  let models = [];
  let statusTimer = null;

  const X_ICON = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 4l8 8M12 4l-8 8"/></svg>';
  const h = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const send = (msg) => vscode.postMessage(msg);
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

  function flashStatus(text) {
    statusEl.textContent = text;
    statusEl.classList.add("on");
    clearTimeout(statusTimer);
    statusTimer = setTimeout(() => statusEl.classList.remove("on"), 1600);
  }

  function setValue(spec, value) {
    spec.value = value;
    send({ type: "set", key: spec.key, value, reload: Boolean(spec.reload) });
  }

  // ---- meta line: where the value comes from, and how to undo it ----
  function buildMeta(row) {
    const meta = h("div", "meta");
    row.update.push((spec) => {
      meta.innerHTML = "";
      if (spec.workspaceSet) {
        meta.appendChild(h("span", "badge ws", "This workspace"));
        const b = h("button", "mini", "Use user value");
        b.title = "Remove the override in this workspace's settings.json";
        b.onclick = () => send({ type: "reset", key: spec.key, scope: "workspace" });
        meta.appendChild(b);
      } else if (spec.userSet && !same(spec.value, spec.defaultValue)) {
        meta.appendChild(h("span", "badge", "Changed"));
        const b = h("button", "mini", "Reset to default");
        b.onclick = () => send({ type: "reset", key: spec.key, scope: "user" });
        meta.appendChild(b);
      }
      if (spec.reload) {
        const note = h("span", "reload-note" + (row.needsReload ? " on" : ""));
        note.append(document.createTextNode("Applies after a reload"));
        const r = h("button", "mini", "Reload window");
        r.onclick = () => send({ type: "reload_window" });
        note.appendChild(r);
        meta.appendChild(note);
      }
    });
    return meta;
  }

  // ---- controls ----
  function toggle(row) {
    const b = h("button", "toggle");
    b.setAttribute("role", "switch");
    b.setAttribute("aria-label", row.spec.label);
    b.onclick = () => { const v = b.getAttribute("aria-checked") !== "true"; b.setAttribute("aria-checked", String(v)); setValue(row.spec, v); };
    row.update.push((spec) => b.setAttribute("aria-checked", String(Boolean(spec.value))));
    return b;
  }

  function text(row) {
    const i = h("input", "text" + (row.spec.mono ? " mono" : ""));
    i.type = "text";
    i.spellcheck = false;
    i.placeholder = row.spec.placeholder || "";
    i.setAttribute("aria-label", row.spec.label);
    if (row.spec.suggest === "models") {
      const dl = h("datalist");
      dl.id = "dl-" + row.spec.key;
      i.setAttribute("list", dl.id);
      document.body.appendChild(dl);
      row.fillModels = () => { dl.innerHTML = ""; for (const m of models) { const o = h("option"); o.value = m; dl.appendChild(o); } };
      row.fillModels();
    }
    const commit = () => { const v = i.value.trim(); if (v !== String(row.spec.value || "")) setValue(row.spec, v); };
    i.addEventListener("change", commit);
    i.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); commit(); i.blur(); } });
    row.update.push((spec) => { if (document.activeElement !== i) i.value = spec.value == null ? "" : String(spec.value); });
    return i;
  }

  function segmented(row) {
    const wrap = h("div");
    const seg = h("div", "seg");
    seg.setAttribute("role", "group");
    seg.setAttribute("aria-label", row.spec.label);
    const about = h("div", "seg-about");
    const hasPreview = (row.spec.options || []).some((o) => PREVIEWS[row.spec.key + ":" + o.value]);
    const preview = hasPreview ? h("div", "preview") : null;
    const show = (v) => { if (preview) preview.innerHTML = PREVIEWS[row.spec.key + ":" + v] || ""; };
    const btns = (row.spec.options || []).map((o) => {
      const b = h("button", "", o.value);
      b.addEventListener("mouseenter", () => { show(o.value); about.textContent = o.about; });
      b.addEventListener("focus", () => { show(o.value); about.textContent = o.about; });
      b.addEventListener("mouseleave", () => paint(row.spec.value));
      b.onclick = () => {
        if (row.spec.value === o.value) return;
        if (row.spec.reload) row.needsReload = true;
        setValue(row.spec, o.value);
        paint(o.value);
      };
      seg.appendChild(b);
      return [o, b];
    });
    const paint = (v) => {
      for (const [o, b] of btns) b.setAttribute("aria-pressed", String(o.value === v));
      const cur = btns.find(([o]) => o.value === v);
      about.textContent = cur ? cur[0].about : "";
      show(v);
    };
    row.update.push((spec) => paint(spec.value));
    if (preview) {
      wrap.className = "seg-wrap";
      const left = h("div");
      left.append(seg, about);
      wrap.append(left, preview);
    } else wrap.append(seg, about);
    return wrap;
  }

  function chips(row) {
    const wrap = h("div");
    const add = h("div", "chips-add");
    const input = h("input");
    input.type = "text";
    input.spellcheck = false;
    input.autocomplete = "off";
    input.placeholder = row.spec.placeholder || "";
    input.setAttribute("aria-label", "Add to " + row.spec.label);
    const addBtn = h("button", "", "Add");
    add.append(input, addBtn);
    const box = h("div", "chips");
    box.setAttribute("aria-live", "polite");
    let items = [];
    const render = () => {
      box.innerHTML = "";
      if (!items.length) { box.appendChild(h("span", "empty", "None yet.")); return; }
      items.forEach((cmd, i) => {
        const c = h("span", "chip");
        c.title = cmd;
        const rm = h("button");
        rm.innerHTML = X_ICON;
        rm.title = "Remove " + cmd;
        rm.setAttribute("aria-label", "Remove " + cmd);
        rm.onclick = () => { items.splice(i, 1); render(); setValue(row.spec, items.slice()); };
        c.append(h("span", "", cmd), rm);
        box.appendChild(c);
      });
    };
    const doAdd = () => {
      const fresh = [];
      for (const raw of input.value.split(/[\n,]/)) {
        const c = raw.trim().replace(/\s+/g, " ");
        if (!c) continue;
        const at = items.indexOf(c);
        if (at >= 0) {
          const el = box.children[at];
          if (el) { el.classList.add("flash"); el.scrollIntoView({ block: "nearest" }); setTimeout(() => el.classList.remove("flash"), 700); }
        } else if (!fresh.includes(c)) fresh.push(c);
      }
      input.value = "";
      input.focus();
      if (!fresh.length) return;
      items.push(...fresh);
      render();
      box.scrollTop = box.scrollHeight;
      setValue(row.spec, items.slice());
    };
    addBtn.onclick = doAdd;
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); doAdd(); } });
    row.update.push((spec) => { const next = Array.isArray(spec.value) ? spec.value.slice() : []; if (!same(next, items)) { items = next; render(); } });
    wrap.append(add, box);
    return wrap;
  }

  // Mini previews for visual choices, drawn as they look in the chat panel. Keyed "setting:value".
  const BARS = '<g class="pv-bars"><rect x="34" y="10" width="70" height="7" rx="3.5"/><rect x="54" y="24" width="50" height="7" rx="3.5"/>'
    + '<rect x="34" y="40" width="62" height="7" rx="3.5"/><rect x="48" y="54" width="56" height="7" rx="3.5"/><rect x="34" y="70" width="44" height="7" rx="3.5"/></g>';
  const PREVIEWS = {
    "railStyle:line": '<svg viewBox="0 0 112 88" aria-hidden="true">' + BARS
      + '<line class="pv-line" x1="16" y1="8" x2="16" y2="70"/>'
      + '<circle class="pv-dot" cx="16" cy="14" r="2"/><circle class="pv-dot" cx="16" cy="28" r="2"/><circle class="pv-dot" cx="16" cy="44" r="2"/><circle class="pv-dot on" cx="16" cy="58" r="2.6"/>'
      + '<path class="pv-chev" d="M11 75l5 5 5-5"/></svg>',
    "railStyle:sandworm": '<svg viewBox="0 0 112 88" aria-hidden="true">' + BARS
      + '<g class="pv-worm"><rect x="14.5" y="8" width="3" height="7" rx="1.5"/><rect x="14" y="18" width="4" height="8" rx="2"/>'
      + '<rect x="13" y="29" width="6" height="9" rx="3"/><rect x="12" y="41" width="8" height="10" rx="4"/><rect x="11" y="54" width="10" height="11" rx="5"/></g>'
      + '<circle class="pv-mouth" cx="16" cy="75" r="6"/><circle class="pv-pulse" cx="16" cy="75" r="6"/></svg>',
  };

  const CONTROLS = { toggle, text, segmented, chips };

  function buildRow(spec) {
    const row = { spec, update: [] };
    const wide = spec.control === "chips" || spec.control === "segmented";
    const el = h("div", "row" + (wide ? " wide" : ""));
    el.id = "set-" + spec.key;
    const info = h("div");
    const label = h("div", "label");
    label.append(h("span", "", spec.label), buildMeta(row));
    info.append(label, h("p", "desc", spec.description || ""));
    const control = (CONTROLS[spec.control] || text)(row);
    if (wide) { info.appendChild(control); el.appendChild(info); }
    else el.append(info, control);
    row.el = el;
    return row;
  }

  function applyState(state) {
    models = state.models || models;
    if (!rows.size) {
      for (const sec of state.sections) {
        const s = h("section", "section");
        s.appendChild(h("h2", "", sec.title));
        const card = h("div", "card");
        for (const spec of sec.rows) { const r = buildRow(spec); rows.set(spec.key, r); card.appendChild(r.el); }
        s.appendChild(card);
        sectionsEl.appendChild(s);
      }
      document.getElementById("openWsJson").style.visibility = state.hasWorkspace ? "visible" : "hidden";
    }
    for (const sec of state.sections) {
      for (const spec of sec.rows) {
        const r = rows.get(spec.key);
        if (!r) continue;
        Object.assign(r.spec, spec);
        for (const fn of r.update) fn(r.spec);
      }
    }
  }

  window.addEventListener("message", ({ data: m }) => {
    if (m.type === "state") applyState(m);
    else if (m.type === "models") { models = m.models || []; for (const r of rows.values()) if (r.fillModels) r.fillModels(); }
    else if (m.type === "saved") flashStatus("Saved");
    else if (m.type === "focus") {
      const r = rows.get(m.key);
      if (!r) return;
      r.el.scrollIntoView({ block: "center" });
      r.el.classList.add("flash");
      setTimeout(() => r.el.classList.remove("flash"), 900);
      const inp = r.el.querySelector("input") || r.el.querySelector(".toggle, .seg button");
      if (inp) inp.focus();
    }
  });

  document.getElementById("openUserJson").onclick = () => send({ type: "open_json", scope: "user" });
  document.getElementById("openWsJson").onclick = () => send({ type: "open_json", scope: "workspace" });
  document.getElementById("openVsSettings").onclick = () => send({ type: "open_vscode_settings" });
  send({ type: "ready" });
})();
