// One-click baseline approval for uicheck: copies screenshots from OUT_DIR into scripts/uicheck/baselines/.
//   node scripts/uicheck/approve.mjs [OUT_DIR]
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const HERE = path.dirname(new URL(import.meta.url).pathname);
const src = path.resolve(process.argv[2] || path.join(os.tmpdir(), "mentat-uicheck"));
const dst = path.join(HERE, "baselines");
fs.mkdirSync(dst, { recursive: true });

const files = fs.existsSync(src) ? fs.readdirSync(src).filter((f) => f.endsWith(".png")) : [];
if (!files.length) {
  console.error(`No .png screenshots found in ${src}`);
  process.exit(1);
}
for (const f of files) {
  fs.copyFileSync(path.join(src, f), path.join(dst, f));
}
console.log(`Approved ${files.length} baseline screenshot(s) into ${dst}`);
