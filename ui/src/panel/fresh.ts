import type { Item } from "./store";
import { put, s, v } from "./store";
import { byId } from "../shared/dom";
import { chat } from "./views/Log";

// The "New" line: it stands right before the first reply, report or error that came while the person wasn't looking. It is
// drawn together with that text, never added later. Kept in memory only, on the item itself (Item.fresh).

let looking = true;      // the extension says when that changes; until it does, the person is taken to be there
let caughtUp = true;     // has the person seen the end of the chat since the last line came?
let replaying = false;   // a run drawn again in a view that just opened is not news

const inked = () => s.log.some((i) => i.fresh === "new");
const isLooking = () => v.pinnedLook ?? looking;

/** The line the person hasn't caught up with: the chat doesn't scroll past it by itself. */
export const firstNew = (): HTMLElement | null => (caughtUp ? null : byId("log").querySelector<HTMLElement>(".new-line:not(.seen)"));

/** Only the ink goes. The box keeps its height until the chat is drawn again, so nothing moves. */
function fade(): void {
  if (inked()) put((x) => { for (const i of x.log) if (i.fresh === "new") i.fresh = "seen"; });
}

/** Something new is about to be drawn: does it get the line? One line stands for all that comes until the person is back. */
export function newLine(): Item["fresh"] {
  if (replaying || (isLooking() && chat.auto)) return undefined;
  if (!caughtUp && inked()) return undefined;
  fade();
  caughtUp = false;
  return "new";
}
export function replay(run: () => void): void { replaying = true; try { run(); } finally { replaying = false; } }

/** The person sent something by hand, so they have read what is there. */
export function sentByHand(): void { fade(); caughtUp = true; }

/** Looking, at the end of a chat that has been laid out? Then the next unseen thing gets a line of its own. */
function check(): void {
  const { log } = chat;
  if (isLooking() && log.clientHeight && log.scrollHeight - log.scrollTop - log.clientHeight < 40) caughtUp = chat.auto = true;
}
export function look(on: boolean): void { looking = on; check(); }
/** For tests: true or false holds it, null gives it back to VS Code. */
export function pinLook(on: boolean | null): void { v.pinnedLook = on; check(); }

export function mountFresh(): void {
  chat.log.addEventListener("scroll", check, { passive: true });
  new ResizeObserver(check).observe(chat.log);  // after the scroller's own, which has put the line in view by then. VS Code keeps a hidden page at 300 x 150
}
