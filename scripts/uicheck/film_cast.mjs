// Draws a recorded terminal (film_jmp.py) as DIR/NAME.mp4, with xterm.js from the folder XTERM.
//   XTERM=FOLDER/node_modules/@xterm/xterm node scripts/uicheck/film_cast.mjs DIR/NAME.cast.json
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { browser, end, temp } from "./page_browser.mjs";

const FPS = 12.5, cast = process.argv[2], { cols, rows, cast: said } = JSON.parse(fs.readFileSync(cast, "utf8")), lib = process.env.XTERM;
const page = path.join(temp, "term.html"), read = (f) => fs.readFileSync(path.join(lib, f), "utf8");
fs.writeFileSync(page, `<!doctype html><meta charset="utf-8"><style>${read("css/xterm.css")}
  body { margin: 0; background: #1b1d1e; height: 675px; display: grid; grid-template-rows: 34px 1fr; overflow: hidden }
  header { background: #232627; color: #a5a7a8; font: 500 13px/34px Inter, sans-serif; text-align: center } #t { padding: 10px 0 0 18px } .xterm-viewport { overflow: hidden !important }</style>
  <header>Terminal</header><div id="t"></div><script>${read("lib/xterm.js")}</script><script>
  const t = window.t = new Terminal({ cols: ${cols}, rows: ${rows}, fontFamily: "JetBrains Mono", fontSize: 14, lineHeight: 1, scrollback: 0, cursorBlink: false,
    theme: { background: "#1b1d1e", foreground: "#dcdcdc", green: "#4fb286", brightGreen: "#4fb286", blue: "#5b9cf5", brightBlue: "#5b9cf5", yellow: "#e08a2c", brightBlack: "#8b8f92" } });
  t.open(document.getElementById("t")); t.focus();</script>`);

let failed = 0;
try {
  const { cdp, run } = await (await browser()).open("file://" + page), frames = path.join(temp, "frames");
  fs.mkdirSync(frames);
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1200, height: 675, deviceScaleFactor: 2, mobile: false });
  await run("document.fonts.load('14px \"JetBrains Mono\"')");
  let next = 0, shown = "";
  const count = Math.ceil((said.at(-1)[0] + 5) * FPS);
  for (let k = 0; k < count; k++) {
    let text = "";
    while (next < said.length && said[next][0] <= k / FPS) text += said[next++][1];
    if (text || !shown) {
      await run(`new Promise((r) => t.write(${JSON.stringify(text)}, () => requestAnimationFrame(() => requestAnimationFrame(r))))`);
      shown = (await cdp("Page.captureScreenshot", { format: "png" })).result.data;
    }
    fs.writeFileSync(path.join(frames, `${k}.png`), Buffer.from(shown, "base64"));
  }
  const to = cast.replace(/\.cast\.json$/, "");
  execFileSync("ffmpeg", ["-v", "error", "-y", "-framerate", String(FPS), "-i", path.join(frames, "%d.png"), "-vf", "scale=1600:-2:flags=lanczos:out_range=tv:out_color_matrix=bt709,format=yuv420p",
    "-c:v", "libx264", "-crf", "24", "-movflags", "+faststart", to + ".mp4"]);
  fs.copyFileSync(path.join(frames, `${count - 1}.png`), to + ".png");
  console.log(`${count} frames, ${count / FPS} s`);
} catch (e) { failed = 1; console.error("FAIL " + e.message); } finally { await end(); }
process.exit(failed);
