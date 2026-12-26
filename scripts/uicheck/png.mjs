// PNG pictures without a package: read, write, cut out, enlarge. Only what Chromium's screenshots are: 8 bits a
// color, RGB or RGBA, not interlaced; anything else throws. pngdiff.py reads the same files for the Python scripts.
// A picture is { w, h, bpp, px }: bpp bytes a pixel (3 or 4), px row by row from the top left.
import zlib from "node:zlib";

const SIGNATURE = Buffer.from("\x89PNG\r\n\x1a\n", "latin1");

export function readPng(data) {
  if (!data.subarray(0, 8).equals(SIGNATURE)) throw new Error("not a PNG");
  let w = 0, h = 0, bpp = 0;
  const parts = [];
  for (let at = 8; at + 8 <= data.length;) {
    const size = data.readUInt32BE(at), type = data.toString("latin1", at + 4, at + 8), body = data.subarray(at + 8, at + 8 + size);
    if (type === "IHDR") {
      [w, h] = [body.readUInt32BE(0), body.readUInt32BE(4)];
      const [depth, color, , , interlace] = body.subarray(8);
      if (depth !== 8 || (color !== 2 && color !== 6) || interlace) throw new Error(`PNG kind not supported: depth ${depth}, color ${color}, interlace ${interlace}`);
      bpp = color === 2 ? 3 : 4;
    } else if (type === "IDAT") parts.push(body);
    else if (type === "IEND") break;
    at += 12 + size;
  }
  const raw = zlib.inflateSync(Buffer.concat(parts)), row = w * bpp, px = Buffer.alloc(row * h);
  if (!bpp || raw.length !== (row + 1) * h) throw new Error("PNG cut short");
  for (let y = 0; y < h; y++) {
    const filter = raw[y * (row + 1)], from = y * (row + 1) + 1, to = y * row;
    if (filter > 4) throw new Error(`PNG filter ${filter} unknown`);
    for (let i = 0; i < row; i++) {
      const left = i >= bpp ? px[to + i - bpp] : 0, up = y ? px[to + i - row] : 0, corner = y && i >= bpp ? px[to + i - row - bpp] : 0;
      let guess = 0;
      if (filter === 1) guess = left;
      else if (filter === 2) guess = up;
      else if (filter === 3) guess = (left + up) >> 1;
      else if (filter === 4) {
        const l = Math.abs(up - corner), u = Math.abs(left - corner), c = Math.abs(left + up - 2 * corner);
        guess = l <= u && l <= c ? left : u <= c ? up : corner;
      }
      px[to + i] = raw[from + i] + guess;
    }
  }
  return { w, h, bpp, px };
}

export function writePng({ w, h, bpp, px }) {
  const row = w * bpp, raw = Buffer.alloc((row + 1) * h);
  for (let y = 0; y < h; y++) px.copy(raw, y * (row + 1) + 1, y * row, (y + 1) * row);
  const head = Buffer.alloc(13);
  head.writeUInt32BE(w, 0); head.writeUInt32BE(h, 4); head[8] = 8; head[9] = bpp === 3 ? 2 : 6;
  const chunk = (type, body) => {
    const c = Buffer.concat([Buffer.alloc(4), Buffer.from(type, "latin1"), body, Buffer.alloc(4)]);
    c.writeUInt32BE(body.length, 0); c.writeUInt32BE(zlib.crc32(c.subarray(4, -4)), c.length - 4);
    return c;
  };
  return Buffer.concat([SIGNATURE, chunk("IHDR", head), chunk("IDAT", zlib.deflateSync(raw)), chunk("IEND", Buffer.alloc(0))]);
}

/** The w x h piece whose top left is at x, y. What lies outside the picture is black (transparent in RGBA). */
export function crop(im, x, y, w, h) {
  if (!(w > 0 && h > 0)) throw new Error(`nothing to cut out: ${w}x${h}`);
  const { bpp } = im, px = Buffer.alloc(w * h * bpp), left = Math.max(0, x), right = Math.min(im.w, x + w);
  for (let to = 0; to < h; to++) {
    const from = y + to;
    if (from >= 0 && from < im.h && left < right) im.px.copy(px, (to * w + left - x) * bpp, (from * im.w + left) * bpp, (from * im.w + right) * bpp);
  }
  return { w, h, bpp, px };
}

/** Every pixel as a z x z square. */
export function enlarge(im, z) {
  const { bpp } = im, w = im.w * z, h = im.h * z, px = Buffer.alloc(w * h * bpp);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const from = (Math.floor(y / z) * im.w + Math.floor(x / z)) * bpp;
    im.px.copy(px, (y * w + x) * bpp, from, from + bpp);
  }
  return { w, h, bpp, px };
}
