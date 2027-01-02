// The terminal beside the chat (ui/src/app/Terminal.tsx), on mentat's own page with a real shell in the sandbox: its key, hiding
// and ending, pasting, programs that fill the screen, one command and its output, finding,
// a lot of output, a reload.
//   node scripts/uicheck/page_terminal.mjs [--shots DIR]
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { address, browser, end, fakeModel, hands, ok, sleep, start, temp, until } from "./page_browser.mjs";
import { anyPort, pageHome, python } from "./page_start.mjs";

const ROOT = path.join(path.dirname(new URL(import.meta.url).pathname), "..", ".."), shots = process.argv[process.argv.indexOf("--shots") + 1 || Infinity];
const home = path.join(temp, "home"), shop = path.join(home, "shop"), CTRL = 2;
let last = async () => {};

async function main() {
  fs.mkdirSync(shop, { recursive: true });
  fs.writeFileSync(path.join(home, ".bashrc"), "PS1='sam@laptop:\\w$ '\n");
  fs.writeFileSync(path.join(shop, "cart.py"), Array.from({ length: 200 }, (_, i) => `line${i + 1} = ${i}\n`).join(""));
  const git = (...a) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", ...a], { cwd: shop });
  git("init", "-q", "-b", "main"); git("add", "cart.py"); git("commit", "-qm", "start");
  // a server that is a folder, behind an ssh that wants the key: the shell has none
  const server = path.join(temp, "server"), own = { ...process.env, HOME: home };
  fs.mkdirSync(path.join(home, ".ssh")); fs.writeFileSync(path.join(home, ".ssh/id_test"), "k"); execFileSync("git", ["init", "-q", "--bare", path.join(server, "sam/shop.git")]);
  fs.writeFileSync(path.join(home, "myssh"), `#!/bin/sh\n[ -s "$HOME/.ssh/id_test" ] || exit 255\nfor last; do :; done\ncd '${server}' && eval "exec $last"\n`, { mode: 0o755 });
  fs.writeFileSync(path.join(home, ".gitconfig"), `[user]\n\tname = t\n\temail = t@t\n[core]\n\tsshCommand = ${path.join(home, "myssh")}\n`);
  execFileSync("git", ["remote", "add", "origin", "git@git.example.com:sam/shop.git"], { cwd: shop, env: own });
  const url = await fakeModel({ model: "fake:1b", turns: [], default: "Done." });
  const bin = path.join(temp, "bin"); fs.mkdirSync(bin); process.env.PATH = `${bin}${path.delimiter}${process.env.PATH}`;
  const env = pageHome(ROOT, home, shop, { orchestrator: false, workerWorktrees: false, autoChecks: false }, url), access = path.join(home, ".config/mentat/access.json");
  fs.writeFileSync(access, JSON.stringify({ ...JSON.parse(fs.readFileSync(access, "utf8")), sites: ["git.example.com/sam/shop"] }));
  const web = start(python(ROOT), anyPort(shop), { ...env, SHELL: "/bin/bash" });
  const b = await browser(), page = await b.open(await address(web)), { run, cdp } = page, { click, key, write, shows, gone } = hands(page);
  const size = (width, height = 800) => cdp("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  const shot = async (name) => { if (shots) { fs.mkdirSync(shots, { recursive: true }); fs.writeFileSync(path.join(shots, name + ".png"), Buffer.from((await cdp("Page.captureScreenshot")).result.data, "base64")); } };
  last = () => shot("failed");
  const at = (sel) => until(`the keyboard in ${sel}`, () => run(`Boolean(document.activeElement?.closest(${JSON.stringify(sel)}))`));
  const box = (sel) => run(`(({ left, top, width, height }) => ({ left, top, width, height }))(document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect())`);
  const lines = () => run(`[...document.querySelectorAll("#term .xterm-rows > div")].map((d) => d.textContent.replace(/\\u00a0/g, " ").trimEnd())`);
  const has = (what, ms) => until(what, async () => (await lines()).some((l) => (typeof what === "string" ? l === what : what.test(l))), ms);
  const turn = async () => { for (const type of ["keyDown", "keyUp"]) await cdp("Input.dispatchKeyEvent", { type, key: "Dead", code: "Backquote", modifiers: CTRL, windowsVirtualKeyCode: 192 }); };
  const says = async (command, what, ms) => { await write(command); await key("Enter"); await has(what, ms); };
  const paste = (text) => run(`(() => { const d = new DataTransfer(); d.setData("text/plain", ${JSON.stringify(text)}); document.activeElement.dispatchEvent(new ClipboardEvent("paste", { clipboardData: d, bubbles: true, cancelable: true })); })()`);
  const dot = () => run(`Boolean(document.querySelector("#left .calm"))`);
  await size(1440);

  await at("#input"); await turn(); await at("#term"); await has(/^sam@laptop:~\/shop\$/);
  ok(await dot() && (await box("#term")).height === 800, "Ctrl+` opens the shell in the project, as all of the column, with the keyboard in it");
  await says("echo $((6*7)); pwd; ls ~/.ssh 2>&1 | wc -l", "42");
  await key("p", CTRL); await key("Escape"); await sleep(150);
  ok(!(await run(`document.querySelector("#dialogs .dl-over") !== null`)) && await run(`Boolean(document.activeElement?.closest("#term"))`), "Ctrl+P and Escape are the shell's");
  await key("c", CTRL);
  await turn(); await at("#input"); await gone("#term"); ok(await dot(), "the key again hides it, and the dot beside its row says that it goes on");
  await key("p", CTRL); await shows("#dialogs", "cart.py"); await key("Enter"); await until("the file", () => run(`Boolean(document.querySelector("#fileView .cm-content"))`));
  const was = [await box("#fileView .cm-line"), await box(".composer-wrap")];
  await turn(); await at("#term"); await has("42"); await shot("file");
  ok(JSON.stringify([await box("#fileView .cm-line"), await box(".composer-wrap")]) === JSON.stringify(was) && (await box("#term")).height === 336, "under a file it comes back as it was, and nothing else moves");
  await key("F6"); await at("#left"); await key("F6"); await at("#input"); await key("F6"); await at("#fileView"); await key("F6"); await at("#term"); ok(true, "F6 goes there too");

  // ---- pasting ----
  await says("clear; bind -v | grep bracketed", /bracketed-paste on/);
  await paste("echo pa$((1+1))ste\necho pa$((1+2))ste\n"); await has(/echo pa\$\(\(1\+2\)\)ste/); await sleep(400);
  ok(!(await lines()).some((l) => /^pa\dste/.test(l)), "two pasted lines wait for Enter");
  await key("Enter"); await has("pa3ste");
  await paste("echo e$((1+1))nd\u001b[201~\n"); await sleep(400);
  ok(!(await lines()).some((l) => /^e2nd/.test(l)), "a sign in the pasted text that ends pasting early is taken out"); await key("c", CTRL);
  await says("PS1='$ ' ENV= sh", /^\$$/);
  await paste("echo a$((1+1))a\necho b$((1+1))b\n"); await shows("#dialogs", "Paste 2 lines?"); await key("Escape"); await gone("#dialogs .dl-over"); await at("#term"); await sleep(300);
  ok(!(await lines()).some((l) => /a2a$/.test(l)), "where the shell would run them at once it asks first, and no is no");
  await paste("echo a$((1+1))a\necho b$((1+1))b\n"); await shows("#dialogs", "Paste 2 lines?"); await sleep(700); await key("Enter", CTRL); await has(/b2b$/); await says("exit", /^sam@/);

  // ---- programs that fill the screen, and what a program may not do ----
  await says("vi -u NONE cart.py", /^line1 = 0/); await key("Escape"); await write(":set nu"); await key("Enter"); await has(/^\s+1 line1 = 0/); await size(1600); await has(/^\s+1 line1 = 0/); await write(":q!"); await key("Enter"); await has(/^sam@/);
  await size(1440);
  await says("printf '\\033]8;;https://a.example/\\033\\\\here\\033]8;;\\033\\\\ \\033]0;evil\\007\\033]11;#ff0000\\007 https://b.example/x.'; echo", /here/);
  ok(!(await run("document.title")).includes("evil"), "a program names no window");
  await run("window.clip = ''; for (const n of ['writeText', 'write', 'readText', 'read']) navigator.clipboard[n] = () => { window.clip += n; return Promise.resolve(''); }; window.Notification = class { constructor() { window.clip += 'note'; } }; window.open = () => { window.clip += 'open'; }");
  await says("clear; printf '\\005\\033]2;evil\\a\\033[21t\\033[20t\\033]52;c;ZXZpbA==\\a\\033]52;c;?\\a\\033]9;evil\\a\\033]777;notify;evil;evil\\a\\033]7;file:///evil\\a\\033]1337;File=evil\\a\\033P+q6576696c\\033\\\\\\033P$qevil\\033\\\\'; sleep 0.5; echo; echo fin", "fin"); await sleep(600);
  ok(!(await run("window.clip")) && !(await lines()).slice((await lines()).indexOf("fin") + 1).some((l) => /evil|ZXZ/.test(l)) && !(await run(`document.querySelector("#term .tm-head").textContent`)).includes("evil"), "nor reaches the clipboard, a notice, the folder's name or the shell's own line"); await key("c", CTRL);
  await says("clear", /^sam@/); await says("printf '\\033]8;;https://a.example/\\033\\\\here\\033]8;;\\033\\\\ https://b.example/x.'; echo", /here/);
  await run("window.went = []; window.mentatLink = (u) => went.push(u)");
  const word = async (text, by) => { const r = await run(`(() => { const row = [...document.querySelectorAll("#term .xterm-rows > div")].find((d) => d.textContent.startsWith("here")), r = row.getBoundingClientRect(), w = document.querySelector("#term .xterm-screen").getBoundingClientRect().width; return { x: r.left, y: r.top + r.height / 2, w }; })()`), n = (await lines()).find((l) => l.startsWith("here")).indexOf(text) + by; return { x: r.x + n * 7.53, y: r.y }; };
  for (const [text, by, modifiers] of [["here", 1.5, CTRL], ["https", 4.5, 0], ["https", 4.5, CTRL]]) { const p = await word(text, by); await cdp("Input.dispatchMouseEvent", { type: "mouseMoved", ...p }); if (text === "https") await until("the address under the mouse", () => run(`Boolean(document.querySelector("#term .xterm-cursor-pointer"))`)); for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", { type, ...p, modifiers, button: "left", clickCount: 1 }); await sleep(200); }
  ok(JSON.stringify(await run("went")) === '["https://b.example/x"]', "with Ctrl an address that can be read opens, one behind other words never"); await shows("#term", "Ctrl+click opens the address.");

  // ---- one command: its line, its output, the next one ----
  await run("window.clip = ''; navigator.clipboard.writeText = (t) => { window.clip = t; return Promise.resolve(); }");
  const clip = (what) => until(`${JSON.stringify(what)} copied`, async () => (await run("window.clip")) === what);
  const arrow = (up, modifiers = CTRL) => key(up ? "ArrowUp" : "ArrowDown", modifiers), copy = () => key("C", CTRL + 8);
  const mark = () => run(`(() => { const e = document.querySelector("#term .tm-run"), s = document.querySelector("#term .xterm-screen").getBoundingClientRect(), r = e?.getBoundingClientRect(), h = s.height / document.querySelectorAll("#term .xterm-rows > div").length; return r ? [Math.round((r.top - s.top) / h), Math.round(r.height / h)] : null; })()`);
  const marks = (what) => until(`the line at ${JSON.stringify(what)}`, async () => JSON.stringify(await mark()) === JSON.stringify(what));
  const mouse = async (row) => { const r = await run(`(({ left, top, height }) => ({ left, top, h: height / document.querySelectorAll("#term .xterm-rows > div").length }))(document.querySelector("#term .xterm-screen").getBoundingClientRect())`); await cdp("Input.dispatchMouseEvent", { type: "mouseMoved", x: r.left + 200, y: r.top + (row + 0.5) * r.h }); };
  const wide = "w".repeat(150);
  await says("clear", /^sam@/); await sleep(200);
  await says("printf 'one\\n  two  \\n\\n'", "one"); await says(`echo ${wide}`, /^w+$/); await says("cd .", /cd \.$/); await says("printf 'a\\033[8mhid\\033[0mb \\342\\200\\256c 漢字 no-end'", /no-end/); await sleep(300);
  const all = await lines(), row = (what) => all.findIndex((l) => l.includes(what)), nr = [row("printf 'one"), row("echo www"), row("cd ."), row("printf 'a")];
  await mouse(nr[0] + 1); await sleep(100); ok(!(await mark()), "the mouse passing by shows nothing"); await marks([nr[0], 4]); await shot("command");
  const button = await box("#term .tm-copy button"), on = (type, dy, buttons = 0) => cdp("Input.dispatchMouseEvent", { type, x: button.left + 11, y: button.top + dy, buttons, ...(type === "mouseMoved" ? {} : { button: "left", clickCount: 1 }) });
  await on("mouseMoved", 1); await sleep(400); await on("mousePressed", 2, 1); await on("mouseMoved", 4, 1); await sleep(50); await on("mouseReleased", 4); await clip("one\n  two"); ok(true, "a press on the button counts though the hand shakes"); await mouse(nr[0] + 1); await sleep(1300);
  await run("window.clip = 'mine'"); await copy(); await sleep(200); ok(await run("window.clip") === "mine", "the copy key takes nothing that only the mouse rests on");
  await click("#term button", "Copy output"); await clip("one\n  two"); await shows("#term", ""); await until("the tick", () => run(`Boolean(document.querySelector('#term [aria-label="Copied"]'))`)); await at("#term"); ok(true, "the mouse resting on a command shows how far it goes, and a button copies its output");
  await mouse(nr[2]); await sleep(500); ok(!(await mark()), "a command without output has no button"); await mouse(row("sam@") + 25);
  await arrow(true); await marks([nr[3], 2]); await copy(); await clip("ab c 漢字 no-end"); ok(true, "Ctrl+Up goes to the last command, and the copy key takes what can be read of its output");
  await arrow(true); await marks([nr[2], 1]); await arrow(true); await marks([nr[1], nr[2] - nr[1]]); await copy(); await clip(wide); ok(true, "one over several rows is copied as one line");
  await arrow(true); await arrow(true); await arrow(true); await marks([nr[0], 4]); await shot("jump"); await key("Escape"); await marks(null); ok(true, "at the oldest it stays, and Escape takes the line away");
  await arrow(true); await marks([nr[3], 2]); await arrow(false); await marks(null); await arrow(true); await write("#"); await marks(null); await key("c", CTRL); ok(true, "after the newest, and with typing, the line goes");
  await says("seq 1 300", "300"); await arrow(true); await until("its first line at the top", async () => (await lines())[0].endsWith("seq 1 300")); await copy(); await clip(Array.from({ length: 300 }, (_, i) => i + 1).join("\n")); await arrow(false); await has("300"); ok(true, "one longer than the screen is gone to and copied whole");
  const twice = async () => { await arrow(true); await arrow(true); await copy(); await clip("q".repeat(100)); await key("Escape"); await run("window.clip = ''"); };
  await says("clear", /^sam@/); await sleep(200); await says("printf '%s' " + "q".repeat(100), /^q+sam@/); await says("echo x", "x"); await twice(); await size(900); await sleep(400); await twice(); await size(1600); await sleep(400); await twice(); await size(1440); await sleep(300); ok(true, "a last line without an end is whole at another width");
  await says("clear", /^sam@/); await sleep(200); await size(900); await sleep(400); await says("printf '%s' " + "q".repeat(100), /^q+sam@/); await size(1600); await sleep(400); await arrow(true); await copy(); await clip("q".repeat(100)); await key("Escape"); await size(1440); await sleep(300); ok(true, "also while the prompt still stands behind it and there is more room");
  await says("clear", /^sam@/); await sleep(200); await says("echo begin; printf '\\033]133;A\\a$ made\\n\\033]133;C\\ainner\\n'; echo rest", "rest"); await says("echo later", "later"); await arrow(true); await copy(); await clip("later"); await arrow(true); await copy(); await clip("inner\nrest"); await arrow(true); await copy(); await clip("begin"); await key("Escape"); ok(true, "marks in the output take nothing of the next command");
  await says("PS1='$ ' ENV= sh", /^\$$/); await says("cat -v", /cat -v$/); await sleep(200); await arrow(true); await sleep(200); ok(Boolean(await mark()), "in a program without marks of its own it still finds the shell's"); await key("Escape"); await key("c", CTRL); await says("exit", /^sam@/);
  await says("vi -u NONE cart.py", /^line1 = 0/); await arrow(true); await mouse(3); await sleep(500); ok(!(await mark()), "not in a program that fills the screen"); await key("Escape"); await write(":q!"); await key("Enter"); await has(/^sam@/);

  // ---- finding ----
  const count = (what) => until(`"${what}" beside the field`, () => run(`document.querySelector("#term .fv-find span")?.textContent === ${JSON.stringify(what)}`));
  await says("clear; seq -f n%g 1 120; echo last", "last");
  await key("f", CTRL + 8); await at("#term .fv-find"); await write("n11"); await count("11 of 11"); await shot("find");
  const faint = () => run(`(() => { const rows = [...document.querySelectorAll("#term .xterm-rows > div")].filter((r) => r.textContent.trim()); return rows.every((r) => r.classList.contains("tm-faint") !== r.textContent.includes("n11")); })()`);
  await until("the lines without it to go faint", faint);
  await until("the rest of mentat to go faint", () => run(`getComputedStyle(document.querySelector("#left")).opacity === "0.55"`));
  ok(await run(`document.querySelector("#term .fv-find").getBoundingClientRect().bottom <= document.querySelector("#term .tm-body").getBoundingClientRect().top`), "the find line covers no output, and the rest of mentat is faint");
  await key("Enter"); await count("10 of 11"); await key("Enter", 8); await count("11 of 11"); ok(true, "the find line starts at the newest place, Enter goes to older ones");
  for (let i = 0; i < 10; i++) await key("Enter"); await count("1 of 11"); await has("n11"); ok(true, "a place out of view comes into view");
  await run(`document.querySelector("#term .fv-find input").select()`); await paste("n12"); await sleep(200); ok(!(await lines()).some((l) => /\$ n12/.test(l)), "what is pasted there doesn't go to the shell");
  await write("nothing"); await count("none"); ok(!(await run(`document.querySelector("#term .tm-faint")`)), "nothing found: no line is faint"); await key("Escape"); await gone("#term .fv-find"); await at("#term");
  ok(await run(`getComputedStyle(document.querySelector("#left")).opacity === "1" && !document.querySelector("#term .tm-faint")`), "Escape brings everything back"); await says("echo $((40+3))", "43"); ok(true, "Escape gives the keyboard back to the shell");
  await click("#term button", "Find"); await at("#term .fv-find"); await write("last"); await until("a place", () => run(`/ of /.test(document.querySelector("#term .fv-find span").textContent)`)); await key("Escape"); await copy(); await clip("last"); ok(true, "what was found can be copied");

  // ---- what could come next ----
  {
  const next = () => run(`[...document.querySelectorAll("#term .tm-next > div")].map((d) => d.firstElementChild.textContent)`), lit = () => run(`document.querySelector('#term .tm-next [aria-selected="true"] span')?.textContent ?? ""`);
  const listed = (what) => until(`${what} in the list`, async () => (await next()).includes(what)), line = async () => (await lines()).filter(Boolean).pop(), stands = (what) => until(`the line ${what}`, async () => (await line() + " ").endsWith(`$ ${what} `.replace("$  ", "$ ")));
  git("branch", "voucher"); await says("clear", /^sam@/); await sleep(200);
  await write("git ch"); await listed("checkout"); await shot("next"); ok((await next()).every((n) => n.startsWith("ch")) && await lit() === "checkout", "while a command is typed a list shows what could come next");
  const left = (await box("#term .tm-next")).left; await write("er"); await until("fewer", async () => (await next()).length === 1); ok((await box("#term .tm-next")).left === left, "it stays where it is with each letter"); await key("Tab"); await stands("git cherry-pick"); await at("#term"); ok(true, "Tab writes the rest");
  await key("c", CTRL); await stands(""); await write("git switch "); await listed("voucher"); await key("ArrowDown"); await until("the second one", async () => await lit() !== (await next())[0]); await key("ArrowUp"); await key("Escape"); await until("no list", async () => !(await next()).length); await key("Tab"); await sleep(200); ok((await line()).includes("git switch"), "Down and Up go through it, after Escape Tab is the shell's");
  await key("c", CTRL); await stands(""); await write("git checkout vou"); await listed("voucher"); await run(`document.querySelector("#term .tm-next > div").click()`); await stands("git checkout voucher"); await key("Enter"); await has(/^Switched to branch/); ok(true, "a click takes one too, and Enter runs what stands there");
  // The same keys with and without it: what reaches the shell may differ in nothing but a Tab on a list.
  const config = path.join(home, ".config/mentat/settings.json"), before = fs.existsSync(config) ? JSON.parse(fs.readFileSync(config, "utf8")) : {};
  await run(`(() => { const real = window.fetch; window.typed = ""; window.fetch = (u, o) => { try { const m = JSON.parse(o.body); if (m.type === "term_keys") window.typed += m.text; } catch { /* not ours */ } return real(u, o); }; })()`);
  const lot = async () => {
    await run("window.typed = ''"); let seen = 0; const look = async () => { seen += (await next()).length; };
    for (const text of ["git status", "git commit --amend --no-edit", "git log --oneline | head -3", "echo 'git ch", "ls -la src", "npm run build && git ch", "cat <<x"]) { await write(text); await sleep(60); await look(); await key("c", CTRL); await sleep(60); }
    await write("git ch"); await sleep(60); await look(); await write("x"); await key("Backspace"); await key("Enter"); await sleep(100);
    await key("r", CTRL); await write("git st"); await sleep(100); if ((await next()).length) throw new Error("a list in the search through the history"); await key("g", CTRL); await sleep(60);
    await key("ArrowUp"); await write(" ch"); await sleep(100); if ((await next()).length) throw new Error("a list on a line from the history"); await key("c", CTRL); await sleep(60);
    await write("git commit \\"); await key("Enter"); await write("git ch"); await sleep(100); if ((await next()).length) throw new Error("a list on a second line"); await key("c", CTRL); await sleep(60);
    await write("read -s x"); await key("Enter"); await sleep(100); await write("git ch"); await sleep(100); if ((await next()).length) throw new Error("a list while typing is hidden"); await key("Enter"); await sleep(60);
    await write("python3 -q"); await key("Enter"); await has(/^>>>/); await write("git ch"); await sleep(100); if ((await next()).length) throw new Error("a list in a program"); await key("c", CTRL); await key("d", CTRL); await sleep(200);
    await paste("git ch"); await sleep(100); await key("c", CTRL); await sleep(100);
    return [await run("window.typed"), seen];
  };
  const [on, some] = await lot(); fs.mkdirSync(path.dirname(config), { recursive: true }); fs.writeFileSync(config, JSON.stringify({ ...before, suggest: false })); const [off, none] = await lot(); fs.writeFileSync(config, JSON.stringify(before));
  ok(on === off && some > 0 && !none, `the shell gets the same keys with and without it (${on.length})`);
  let wrong = 0; for (let i = 0; i < 12; i++) { await key("c", CTRL); await stands(""); await write("git ch"); if (i % 3) await sleep(i * 6); await write("e"); await key("Tab"); await sleep(250); if (!/\$ git che(ckout)?$/.test(await line())) wrong++; }
  ok(!wrong, "a Tab right after a letter never writes a wrong word"); await key("c", CTRL); await stands("");

  }
  // ---- much output, and a reload ----
  const from = Date.now(); await says(`clear; yes ${"x".repeat(79)} | head -100000; echo THE" "END`, "THE END", 30000); const took = Date.now() - from;
  ok(took < 15000, `8 MB of output are drawn in ${took} ms`);
  await says("echo be''fore", "before"); await run("window.old = 1"); await page.reload(); await has("before");
  ok(await run("!window.old"), "a reload finds the shell with its last output"); await until("the file again", () => run(`Boolean(document.querySelector("#fileView .cm-content"))`)); await click("#term", ""); await at("#term");
  await says("echo $((40+4))", "44");

  await click("#left button", "Overview"); await gone("#term"); ok(await dot(), "the Overview takes its place, and the shell goes on"); await turn(); await has("44"); await at("#term");
  await run(`window.dispatchEvent(new MessageEvent("message", { data: { type: "insert_input", text: "x" } }))`); await at("#term"); ok(true, "a text for the message box takes no keys away");
  await turn(); await key("p", CTRL); await shows("#dialogs", "cart.py"); await key("Enter"); await until("the file", () => run(`Boolean(document.querySelector("#fileView .cm-content"))`)); await turn(); await at("#term");

  // ---- the push button ----
  const foot = (what) => until(what, () => run(`document.querySelector("#term .fv-foot")?.textContent.includes(${JSON.stringify(what)})`)), sent = () => execFileSync("git", ["--git-dir", path.join(server, "sam/shop.git"), "branch", "--list"]).toString().trim();
  const here = await box(`#term .fv-btn[aria-label="Find (Ctrl+Shift+F)"]`);
  await says("clear; git switch -q -c gift; git commit -qm gift --allow-empty; git push git@git.example.com:sam/shop.git gift; echo no$((1+1))", "no2"); ok(!sent(), "the shell itself has no sign-in");
  await write("clear; git push origin gift"); await key("Enter"); await shows("#dialogs", "Push 2 commits to git.example.com/sam/shop, as the new branch gift?"); await sleep(700); await shot("typed-push"); await key("Escape"); await gone("#dialogs .dl-over"); await has("mentat: not pushed"); await at("#term"); ok(!sent(), "a typed push asks too, and hears the no");
  await click("#term button", "Push commits"); await shows("#dialogs", "Push 2 commits to git.example.com/sam/shop, as the new branch gift?"); await key("Enter"); await sleep(200);
  ok(!sent() && await run(`document.querySelector("#dialogs .dl-over") !== null`), "the button asks, and an Enter right after the click is no yes"); await key("Escape"); await gone("#dialogs .dl-over"); await at("#term"); await sleep(300); ok(!sent(), "no is no");
  await click("#term button", "Push commits"); await shows("#dialogs", "Push 2 commits"); await sleep(700); await key("Enter"); await foot("Pushed to git.example.com/sam/shop, branch gift."); await at("#term"); await shot("pushed");
  ok(sent() === "gift" && JSON.stringify(await box(`#term .fv-btn[aria-label="Find (Ctrl+Shift+F)"]`)) === JSON.stringify(here), "a yes sends it, and nothing moves");
  await click("#term button", "Push commits"); await foot("already has every commit"); ok(true, "with nothing new it says so and doesn't ask");
  await write("clear; git commit -qm more --allow-empty; git push"); await key("Enter"); await shows("#dialogs", "Push 1 commit to git.example.com/sam/shop, branch gift?"); await sleep(700); await key("Enter"); await has("mentat: Pushed to git.example.com/sam/shop, branch gift."); await at("#term"); await shot("typed-pushed");
  execFileSync("git", ["--git-dir", path.join(server, "sam/shop.git"), "branch", "next", "gift"]); await says("clear; git pull; git fetch; git branch -r; echo do$((1+1))", "do2"); ok((await lines()).some((l) => l.trim() === "origin/next"), "a typed push goes out, and a fetch brings what is new");

  // ---- a gh command that changes GitHub, with a made-up gh ----
  {
  const bin = path.join(temp, "bin"), ran = path.join(temp, "gh-ran"), about = { number: 12, title: "Vouchers at the checkout", state: "OPEN", url: "https://git.example.com/sam/shop/pull/12", headRefName: "voucher", headRefOid: "4e5fd94" + "0".repeat(33), baseRefName: "main", isCrossRepository: false, commits: [{}, {}], statusCheckRollup: ["a", "b", "c"].map((name) => ({ name, conclusion: "SUCCESS" })) };
  fs.writeFileSync(path.join(bin, "gh"), `#!/bin/sh\ncase "$*" in *" view "*) cat ${temp}/about ;; *) printf '%s\\n' "$*" >> ${ran}; echo sent ;; esac\n`, { mode: 0o755 }); fs.writeFileSync(path.join(temp, "about"), JSON.stringify(about));
  const went = () => (fs.existsSync(ran) ? fs.readFileSync(ran, "utf8") : ""), card = async (command, says, name) => {
    await write("clear; " + command); await key("Enter"); await shows("#dialogs", says); await sleep(50);
    if (name) for (const value of ["light", "dark"]) { await cdp("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value }] }); await sleep(250); await shot(`gh-${name}-${value}`); }
  }, no = async () => { await key("Escape"); await gone("#dialogs .dl-over"); await has("mentat: nothing sent"); await at("#term"); }, yes = () => run(`(({ disabled }) => !disabled)(document.querySelector("#dialogs .yn.yes"))`);
  const P = "git.example.com/sam/shop";
  await card("gh pr create -d -B main -t 'Vouchers at the checkout' -b $'A voucher takes a fixed amount off the order.\\n\\n- one voucher per order\\n\\nCloses #9' -l checkout -a alex -r kim", `Open a draft pull request in ${P}, from gift into main?`, "create"); await no();
  await card("gh pr merge 12 -sd", `Squash and merge pull request 12 into main in ${P}, and delete its branch voucher?`, "merge"); await shows("#dialogs", "3 of 3 checks passed"); await sleep(700); await key("Enter"); await sleep(100); ok(!went(), "a merge takes Ctrl+Enter, Enter alone is no yes"); await no();
  await card("gh pr edit 12 -t 'Vouchers, never below 0' --add-label bug --remove-label idea --add-reviewer kim", `Change pull request 12 in ${P}?`, "edit"); await no(); ok(!went(), "no is no, and nothing goes out");
  await card("gh pr comment 12 -b \"$(seq -f 'line %g of a long text' 1 40)\"", `Comment on pull request 12 in ${P}?`, "long");
  const whole = await box("#dialogs .dl-box"), first = await box("#dialogs .yn.yes"); await sleep(700); await key("Enter"); await sleep(100); ok(!(await yes()) && !went(), "with more pages there is no yes yet");
  await key("PageDown"); await shows("#dialogs", "2 of 3"); ok(!(await yes()), "nor on the second"); await key("ArrowDown"); await shows("#dialogs", "3 of 3"); await key("Enter"); await sleep(100); ok(await yes() && !went(), "the last page has it, but an Enter right after it came counts for nothing"); await shot("gh-long-end");
  ok(JSON.stringify([await box("#dialogs .dl-box"), await box("#dialogs .yn.yes")]) === JSON.stringify([whole, first]), "no page moves the box or its buttons");
  const seen = await run(`(() => { const o = document.querySelector("#dialogs .gh-text > div").getBoundingClientRect(), n = document.querySelector("#dialogs .gh-text > div > div"), at = (w) => { const r = document.createRange(), i = n.textContent.indexOf(w); r.setStart(n.firstChild, i); r.setEnd(n.firstChild, i + w.length); return r.getBoundingClientRect().top - o.top; }; return [at("line 37 "), at("line 40 "), o.height]; })()`); ok(Math.abs(seen[0]) < 6 && seen[1] < seen[2], "each page starts where the one before ended");
  await sleep(700); await key("Enter"); await gone("#dialogs .dl-over"); await has("sent"); await at("#term"); ok(went().startsWith("pr comment 12 --body=line 1 of a long text\n") && went().endsWith(`line 40 of a long text -R ${P}\n`), "the yes sends exactly that text");
  await size(500, 420); await card("gh pr comment 12 -b \"$(seq -f 'line %g' 1 40)\"", "Comment on pull request 12"); const low = await box("#dialogs .dl-box"); await shot("gh-small"); ok(low.top + low.height <= 420, "in a small window all of it still fits"); await key("PageDown"); await key("PageDown"); await shows("#dialogs", "3 of 4"); await size(1440); await shows("#dialogs", "1 of 3"); ok(!(await yes()), "another size starts at the first page again"); await no();
  }
  // ---- narrow, and the end ----
  await size(500); await until("no file beside it", () => run(`!document.querySelector("#fileView .fv-body")?.checkVisibility()`)); ok((await box("#term")).height === 800, "without room for both it is alone"); await size(1440);
  await says("sleep 4242 &", /^\[1\]/); await click("#term button", "End shell"); await shows("#dialogs", "sleep still runs in the terminal."); await shot("end"); await key("Escape"); await gone("#dialogs .dl-over"); await at("#term"); await says("echo $((40+5))", "45");
  await click("#term button", "End shell"); await shows("#dialogs", "sleep still runs"); await sleep(700); await key("Enter", CTRL); await gone("#term"); ok(!(await dot()), "the x asks when something runs, and ends it");
  await turn(); await has(/^sam@/); await at("#term"); await write("exit"); await key("Enter"); await gone("#term"); ok(!(await dot()) && await run(`Boolean(document.querySelector("#fileView .cm-content"))`), "exit closes it, the file stays");
  ok(!b.errors.length, "no script errors" + (b.errors.length ? ": " + b.errors[0] : ""));
}
try { await main(); } catch (e) { console.error("FAILED: " + (e?.stack || e)); await last().catch(() => {}); process.exitCode = 1; } finally { await end(); }
process.exit();
