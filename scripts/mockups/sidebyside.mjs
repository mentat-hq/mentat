// Mockup | actual | changed areas picture for one state (fidelity.mjs makes one per state under the gate).
//
// The third panel is the real render as it is, with an ember outline around each area that differs from the mockup.
// Only the real render's own pixels are shown, so no text is ever drawn over another.
import fs from "node:fs";
import { readPng, writePng } from "../uicheck/png.mjs";

const CELL = 8;  // changed pixels are looked for in squares this size
const GAP = 16;  // changes closer than this belong to one area, so a line of text gets one outline, not one per word
const CHANGE = 12;  // of 255 in one color: less is edge smoothing
const SPECK = 4;  // an area no bigger than this is edge smoothing, not a change a person sees
const MARGIN = 4, LINE = 2;  // the outline: free pixels between it and the change, and its width
const EMBER = [212, 107, 46], LABEL = [220, 200, 160], PAGE = [24, 24, 24], EMPTY = [40, 40, 40];
const SPACE = 16, TOP = 22;  // between the panels, and above them for the labels
// The words above the panels: width in pixels, then each pixel row from the top as a hex number, its last bit at the right.
const LABELS = [
  [35, "38000 18000 78e39befe 7db6de6db 55b61c6db 55b6de6db 54e39b3de 18 3c"],  // mockup
  [36, "60003c 60000c 71cff670c db6636d8c 7b063678c db66b6d8c fdc39ffff"],  // actual
  [78, "1c0000000e000000000 c00000006000000000 1cf1db1b71e01cddc71e 36db6db6db6036776db8 30d9edb6fb601e63e79e 36db6db6c36036630d87 1cdbed9e79f03ff1effe 6000000000000 3c000000000000"],  // changed areas
];

/** Boxes [left, top, right, bottom] around groups of changed pixels, none overlapping another. */
export function changedAreas(w, h, changed) {
  let boxes = [], out = [];
  for (let y = 0; y < h; y += CELL) for (let x = 0; x < w; x += CELL) {
    const b = [Infinity, Infinity, -1, -1];
    for (let j = y; j < Math.min(y + CELL, h); j++) for (let i = x; i < Math.min(x + CELL, w); i++) {
      if (changed(i, j)) { b[0] = Math.min(b[0], i); b[1] = Math.min(b[1], j); b[2] = Math.max(b[2], i + 1); b[3] = Math.max(b[3], j + 1); }
    }
    if (b[2] > 0) boxes.push(b);
  }
  while (boxes.length) {
    const a = boxes.pop();
    const near = out.filter((b) => a[0] - GAP <= b[2] && b[0] <= a[2] + GAP && a[1] - GAP <= b[3] && b[1] <= a[3] + GAP);
    if (near.length) {  // one bigger box, which may now touch others: look again
      out = out.filter((b) => !near.includes(b));
      boxes.push([0, 1, 2, 3].map((i) => (i < 2 ? Math.min : Math.max)(a[i], ...near.map((b) => b[i]))));
    } else out.push(a);
  }
  return out.filter((b) => Math.max(b[2] - b[0], b[3] - b[1]) > SPECK).sort((a, b) => a[1] - b[1] || a[0] - b[0]);
}

export function sideBySide(mockFile, realFile, outFile) {
  const [mock, real] = [mockFile, realFile].map((f) => readPng(fs.readFileSync(f)));
  const w = Math.max(mock.w, real.w), h = Math.max(mock.h, real.h);
  const at = (im, x, y) => { const i = (y * im.w + x) * im.bpp; return x < im.w && y < im.h ? im.px.subarray(i, i + 3) : EMPTY; };
  const areas = changedAreas(w, h, (x, y) => { const m = at(mock, x, y), r = at(real, x, y); return [0, 1, 2].some((i) => Math.abs(m[i] - r[i]) > CHANGE); });

  const out = { w: 3 * w + 2 * SPACE, h: h + TOP, bpp: 3 };
  out.px = Buffer.alloc(out.w * out.h * 3, Buffer.from(PAGE));
  const set = (panel, x, y, color) => out.px.set(color, ((y + TOP) * out.w + panel * (w + SPACE) + x) * 3);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) [mock, real, real].forEach((im, panel) => set(panel, x, y, at(im, x, y)));
  for (const [left, top, right, bottom] of areas) {
    const o = MARGIN + LINE, l = Math.max(0, left - o), t = Math.max(0, top - o), r = Math.min(w, right + o), b = Math.min(h, bottom + o);
    for (let y = t; y < b; y++) for (let x = l; x < r; x++) {
      if (x < l + LINE || x >= r - LINE || y < t + LINE || y >= b - LINE) set(2, x, y, EMBER);
    }
  }
  LABELS.forEach(([wide, rows], panel) => rows.split(" ").forEach((row, y) => {
    for (let x = 0; x < Math.min(wide, w - 4); x++) if (BigInt("0x" + row) >> BigInt(wide - 1 - x) & 1n) set(panel, x + 4, y + 7 - TOP, LABEL);
  }));
  fs.writeFileSync(outFile, writePng(out));
}
