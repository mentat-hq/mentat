// Compiles the panel's Solid views (TSX) into the readable files that mentat's page loads, both committed:
//   src/panel/*.tsx -> src/mentat/page/media/views.js  (the chat, Overview and Settings)
//   src/app/*.tsx   -> src/mentat/page/app.js          (what is around them: projects, files, menus, dialogs)
//   src/chart/page.ts     -> src/mentat/erg/page.js                  (the page that `mentat chart` opens, without Solid)
// Each file x.tsx there becomes window.mentatViews.x, so adding a view needs no list. Shared parts go in src/shared/.
//   src/editor/editor.ts  -> src/mentat/page/editor.min.js           (the code editor of mentat's page, packed)
//   src/term/term.ts      -> src/mentat/page/term.min.js             (the terminal's screen, packed)
//   npm ci --ignore-scripts --prefix ui     once
//   node ui/build.mjs                       after every change in ui/src
//   node ui/build.mjs --watch               the same again after every save
//   npm run check --prefix ui               CI: the types (tsc), then --check: the committed files are what their
//                                           source gives, and no source escapes the types
//   node ui/build.mjs --dev DIR             Solid's development build of both, as DIR/views.js and DIR/app.js, for the headless
//                                           tests: it warns when a value would never update
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { transform } from "@solidjs/compiler";
import { build } from "esbuild";

const UI = path.dirname(fileURLToPath(import.meta.url));
const PAGE = path.join(UI, "..", "src", "mentat", "page");
const PAGES = { panel: path.join(PAGE, "media", "views.js"), app: path.join(PAGE, "app.js") };
const CHART = path.join(UI, "..", "src", "mentat", "erg", "page.js");
const at = process.argv.indexOf("--dev"), dev = at > 0 ? process.argv[at + 1] : "", check = process.argv.includes("--check");

const jsx = { name: "solid-tsx", setup(b) {
  // delegateEvents off: a handler sits on its own element, as in the old code, so an old listener above can't lose it.
  b.onLoad({ filter: /\.tsx$/ }, (a) => ({ loader: "ts",
    contents: transform(fs.readFileSync(a.path, "utf8"), { filename: path.basename(a.path), delegateEvents: false }).code }));
} };

const mit = fs.readFileSync(path.join(UI, "node_modules/solid-js/LICENSE"), "utf8").trim();
const signals = /^Copyright.*$/m.exec(fs.readFileSync(path.join(UI, "node_modules/@solidjs/signals/LICENSE"), "utf8"))[0];
const licence = `/* Built by ui/build.mjs from ui/src: change the source, not this file.
   Contains solid-js, @solidjs/web and @solidjs/signals (${signals}).
${mit.replace(/^(?=.)/gm, "   ")} */`;

