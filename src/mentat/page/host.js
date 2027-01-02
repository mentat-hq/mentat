"use strict";
// What VS Code's webview gives the panel, for mentat's own page: the panel's screens (ui/src) run here unchanged.
// It enters with the one-time code behind the # (src/mentat/web.py), sends the panel's messages and hands it mentat's.
(() => {
  const KEY = "mentat-key", STATE = "mentat-state", MOST = 32 * 1024 * 1024;  // MAX_BODY in web.py
  const code = location.hash.slice(1);
  if (code) history.replaceState(null, "", "/");  // before anything else: gone from the address and from history

  const light = matchMedia("(prefers-color-scheme: light)");
  const theme = () => {  // data-theme: the person's choice, dark, light or computer (webhost.py)
    const chosen = document.body.dataset.theme, on = chosen === "light" || (chosen === "computer" && light.matches);
    document.body.classList.toggle("vscode-light", on);
    document.body.classList.toggle("vscode-dark", !on);
  };
  theme();
  light.addEventListener("change", theme);

  let over = false, leaving = false, broke = false;  // a reload breaks the stream too, and must keep the key
  const stays = () => { leaving = false; if (broke) end(); };
  let still = 0;
  addEventListener("beforeunload", () => { leaving = true; clearTimeout(still); still = setTimeout(stays, 3000); });  // Firefox breaks the stream before "pagehide"; a link to a download doesn't leave at all
  addEventListener("pagehide", () => { leaving = true; clearTimeout(still); });
  addEventListener("pageshow", stays);  // back from the browser's cache, and mentat may be gone
  let again = false, elsewhere = false;  // how it ended (web.py)
  const hex = (bytes) => Array.from(new Uint8Array(bytes), (b) => b.toString(16).padStart(2, "0")).join("");
  // The new version needs a moment, and its port was mentat's all the time. If it didn't start, somebody else may stand there:
  // so it proves first that it has our key. patience: how long to wait for it.
  const back = async (patience) => {
    const key = sessionStorage.getItem(KEY) || "", enc = new TextEncoder();
    const by = await crypto.subtle.importKey("raw", enc.encode(key), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
    for (const last = Date.now() + patience; ; await new Promise((r) => setTimeout(r, 300))) {
      try {
        const asked = hex(crypto.getRandomValues(new Uint8Array(32)));
        const { proof } = await (await ask("/proof", JSON.stringify({ asked }), "", 20000)).json();
        if (proof !== hex(await crypto.subtle.sign("HMAC", by, enc.encode("mentat page " + asked)))) return false;
        const text = document.getElementById("input")?.value ?? "";
        if (again || text) await ask("/send", JSON.stringify({ type: "draft", text }), key, 20000);
        return true;
      } catch { if (Date.now() >= last) return false; /* not there yet */ }
    }
  };
  // It never sends its key again before mentat has proved itself: once mentat has stopped, another program could stand at its address.
  const end = async () => {
    broke = true;
    if (over || leaving) return;
    over = true;
    await new Promise((r) => setTimeout(r, 200));  // a refused message can be faster than mentat's last word
    if (document.readyState !== "complete") await new Promise((r) => window.addEventListener("load", r, { once: true }));  // the panel starts on a whole page
    const typed = window.mentatPage?.unsaved?.() ?? [];  // files with typing that isn't on the disk (ui/src/app/Editor.tsx)
    if (code && !entered) await redeem(5000).catch(() => {});  // cut before the answer came
    // Without a last word the connection was only cut, by Esc while the page loads (webhost.py) or on its way.
    if (!elsewhere && !typed.length && await back(again ? 30000 : 0).catch(() => false) && window.mentatReload()) await new Promise((r) => setTimeout(r, 3000));  // still here after that: another Esc stopped it
    sessionStorage.removeItem(KEY);
    document.body.inert = false;
    const p = document.createElement("p");
    p.className = "page-over";
    p.textContent = again ? "mentat is updated. Open it again from your apps."
      : elsewhere ? "mentat is open in another window." : "mentat stopped or went on in another window. Open it again to use it here.";
    document.body.replaceChildren(p, ...typed.flatMap(({ path, text }) => {
      const say = document.createElement("p"), area = document.createElement("textarea");
      say.className = "page-over"; say.textContent = `${path} isn't saved. This is what you typed, to copy:`;
      area.className = "page-typed"; area.readOnly = true; area.value = text; area.ariaLabel = path;
      return [say, area];
    }));
  };
  const ask = async (path, body, key, patience) => {
    const r = await fetch(path, { method: "POST", body, headers: key ? { "X-Mentat-Key": key } : {}, signal: patience ? AbortSignal.timeout(patience) : null });
    if (!r.ok) throw new Error(String(r.status));
    return r;
  };
  // Marked as ours: the panel takes any message event, and a real one could come from another window.
  const tell = (data) => window.dispatchEvent(new MessageEvent("message", { data }));
  window.addEventListener("message", (e) => { if (e.isTrusted) e.stopImmediatePropagation(); }, true);

  const listen = async (stream) => {
    const reader = stream.body.pipeThrough(new TextDecoderStream()).getReader();
    for (let rest = ""; ;) {
      const { value, done } = await reader.read();
      if (done) return;
      const lines = (rest + value).split("\n");
      rest = lines.pop();
      for (const line of lines) {
        if (!line) continue;
        const m = JSON.parse(line);
        if (m.type === "theme") { document.body.dataset.theme = m.value; theme(); }
        else if (m.type === "over" && !over) { again = !!m.again; elsewhere = !again; document.body.inert = again; }  // what you typed now would be lost
        else tell(m);
      }
    }
  };
  let entered = false;
  const redeem = async (patience) => { sessionStorage.setItem(KEY, (await (await ask("/key", JSON.stringify({ code }), "", patience)).json()).key); entered = true; };
  const enter = async () => {
    if (code) await redeem();
    const key = sessionStorage.getItem(KEY) || "";
    listen(await ask("/events", "", key)).then(end, end);
    return key;
  };
  let chain = enter();  // one message at a time, in order, and none before the answers have a way back
  chain.catch(end);
  const post = (body) => {
    chain = chain.then(async (key) => { if (!over && !broke) await ask("/send", body, key); return key; });  // never to who comes after mentat
    chain.catch(end);
  };
  // mentat notifies you on the desktop only while you aren't here. Not "visibilitychange": that comes during a reload too.
  const seen = () => { if (!leaving) post(JSON.stringify({ type: "seen", on: document.hasFocus() })); };
  for (const kind of ["focus", "blur"]) addEventListener(kind, seen);
  seen();

  // A piece of a dropped file (ui/src/app/Drop.tsx), beside the messages, which don't wait for it.
  window.mentatPiece = async (word, body) => {
    const key = await chain;
    if (over || broke) return false;
    try { return (await fetch("/piece", { method: "POST", body, headers: { "X-Mentat-Key": key, "X-Mentat-Piece": word } })).ok; } catch { return false; }
  };
  window.acquireVsCodeApi = () => ({
    postMessage(msg) {
      if (window.mentatPage?.take(msg)) return;  // what VS Code itself did for the panel: menus, files, the chats' list (ui/src/app)
      const body = JSON.stringify(msg);
      if (new Blob([body]).size > MOST) {
        tell({ type: "error", text: "That message is too big. Attach fewer or smaller pictures." });
        return;
      }
      post(body);
    },
    getState() { try { return JSON.parse(sessionStorage.getItem(STATE) || "null"); } catch { return null; } },
    setState(s) { sessionStorage.setItem(STATE, JSON.stringify(s)); return s; },
  });

  // Links open beside mentat, and the site behind one learns nothing about this page.
  for (const kind of ["click", "auxclick"]) document.addEventListener(kind, (e) => {  // the second: the middle button
    const a = e.target instanceof Element && e.target.closest("a[href]");
    if (!a || e.button === 2) return;
    e.preventDefault();
    if (/^https?:$/.test(a.protocol)) window.mentatLink(a.href);
  });
  // mentat's window is a browser of its own, without your sign-ins (starter.py): your usual one opens the links. A tab opens them beside it.
  window.mentatLink = (url) => { if (document.body.dataset.links || matchMedia("(display-mode: standalone)").matches) post(JSON.stringify({ type: "open_link", url })); else window.open(url, "_blank", "noopener,noreferrer"); };
  for (const kind of ["dragover", "drop"]) window.addEventListener(kind, (e) => e.preventDefault());  // a dropped file would replace the page
})();
