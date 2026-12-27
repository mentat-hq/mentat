// The page's code editor (src/mentat/page/editor.min.js) in a real browser under the page's own policy: typing, suggestions,
// text that changes on disk, undo, find. Called by tests/test_page_editor.py.
//   node scripts/uicheck/editor.mjs [--shot FILE.png [more.css ...]]
import { execFileSync, spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";

const ROOT = path.join(path.dirname(new URL(import.meta.url).pathname), "..", ".."), PAGE = path.join(ROOT, "src/mentat/page");
const at = process.argv.indexOf("--shot"), shot = at > 0 ? process.argv[at + 1] : "", more = at > 0 ? process.argv.slice(at + 2) : [];
const temp = fs.mkdtempSync(path.join(os.tmpdir(), "mentat-editor-"));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const ok = (yes, what) => { if (!yes) throw new Error("FAILED: " + what); console.log("ok   " + what); };

const policy = execFileSync(process.env.PYTHON || "python3", ["-c", "from mentat import web; print(web.policy('n'))"], { encoding: "utf8", env: { ...process.env, PYTHONPATH: path.join(ROOT, "src") } }).trim();
const css = [path.join(PAGE, "theme.css"), path.join(ROOT, "src/mentat/page/media/palette.css"), ...more, path.join(PAGE, "editor.css")];
const server = http.createServer((q, a) => {
  if (q.url === "/e.js") return a.setHeader("content-type", "text/javascript").end(fs.readFileSync(path.join(PAGE, "editor.min.js")));
  if (/^\/\d+\.css$/.test(q.url)) return a.setHeader("content-type", "text/css").end(fs.readFileSync(css[parseInt(q.url.slice(1))]));
  a.setHeader("content-security-policy", policy).setHeader("content-type", "text/html; charset=utf-8");
  a.end(`<!doctype html>${css.map((_, i) => `<link rel=stylesheet href=/${i}.css>`).join("")}<body style="margin:0;--back:var(--vscode-sideBar-background);--dim:var(--vscode-descriptionForeground)">
    <div id=fileView style="position:absolute;inset:0"><div class=ed id=box></div></div><script nonce=n src=/e.js></script>`);
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));

const exe = [process.env.MENTAT_UICHECK_CHROME, "/usr/bin/chromium", "/usr/bin/google-chrome", "/opt/pw-browsers/chromium"].find((c) => c && fs.existsSync(c));
const chrome = spawn(exe, ["--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--remote-debugging-port=0",
  "--user-data-dir=" + path.join(temp, "profile"), "--no-first-run", "--window-size=700,460", "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
let failed = 0, close = () => chrome.kill();
try {
  const url = await new Promise((r, j) => { let s = ""; chrome.stderr.on("data", (d) => { s += d; const m = /listening on (ws:\S+)/.exec(s); if (m) r(m[1]); }); setTimeout(() => j(new Error("Chrome didn't start: " + s)), 60000).unref(); });
  const ws = new WebSocket(url), waiting = new Map(), errors = [];
  await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
  let n = 0;
  ws.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.id) { waiting.get(m.id)(m.result); waiting.delete(m.id); }
    else if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.exception?.description);
    else if (m.method === "Log.entryAdded" && m.params.entry.level === "error" && !/favicon/.test(m.params.entry.url)) errors.push(m.params.entry.text);
  };
  const call = (method, params = {}, sessionId) => new Promise((r) => { waiting.set(++n, r); ws.send(JSON.stringify({ id: n, method, params, sessionId })); });
  close = () => call("Browser.close");  // killed, its helpers would still write into the profile
  const { targetId } = await call("Target.createTarget", { url: "about:blank" }), { sessionId } = await call("Target.attachToTarget", { targetId, flatten: true });
  const cdp = (method, params) => call(method, params, sessionId);
  const run = async (expression) => {
    const r = await cdp("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description);
    return r.result.value;
  };
  const type = async (text) => { for (const c of text) { await cdp("Input.dispatchKeyEvent", { type: "keyDown", text: c, key: c }); await cdp("Input.dispatchKeyEvent", { type: "keyUp", key: c }); } };
  const press = async (key, code, modifiers = 0, text) => { for (const t of ["keyDown", "keyUp"]) await cdp("Input.dispatchKeyEvent", { type: t, key, code: /^[a-z]$/.test(key) ? "Key" + key.toUpperCase() : key, windowsVirtualKeyCode: code, modifiers, ...(t === "keyDown" && text ? { text } : {}) }); };
  const until = async (what, js) => { for (const end = Date.now() + 10000; Date.now() < end; await sleep(20)) if (await run(`!!(${js})`)) return; throw new Error("FAILED: waited for " + what + ": " + JSON.stringify(await run(`[${js.split(' ===')[0]}, ed.spot()]`))); };
  const text = () => run("ed.text()"), CTRL = 2, SHIFT = 8;
  const count = "document.querySelector('.ed-find span').textContent";

  await cdp("Runtime.enable"); await cdp("Log.enable"); await cdp("Page.enable");
  await cdp("Page.navigate", { url: `http://127.0.0.1:${server.address().port}/` });
  await until("the editor's file", "window.mentatEditor && document.readyState === 'complete'");
  await run(`window.typed = 0; window.saved = 0; window.marked = 0; window.left = 0;
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") { if (!ed.escape()) left++; e.preventDefault(); e.stopImmediatePropagation(); } }, true);  // as the page has it
    window.open1 = (name, text) => { window.ed?.close(); window.ed = new mentatEditor.Editor(document.getElementById("box"), { name, text, onType: () => { typed++; }, onSave: () => { saved++; }, onMark: (n) => { marked = n; } }); ed.focus(); };
    window.py = "# Shipping costs\\nFREE = 50\\n\\ndef shipping(amount, weight):\\n    if amount >= FREE:\\n        return 0\\n    return 4.5 + weight\\n" + "x = 1\\n".repeat(400);
    open1("/p/shop.py", py)`);
  await until("a Python file's colours", "document.querySelector('.ed .f') && document.querySelector('.ed .c')");  // a busy computer gets them a moment later
  ok(await run("document.querySelectorAll('.ed .k').length > 3 && document.querySelectorAll('.ed .c').length === 1 && document.querySelector('.ed .f')?.textContent === 'shipping' && new Set(['k', 'f', 'n', 'c'].map((c) => getComputedStyle(document.querySelector('.ed .' + c)).color)).size === 4"), "a Python file has its colours");

  await press("End", 35); await press("Enter", 13, 0, "\r"); await type("wei");
  await until("the suggestions", "document.querySelector('.cm-tooltip-autocomplete li[aria-selected]')?.textContent === 'weight'");
  if (shot) { await sleep(400); fs.writeFileSync(shot, Buffer.from((await cdp("Page.captureScreenshot", {})).data, "base64")); }
  await sleep(120);  // a list this young takes no key yet, so that Enter at a line's end stays one
  await press("Tab", 9);
  ok((await text()).startsWith("# Shipping costs\nweight\nFREE"), "a word of the file is suggested, and Tab takes it");
  await type(" re"); await until("a keyword", "document.querySelector('.cm-tooltip-autocomplete')?.textContent.includes('return')");
  await press("f", 70, CTRL); await run("document.querySelector('.cm-content').focus()"); await sleep(100); await type(" re"); await until("a keyword", "document.querySelector('.cm-tooltip-autocomplete')");
  const open = "document.querySelectorAll('.cm-tooltip-autocomplete, .ed-find').length + left * 10", seen = [await run(open)];
  for (let i = 0; i < 3; i++) { await press("Escape", 27); await sleep(50); seen.push(await run(open)); }
  ok(seen.join() === "2,1,0,10", "each Esc closes one thing, then it is the page's " + seen);
  for (let i = 0; i < 3; i++) await press("Backspace", 8);
  await press("s", 83, CTRL);
  ok(await run("saved === 1 && typed > 3"), "Ctrl+S and typing are told");

  const mine = await text();
  ok(await run("ed.unsaved()"), "typing is unsaved");
  await run("window.before = typed; ed.setText(py.replace('FREE = 50', 'FREE = 60\\nMOST = 90').replace('4.5', '5.5'))");
  await type("!");
  ok(await run("ed.text().startsWith('# Shipping costs\\nweight re!\\nFREE = 60\\nMOST') && ed.text().includes('5.5') && typed === before + 1"), "a change on disk leaves the cursor where it is, and isn't the person's");
  for (let i = 0; i < 9; i++) await press("z", 90, CTRL);
  ok((await text()) === mine.replace("weight re\n", "").replace("FREE = 50", "FREE = 60\nMOST = 90").replace("4.5", "5.5"), "undo takes back what was typed, never the change on disk");

  await run("ed.show(200)"); await until("line 200", "document.querySelector('.ed-asked') && ed.top() > 1");
  const top = await run("ed.top()");
  ok(top > 150 && top < 200 && await run("ed.spot().start") < 5, "a line is shown without moving the cursor " + top);
  await run("window.disk = ed.text(); ed.saved(disk); ed.setText('# one\\r\\n# two\\r\\n' + disk)"); await sleep(100);
  ok(await run("ed.top()") === top + 2, "lines added above don't move what is in view");
  await run("ed.mark(new Map([[205, 'new']]))"); await until("the mark", "document.querySelector('.ed-mark.new')");
  await run("document.querySelector('.ed-mark.new').dispatchEvent(new MouseEvent('click', { bubbles: true, clientX: 3, clientY: document.querySelector('.ed-mark.new').getBoundingClientRect().y + 5 }))");
  ok(await run("marked") === 205, "a click on a mark tells its line");

  await run("window.y = document.querySelector('.cm-content').getBoundingClientRect().y"); await press("f", 70, CTRL);
  ok(await run("document.activeElement.ariaLabel === 'Find in this file' && y === document.querySelector('.cm-content').getBoundingClientRect().y"), "Ctrl+F opens the find line and moves nothing");
  await type("weight"); await until("what is found", count + " === '1 of 2'");
  await press("Enter", 13, 0, "\r"); ok(await run(count) === "2 of 2", "Enter goes to the next");
  await run("document.querySelectorAll('.ed-find input')[1].focus()"); await type("kg"); await press("Enter", 13, CTRL);
  ok(!(await text()).includes("weight") && (await text()).includes("5.5 + kg"), "Ctrl+Enter replaces all");
  await press("Escape", 27); ok(await run("!document.querySelector('.ed-find') && document.activeElement.className.includes('cm-content')"), "Esc closes it, back to the text");

  await run("ed.lock(true)"); const still = await text(); await type("nope"); await press("Enter", 13, 0, "\r");
  ok(await text() === still, "locked: nothing can be typed"); await run("ed.lock(false)");
  await press("a", 65, CTRL); ok(await run("ed.spot().text.length") === 2000, "a spot has at most 2,000 letters");
  await press("Home", 36, CTRL); await press("ArrowDown", 40, SHIFT);
  ok(await run("JSON.stringify(ed.spot())") === JSON.stringify({ start: 1, end: 1, text: "# one\n" }), "a whole line selected is that line");
  await run("ed.show(300)"); await sleep(100); const line2 = (await text()).slice(6); await type("Z");
  ok(await text() === "Z" + line2, "typing over a selection out of view changes only that"); await press("z", 90, CTRL);
  await press("Home", 36, CTRL); await press("ArrowDown", 40, SHIFT);
  await run("ed.saved(ed.text()); window.disk = ed.text(); ed.show(300)"); await sleep(100);
  await type("Z"); await run("ed.show(300)"); await sleep(100);
  const was = await run("ed.top()"), draft = await text();
  await run("open1('/p/b.json', '[1]')"); await run("open1('/p/shop.py', disk.replace('MOST = 90', 'MOST = 91'))"); await sleep(200);
  ok(was > 200 && await run("ed.top()") === was, "back in a file, it is at the same line");
  ok(await text() === draft && await run("ed.unsaved()"), "typing that wasn't saved is still there, untouched by what changed on disk");
  await press("z", 90, CTRL); ok(await run("!ed.unsaved()"), "its undo steps too");
  await type("Z"); await run("ed.setText('theirs\\n', true)"); ok(await text() === "theirs\n", "the disk's text can win"); await press("z", 90, CTRL);
  ok((await text()).includes("Z"), "undo brings the typing back"); await run("ed.setText('theirs\\n', true)");
  await press("End", 35); await cdp("Input.imeSetComposition", { text: "\u304b", selectionStart: 1, selectionEnd: 1 });
  await run("ed.setText('theirs too\\n')"); await cdp("Input.imeSetComposition", { text: "\u4eee\u540d", selectionStart: 2, selectionEnd: 2 });
  await cdp("Input.insertText", { text: "\u4eee\u540d" }); await until("the text after a composition", "ed.text().includes('too')");
  ok((await text()).split("\u4eee\u540d").length === 2 && !(await text()).includes("\u304b"), "letters being put together aren't torn apart");
  const big = await run("(() => { const t = performance.now(); open1('/p/big.py', 'value = 12345  # a line\\n'.repeat(43000)); ed.setText(ed.text().replace('12345', '1')); return performance.now() - t; })()");
  ok(big < 1500, `1 MB opens and changes in ${Math.round(big)} ms`);
  ok(!errors.length, "no error, and nothing that the page's policy blocks " + errors.join("\n"));
} catch (e) { failed = 1; console.log(e.message); }
const gone = new Promise((r) => chrome.on("exit", r));
void close();
await Promise.race([gone, sleep(5000).then(() => chrome.kill())]);
server.closeAllConnections(); server.close();
fs.rmSync(temp, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
process.exitCode = failed;
