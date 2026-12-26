import { createRenderEffect } from "solid-js";
import type { JSX } from "@solidjs/web";

/** Makes the children of `now` equal to those of `next` and leaves every node alone that already is. Uses `next` up. */
function match(now: Node, next: Node): void {
  let a = now.firstChild, b = next.firstChild;
  while (a && b) {
    const [nextA, nextB] = [a.nextSibling, b.nextSibling];
    if (!a.isEqualNode(b)) {
      if (a instanceof Text && b instanceof Text) {
        const was = a.data, is = b.data;
        let same = 0;  // only from here on: setting all of it would drop a selection inside
        while (same < was.length && was[same] === is[same]) same++;
        a.replaceData(same, was.length - same, is.slice(same));
      } else if (a instanceof Element && b instanceof Element && a.tagName === b.tagName) {
        for (const x of Array.from(a.attributes)) if (!b.hasAttribute(x.name)) a.removeAttribute(x.name);
        for (const x of Array.from(b.attributes)) if (a.getAttribute(x.name) !== x.value) a.setAttribute(x.name, x.value);
        match(a, b);
      } else now.replaceChild(b, a);
    }
    [a, b] = [nextA, nextB];
  }
  while (a) { const gone = a; a = a.nextSibling; gone.remove(); }
  while (b) { const more = b; b = b.nextSibling; now.appendChild(more); }
}

const drawn = document.createElement("div");

/** Rendered markdown that may still be growing. It is always read as a whole, since a later line can change an earlier
 *  one, but only what comes out different is drawn again: a selection, or a code block scrolled sideways, stays. */
export const Markdown = (p: { html: string; class?: string }): JSX.Element => {
  const el = document.createElement("div");
  if (p.class) el.className = p.class;
  createRenderEffect(() => p.html, (html) => { drawn.innerHTML = html; match(el, drawn); drawn.replaceChildren(); });
  return el;
};
