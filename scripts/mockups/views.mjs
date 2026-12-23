// Reads the panel's sources for the guards (webcheck.mjs, fidelity.mjs): the Solid views in ui/src, never the compiled
// views.js, beside the plain files in vscode-extension/media.
import fs from "node:fs";
import path from "node:path";

// Every .tsx and .ts file under <repo>/ui/src, as absolute paths.
export function viewSources(root) {
  const src = path.join(root, "ui", "src");
  return fs.existsSync(src) ? fs.readdirSync(src, { recursive: true }).filter((f) => /\.tsx?$/.test(f)).sort().map((f) => path.join(src, f)) : [];
}

// Every value of a JSX attribute that is an expression, name={...}: { index, strings }, the string literals inside it.
export function attrStrings(src, name) {
  const found = [];
  for (const m of src.matchAll(new RegExp(`(?<![\\w-])${name}\\s*=\\s*\\{`, "g"))) {
    const strings = [];
    let i = m.index + m[0].length;
    for (let depth = 1; i < src.length; i++) {
      const q = src[i];
      if (q === "{") depth++;
      else if (q === "}" && --depth === 0) break;
      else if (q === '"' || q === "'" || q === "`") {
        const start = i + 1;
        for (i++; i < src.length && src[i] !== q; i++) if (src[i] === "\\") i++;
        strings.push(src.slice(start, i));
      }
    }
    found.push({ index: m.index, strings });
  }
  return found;
}

// Ids of the chat panel's elements: id="x" and .id = "x"; in the views also id={open() ? "x" : "y"} and any id: "x".
// One too many costs a line in catalog.json; one too few hides a screen from the picture gate.
export function idsIn(root) {
  const ids = new Set(), media = path.join(root, "vscode-extension", "media");
  const add = (id) => { if (/^[A-Za-z][\w-]*$/.test(id)) ids.add(id); };
  const views = viewSources(root).filter((f) => !f.includes(`${path.sep}settings${path.sep}`));
  for (const f of [...["panel.html", "panel.js", "chatview.js", "rail.js"].map((n) => path.join(media, n)), ...views]) {
    if (!fs.existsSync(f)) continue;
    const src = fs.readFileSync(f, "utf8");
    for (const m of src.matchAll(/\bid="([A-Za-z][\w-]*)"|\.id\s*=\s*"([A-Za-z][\w-]*)"/g)) ids.add(m[1] || m[2]);
    if (!views.includes(f)) continue;
    for (const m of src.matchAll(/\bid["']?\s*[:=]\s*["'`]([^"'`]*)["'`]/g)) add(m[1]);
    for (const a of attrStrings(src, "id")) a.strings.forEach(add);
  }
  return ids;
}
