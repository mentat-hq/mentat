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
        b.dataset.tip = "Remove this workspace override";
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
    let wrap = i;
    if (row.spec.suggest === "models") {
      // Own dropdown instead of a datalist: a datalist filters by the current text (so only the saved
      // model showed) and its native popup flickers in webviews.
      wrap = h("div", "combo");
      const btn = h("button", "combo-btn");
      btn.innerHTML = '<svg viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 4.5l3 3 3-3"/></svg>';
      btn.setAttribute("aria-label", "Choose " + row.spec.label);
      btn.tabIndex = -1;
      const list = h("div", "combo-list");
      list.setAttribute("role", "listbox");
      wrap.append(i, btn, list);
      const close = () => wrap.classList.remove("open");
      const open = () => {
        list.innerHTML = "";
        const opts = [...(row.spec.fixed || []), ...models.filter((m) => !(row.spec.fixed || []).includes(m))];
        for (const v of opts) {
          const o = h("button", "combo-opt" + (v === String(row.spec.value || "") ? " on" : ""), v || "default");
          o.setAttribute("role", "option");
          o.onclick = (e) => { e.stopPropagation(); i.value = v; close(); if (v !== String(row.spec.value || "")) setValue(row.spec, v); };
          list.appendChild(o);
        }
        if (!opts.length) list.appendChild(h("span", "combo-empty", "No models found"));
        wrap.classList.add("open");
      };
      btn.onclick = (e) => { e.stopPropagation(); wrap.classList.contains("open") ? close() : open(); };
      i.addEventListener("keydown", (e) => { if (e.key === "ArrowDown") { e.preventDefault(); open(); const f = list.querySelector(".combo-opt"); if (f) f.focus(); } if (e.key === "Escape") close(); });
      list.addEventListener("keydown", (e) => {
        const items = Array.from(list.querySelectorAll(".combo-opt"));
        const at = items.indexOf(document.activeElement);
        if (e.key === "ArrowDown" && at < items.length - 1) { e.preventDefault(); items[at + 1].focus(); }
        if (e.key === "ArrowUp") { e.preventDefault(); (at > 0 ? items[at - 1] : i).focus(); }
        if (e.key === "Escape") { close(); i.focus(); }
      });
      document.addEventListener("click", (e) => { if (!wrap.contains(e.target)) close(); });
      row.fillModels = () => { if (wrap.classList.contains("open")) open(); };
    }
    const commit = () => { const v = i.value.trim(); if (v !== String(row.spec.value || "")) setValue(row.spec, v); };
    i.addEventListener("change", commit);
    i.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); commit(); i.blur(); } });
    row.update.push((spec) => { if (document.activeElement !== i) i.value = spec.value == null ? "" : String(spec.value); });
    return wrap;
  }

  function segmented(row) {
    const wrap = h("div");
    const seg = h("div", "seg");
    seg.setAttribute("role", "group");
    seg.setAttribute("aria-label", row.spec.label);
    const about = h("div", "seg-about");
    const make = PREVIEWS[row.spec.preview];
    const preview = make ? h("div", "preview") : null;
    const show = (v) => { if (preview) preview.replaceChildren(make(v)); };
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
        c.dataset.tip = cmd;
        const rm = h("button");
        rm.innerHTML = X_ICON;
        rm.dataset.tip = "Remove " + cmd;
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

  // Previews for visual choices, built from the chat panel's own rail markup and CSS (media/rail.*).
  const CHEVRON = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 6 8 10.5 12.5 6"/></svg>';
  // Shows the real rail's scrolled-up state (a middle turn active, jump-to-latest shown), the only
  // state where both styles show all their parts. No "busy" pulse: the chat only pulses during a run.
  function railPreview(value) {
    const worm = value === "sandworm";
    const isDots = value === "dots";
    const pv = h("div", "pv " + (worm ? "rail-worm rail-head" : isDots ? "rail-dots" : "rail-line"));
    const bars = h("div", "pv-bars");
    for (const [w, right] of [[70, 0], [50, 1], [62, 0], [56, 1], [44, 0]]) {
      const bar = h("span");
      bar.style.width = w + "%";
      if (right) bar.style.marginLeft = "auto";
      bars.appendChild(bar);
    }
    const rail = h("div", "turn-rail on");
    const dots = h("div", "turn-dots");
    const nDots = isDots ? 12 : 7;  // enough dots for the dots style to show its faded dashes
    for (let i = 0; i < nDots; i++) dots.appendChild(h("button", "turn-dot" + (i === nDots - 3 ? " active" : "")));
    if (worm) shapeWorm(dots.children);
    else if (isDots) shapeDots(dots.children);
    const jump = h("button", "jump-latest on");
    jump.innerHTML = CHEVRON;
    rail.append(dots, jump);
    pv.append(rail, bars);
    return pv;
  }
  const PREVIEWS = { rail: railPreview };

  // One-shot actions (pickers, Ollama service): a button, no stored value.
  function action(row) {
    const wrap = h("div", "acts");
    const mk = (act, label) => {
      const b = h("button", "act", label);
      b.onclick = () => send({ type: "action", action: act });
      wrap.appendChild(b);
    };
    mk(row.spec.action, row.spec.button || "Open");
    if (row.spec.button2) mk(row.spec.button2.action, row.spec.button2.label);
    return wrap;
  }

  // Version (read-only): one mono chip; when the running agent lags the extension, both and an Update button.
  function version(row) {
    const wrap = h("div", "acts");
    const chip = h("span", "ver");
    const upd = h("button", "act", "Update");
    upd.onclick = () => send({ type: "action", action: "update" });
    const paint = (spec) => {
      const differs = spec.agentVersion && spec.agentVersion !== spec.value;
      chip.textContent = differs ? `ext ${spec.value} · agent ${spec.agentVersion}` : spec.value;
      chip.classList.toggle("off", Boolean(differs));
      upd.hidden = !differs;
      const d = row.el && row.el.querySelector(".desc");
      if (d) d.textContent = spec.description || "";
    };
    row.update.push(paint);
    paint(row.spec);
    wrap.append(chip, upd);
    return wrap;
  }

  const CONTROLS = { toggle, text, segmented, chips, action, version };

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

  // The chat's current mode tints the page like the rail: Ask bene, Edit oasis, Auto spice, Shai-Hulud ibad.
  function setMode(mode) {
    const mk = { ask: "m-ask", edit: "m-edit", auto: "m-auto", "shai-hulud": "m-worm" }[mode] || "m-edit";
    document.body.classList.remove("m-ask", "m-edit", "m-auto", "m-worm");
    document.body.classList.add(mk);
  }

  window.addEventListener("message", ({ data: m }) => {
    if (m.type === "state") applyState(m);
    else if (m.type === "mode") setMode(m.mode);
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
  send({ type: "ready" });
})();
