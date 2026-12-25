// Where a page stands in VS Code's window. No API tells it, but a mouse event does: it carries its place on the screen
// next to its place in the page, and the browser knows where the window begins.

/** What one mouse event says: `at` in the window, `c` in the page. */
export interface Hint { atX: number; atY: number; cX: number; cY: number }
export interface Size { width: number; height: number }

export class Place {
  private first: Hint | undefined;  // since the page last changed its size
  private last: Hint | undefined;
  private zoom = 0;                 // window pixels to one of the page; 0 = not known yet
  private span = 0;                 // how far apart the two events were that gave it

  moved(h: Hint): void {
    this.first ||= h;
    this.last = h;
    const wide = Math.abs(h.atX - this.first.atX) >= Math.abs(h.atY - this.first.atY);
    const at = wide ? h.atX - this.first.atX : h.atY - this.first.atY, c = wide ? h.cX - this.first.cX : h.cY - this.first.cY;
    if (Math.abs(at) < 40 || Math.abs(at) <= this.span || at / c <= 0 || !c) return;  // too close together to divide
    this.zoom = at / c;
    this.span = Math.abs(at);
  }
  /** The page got another size, so its place may be another one too. */
  resized(): void { this.first = this.last = undefined; }
  rescaled(): void { this.resized(); this.zoom = this.span = 0; }

  /** The window's middle, in the page's own pixels. Undefined when no mouse has said it, when it can't be true, or when
   *  something stands to the right of the page (a file): the page then keeps to its own middle. */
  middle(outer: Size, page: Size): { x: number; y: number } | undefined {
    const h = this.last, z = this.zoom;
    if (!h || !z) return undefined;
    const fits = (at: number, c: number, o: number, p: number) => at / z - c > -2 && at / z - c + p < o / z + 2;
    if (!fits(h.atX, h.cX, outer.width, page.width) || !fits(h.atY, h.cY, outer.height, page.height)) return undefined;
    if (outer.width / z - (h.atX / z - h.cX + page.width) > 24) return undefined;
    return { x: h.cX + (outer.width / 2 - h.atX) / z, y: h.cY + (outer.height / 2 - h.atY) / z };
  }
}

/** Where a box of this size goes in the page to stand in the window's middle: only with room to spare around it. */
export function corner(mid: { x: number; y: number } | undefined, box: Size, page: Size): { x: number; y: number } | undefined {
  if (!mid) return undefined;
  const x = Math.round(mid.x - box.width / 2), y = Math.round(mid.y - box.height / 2);
  return x >= 48 && x + box.width <= page.width - 48 && y >= 12 && y + box.height <= page.height - 12 ? { x, y } : undefined;
}
