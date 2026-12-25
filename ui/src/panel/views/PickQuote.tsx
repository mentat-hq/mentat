import { createSignal, Show } from "solid-js";
import { closest } from "../../shared/dom";
import { itemEl } from "../store";
import { setReplyQuote } from "./Composer";
import { log } from "./Log";

// Select text in a message and a quote button stands at it. It does what the message bar's quote button does. It never takes
// the keyboard, so Ctrl+C still copies, and it sits inside the message, so it scrolls with the text and moves nothing.

export const QUOTE = { tip: "Quote in your message", svg: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M6.5 3.5 2.8 7.2l3.7 3.7M3 7.2h6.2a4 4 0 0 1 4 4v1"/></svg>' };
const W = 25, H = 24;  // its size in panel.css

/** Does the range end inside this box? A triple click ends at the start of the next block, which counts as inside, also
 *  when the "New" line is between them. */
function endsIn(range: Range, box: Element): boolean {
  if (box.contains(range.endContainer)) return true;
  const rest = range.cloneRange();
  rest.setStartAfter(box);
  const more = rest.toString().trim(), next = box.nextElementSibling;
  return !more || !!next?.matches(".new-line") && more === next.textContent;
}

const elementOf = (n: Node) => n instanceof Element ? n : n.parentElement;
const messageOf = (n: Node) => elementOf(n)?.closest<HTMLElement>("#log > .msg:not(.editing, .error)");

/** The selection, if all of it is text of one message. */
function picked(): { el: HTMLElement; range: Range; text: string; code: boolean } | null {
  const sel = window.getSelection();
  if (!sel?.rangeCount || sel.isCollapsed) return null;
  const range = sel.getRangeAt(0).cloneRange(), last = messageOf(range.endContainer);
  if (last && !last.contains(range.startContainer)) {  // a drag upwards can start in the empty end of the message before
    const head = range.cloneRange();
    head.setEndBefore(last);
    if (!head.toString().trim()) range.setStart(last, 0);
  }
  const el = messageOf(range.startContainer);
  if (!el || !endsIn(range, el)) return null;
  const text = sel.toString().replace(/^\s*\n|\s+$/g, "");
  if (!text) return null;
  const pre = elementOf(range.startContainer)?.closest("pre"), after = el.querySelector(":scope > .msg-bar, :scope > .pick-quote");
  const code = !!pre && endsIn(range, pre);
  if (after && range.comparePoint(after, 0) === 0) range.setEndBefore(after);  // the text's own boxes only
  return { el, range, text, code };
}

/** Quotes what is selected in this message. False: nothing is. */
export function quotePicked(el: HTMLElement | undefined): boolean {
  const p = picked();
  if (!p || p.el !== el) return false;
  setReplyQuote(p.text, p.code);
  return true;
}

type Spot = { el: HTMLElement; x: number; y: number };
const [spot, setSpot] = createSignal<Spot | null>(null);
let now: Spot | null = null, down = false;

/** Above the first selected line. Where that covers a button or leaves the chat: below the last one, then right after it. */
function place({ el, range }: { el: HTMLElement; range: Range }): Spot | null {
  const lines = Array.from(range.getClientRects()).filter((r) => r.width > 0), first = lines[0], last = lines.at(-1);
  if (!first || !last) return null;
  const box = el.getBoundingClientRect(), view = log.getBoundingClientRect();
  const taken = Array.from(el.querySelectorAll(".copy-btn, .msg-bar"), (e) => e.getBoundingClientRect());
  const left = (r: DOMRect) => Math.max(box.left, Math.min(r.left, view.right - W - 4));
  const spots = [{ x: left(first), y: first.top - H - 1 }, { x: left(last), y: last.bottom + 1 }, { x: last.right + 1, y: last.top - 2 }];
  const free = spots.find(({ x, y }) => y >= view.top && y + H <= view.bottom && x + W <= view.right
    && !taken.some((r) => x < r.right && x + W > r.left && y < r.bottom && y + H > r.top));
  // A selection taller than the chat: at the top of what is on screen.
  const { x, y } = free ?? { x: left(first), y: Math.max(view.top + 4, first.top - H - 1) };
  return { el, x: Math.round(x - box.left - el.clientLeft), y: Math.round(y - box.top - el.clientTop) };
}

const sizes = new ResizeObserver(() => { if (now) show(); });
function put(to: Spot | null): void {
  if (now?.el !== to?.el) {
    if (now) sizes.unobserve(now.el);
    if (to) sizes.observe(to.el);
  }
  now = to;
  setSpot(to);
}
function show(): void { const p = down ? null : picked(); put(p && place(p)); }

export const PickQuote = (p: { id: number }) => (
  <Show when={spot()?.el === itemEl.get(p.id) && spot()}>{(at) =>
    <button class="pick-quote" tabindex={-1} data-tip={QUOTE.tip} aria-label={QUOTE.tip} style={{ left: at().x + "px", top: at().y + "px" }}
      onMouseDown={(e) => e.preventDefault()} onClick={() => { quotePicked(at().el); put(null); }} innerHTML={QUOTE.svg} />}</Show>
);

export function mountPickQuote(): void {
  const own = (e: Event) => !!closest(e, ".pick-quote");
  addEventListener("pointerdown", (e) => { if (e.button === 0 && !own(e)) { down = true; put(null); } }, true);
  // A moment later: a click on selected text clears the selection only after this.
  addEventListener("pointerup", (e) => { if (!(e.buttons & 1) && !own(e)) { down = false; setTimeout(show); } }, true);
  for (const end of ["pointercancel", "contextmenu"]) addEventListener(end, () => { down = false; }, true);
  // A code block scrolls inside its message; the chat's own scroll takes the button along.
  addEventListener("scroll", (e) => { if (now && e.target !== log) show(); }, true);
  addEventListener("keyup", (e) => { if (e.key === "Shift") show(); }, true);
  document.addEventListener("selectionchange", () => { if (now) show(); });
}