// What tsc allows but the types must not lose. "as" is for host.ts alone, where the messages come in.
function escapes() {
  const src = path.join(UI, "src"), bad = [];
  for (const f of fs.readdirSync(src, { recursive: true }).filter((n) => /\.tsx?$/.test(n)).sort())
    fs.readFileSync(path.join(src, f), "utf8").split("\n").forEach((line, i) => {
      const code = line.replace(/\/\/.*/, "");
      if (/@ts-(ignore|nocheck|expect-error)/.test(line) || /[:<|,]\s*any\b|\bas\s+any\b/.test(code)) bad.push(`ui/src/${f}:${i + 1} no any and no @ts-ignore: use unknown and narrow it`);
      else if (path.basename(f) !== "host.ts" && /\bas\s+(?:[A-Z{([]|unknown\b|string\b|number\b|boolean\b|typeof\b|keyof\b)/.test(code.replace(/^\s*(import|export)\b.*\bfrom\b/, "")) && !/^\s*(import|export) \{/.test(code))
        bad.push(`ui/src/${f}:${i + 1} "as" only in host.ts: narrow the value instead`);
    });
  return bad;
}

async function bundle(page) {
  const dir = path.join(UI, "src", page);
  const views = fs.readdirSync(dir).filter((f) => f.endsWith(".tsx")).sort().map((f) => f.slice(0, -4));
  const contents = views.map((v) => `import * as ${v} from "./${v}";\n`).join("") + `window.${page === "app" ? "mentatApp" : "mentatViews"} = { ${views.join(", ")} };\n`;
  const r = await build({ stdin: { contents, resolveDir: dir, sourcefile: `${page}.js` }, absWorkingDir: UI, bundle: true, write: false,
    format: "iife", charset: "utf8", banner: { js: licence }, plugins: [jsx], conditions: dev ? ["development"] : [],
    define: { "process.env.NODE_ENV": dev ? '"development"' : '"production"' } });
  return r.outputFiles[0].text;
}

async function plain(page) {
  const r = await build({ entryPoints: [path.join(UI, "src", page)], absWorkingDir: UI, bundle: true, write: false, format: "iife", charset: "utf8",
    banner: { js: "/* Built by ui/build.mjs from ui/src/chart: change the source, not this file. */" } });
  return r.outputFiles[0].text;
}

/** window.mentatEditor and window.mentatTerm. Packed, since nearly all of them is CodeMirror and xterm.js; every package in them gives its licence. */
const PACKED = { editor: "mentatEditor", term: "mentatTerm" };
async function packed(name) {
  const r = await build({ entryPoints: [`src/${name}/${name}.ts`], loader: { ".css": "text" }, absWorkingDir: UI, bundle: true, write: false, minify: true, metafile: true, legalComments: "none",
    format: "iife", globalName: PACKED[name], target: "es2022", charset: "utf8", outfile: `${name}.min.js` });
  const from = Object.values(r.metafile.outputs)[0].inputs;
  const names = new Set(Object.keys(from).filter((f) => from[f].bytesInOutput).map((f) => /^node_modules\/((?:@[^/]+\/)?[^/]+)/.exec(f)?.[1]).filter(Boolean));
  const texts = new Map();
  for (const n of [...names].sort()) {
    const text = fs.readFileSync(path.join(UI, "node_modules", n, "LICENSE"), "utf8").trim();
    texts.set(text, [...(texts.get(text) ?? []), n]);
  }
  const all = [...texts].map(([text, its]) => `Contains ${its.join(", ")}:\n${text}`).join("\n\n");
  return `/* Built by ui/build.mjs from ui/src/${name}: change the source, not this file.\n${all.replace(/\*\//g, "* /")} */\n` + r.outputFiles[0].text;
}

async function run() {
  if (dev) {
    fs.mkdirSync(dev, { recursive: true });
    for (const [page, file] of Object.entries(PAGES)) fs.writeFileSync(path.join(dev, path.basename(file)), await bundle(page));
    return;
  }
  const bad = check ? escapes() : [];
  for (const [file, make] of [...Object.entries(PAGES).map(([page, file]) => [file, () => bundle(page)]), ...Object.keys(PACKED).map((name) => [path.join(PAGE, `${name}.min.js`), () => packed(name)]), [CHART, () => plain("chart/page.ts")]]) {
    const text = await make();
    if (!check) fs.writeFileSync(file, text);
    else if (!fs.existsSync(file) || fs.readFileSync(file, "utf8") !== text)
      bad.push(`${path.relative(path.join(UI, ".."), file)} isn't what ui/src gives. Run: npm ci --ignore-scripts --prefix ui && node ui/build.mjs`);
  }
  for (const b of bad) console.error(`FAILED: ${b}`);
  if (bad.length) process.exitCode = 1;
  else if (check) console.log("ui: the compiled views match their source");
}

await run();
if (process.argv.includes("--watch")) {
  const again = () => run().then(() => console.log(`ui: built at ${new Date().toLocaleTimeString()}`), () => {}); // esbuild has printed the error
  let timer;
  fs.watch(path.join(UI, "src"), { recursive: true }, () => { clearTimeout(timer); timer = setTimeout(again, 50); });
  console.log("ui: watching ui/src");
}
