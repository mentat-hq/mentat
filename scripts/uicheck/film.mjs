// Films one highlight of the release notes: mentat's real page and a scripted model, as DIR/TOPIC.mp4 and its last frame as DIR/TOPIC.jpg.
//   node scripts/uicheck/film.mjs TOPIC DIR
// films/TOPIC.mjs says what happens: `play(page)`, `before(page)` off camera, `longest` in seconds, and `name`, `files`, `turns`, `chats` and `env` where the shop's own don't do. scripts/release_page.py
// starts it for the notes with `top: yes`. Buttons are pressed by script: Chromium's own mouse lands beside them while it films.
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { end, hands, sleep, temp } from "./page_browser.mjs";
import { openShop } from "./shop.mjs";

const [topic, to] = process.argv.slice(2);

async function main() {
  const { play, before, longest = 12, ...shop } = await import(`./films/${topic}.mjs`), page = await openShop({ model: "scripted-example", ...shop }), { cdp } = page;
  await page.look("dark", "no-preference");
  await page.run('document.head.append(Object.assign(document.createElement("style"), { textContent: "#serverBtn { visibility: hidden }" }))'.replace("hidden", shop.real ? "visible" : "hidden"));  // nobody has that model
  await before?.(page);
  await page.rest();
  const folder = path.join(temp, "frames"), times = [], began = Date.now(), frame = (k) => path.join(folder, `${k}.jpg`);
  fs.mkdirSync(folder);
  let on = true, speed = "", rate = 1, clock = 0, last = began;
  // A wait for a real model plays n times as fast, and says so in the picture
  const fast = async (n) => {
    await page.run(`(() => { const b = document.querySelector("#filmFast") ?? Object.assign(document.createElement("div"), { id: "filmFast", popover: "manual" });
      b.style.cssText = "position:fixed;inset:auto 14px auto auto;top:14px;margin:0;padding:3px 10px;border:0;border-radius:99px;background:#d98324;color:#111;font:600 13px Inter,sans-serif";
      b.textContent = "${n}× speed"; document.body.append(b); ${n} > 1 ? b.showPopover() : b.hidePopover(); })()`);
    rate = n;
  };
  const camera = (async () => {
    while (on) {
      const now = Date.now(), at = (clock += (now - last) / 1000 / rate), { result } = await cdp("Page.captureScreenshot", { format: "jpeg", quality: 92, optimizeForSpeed: true });
      last = now;
      fs.writeFileSync(frame(times.length), Buffer.from(result.data, "base64"));
      times.push(at);
      if (!shop.real) speed ||= await page.run('(document.querySelector("#log").innerText.match(/\\b[\\d.]+ ?(s|ms|tok\\/s)\\b/) || [""])[0]');
    }
  })();
  const type = async (text, ms = 40) => { for (const c of text) { await cdp("Input.insertText", { text: c }); await sleep(ms); } };
  try { await sleep(500); await play({ ...page, ...hands(page), type, sleep, fast }); } finally { on = false; await camera; }
  if (speed && !shop.real) throw new Error(`"${speed}" shows, and the scripted model has no speed: hide it in shop.mjs`);
  if (times.at(-1) > longest) throw new Error(`${times.at(-1)} s long: at most ${longest}`);
  const list = path.join(folder, "list.txt"), ffmpeg = (...a) => execFileSync("ffmpeg", ["-v", "error", "-y", ...a]);
  fs.writeFileSync(list, times.map((t, k) => `file ${k}.jpg\nduration ${((times[k + 1] ?? t + 0.1) - t).toFixed(3)}\n`).join(""));
  fs.mkdirSync(to, { recursive: true });
  ffmpeg("-f", "concat", "-i", list, "-vf", "fps=25,scale=1600:-2:flags=lanczos:out_range=tv:out_color_matrix=bt709,format=yuv420p",
    "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",  // the frames' own full range plays darker than the still picture
    "-c:v", "libx264", "-preset", "slow", "-crf", "27", "-movflags", "+faststart", path.join(to, `${topic}.mp4`));
  ffmpeg("-i", frame(times.length - 1), "-vf", "scale=1600:-2", "-q:v", "5", path.join(to, `${topic}.jpg`));
  console.log(`${topic}: ${times.length} frames, ${times.at(-1).toFixed(1)} s, ${Math.round(fs.statSync(path.join(to, `${topic}.mp4`)).size / 1000)} KB`);
}

let failed = 0;
try { await main(); } catch (e) { failed = 1; console.error("FAIL " + e.message); } finally { await end(); }
process.exit(failed);
