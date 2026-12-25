import type { JSX } from "@solidjs/web";
import { DOWN, LineIcon } from "./icons";

/** The turn rail's frame. scroller() puts the dots in and shows the arrow. */
export const Rail = (p: { ref: (el: HTMLDivElement) => void }): JSX.Element =>
  <div class="turn-rail" ref={(el) => p.ref(el)}>
    <div class="turn-dots" />
    <button class="jump-latest" data-tip="Jump to latest" aria-label="Jump to latest"><LineIcon d={DOWN} w={1.4} /></button>
  </div>;
