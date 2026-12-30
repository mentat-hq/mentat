// Where the features of What's new are (News.tsx): how the page opens each one, and what its ring goes round. Opening only
// opens: it hides nothing, changes no setting, starts no run and sends nothing.
import { tell } from "./host";
import { showFiles } from "./Left";
import { openTerminal } from "./Terminal";

export interface Place { name: string; icon: string; open: () => void; ring: string; act?: string }  // act: its key, in shared/keys.ts

const setting = (key: string): Place => ({ name: "Settings", icon: "settings", open: () => tell({ type: "open_settings", key }), ring: `[id="set-${key}"]` });
/** For the `where` of a note: an id of src/mentat/capabilities.json. */
export const PLACES: Record<string, Place> = {
  "terminal": { name: "Terminal", icon: "prompt", open: openTerminal, ring: "#term", act: "terminal" },
  "project-files": { name: "Files", icon: "file", open: showFiles, ring: "#left .tree", act: "files" },
  "approved-from-cards": setting("action:rules"),
  "other-agents": { ...setting("otherAgents"), ring: '[id^="set-otherAgents."]' },  // the first one that is on this computer
  "sietch": setting("info:sandbox"),
  "terminal-suggestions": setting("suggest"),
  "try-pr": setting("action:try_pr"),
  "update-back": setting("info:version"),
  "update-check": setting("updateCheck"),
};
/** These have no place to open, only a sign: a command (News.tsx copies the one that the note names), or a moment that has to come first. */
export const NOWHERE: Record<string, string> = { "approvals": "tick", "chart": "chart", "hands-off-mode": "spark", "undo-run": "undo" };
/** By the note's name: the new control itself, where its place has more than one. */
export const EXACT: Record<string, string> = {
  "terminal-find": '#term .tm-head [aria-label^="Find"]',
  "terminal-push": '#term .tm-head [aria-label="Push commits"]',
};

const WAIT = 1000, STAY = 3000;  // for the control to be drawn, and then with the ring round it
let stop = (): void => {}, held = false;  // held: the key that opened the place is still down, and must not press what has the keyboard there
// Here since the page loaded, so before the listener of keys.ts, which keeps its own keys from all others.
window.addEventListener("pointerdown", () => stop(), true);
window.addEventListener("keyup", () => { held = false; }, true);
window.addEventListener("keydown", (e) => {
  if (e.repeat && held) { e.preventDefault(); e.stopImmediatePropagation(); return; }
  held = false;
  stop();
}, true);
const seen = (sel: string): DOMRect | null => {
  const el = document.querySelector(sel);
  if (!el?.checkVisibility({ visibilityProperty: true })) return null;
  const box = el.getBoundingClientRect();
  return box.width && box.bottom > 0 && box.right > 0 && box.top < innerHeight && box.left < innerWidth ? box : null;
};
/** Opens the place and puts a still ring round what is new there, until the next click or key. */
export function visit(place: Place, exact?: string): void {
  stop();
  held = true;
  if (place.name !== "Settings" && document.body.classList.contains("set-open")) tell({ type: "close_settings" });
  place.open();
  const start = performance.now(), ring = document.createElement("div");
  ring.className = "nw-ring";
  let shown = 0, frame = 0;
  stop = () => { cancelAnimationFrame(frame); ring.remove(); };
  const draw = (now: number): void => {
    const box = (exact && seen(exact)) || (!exact || shown || now - start > WAIT ? seen(place.ring) : null);
    if (box) {
      if (!shown) { shown = now; document.body.append(ring); }
      document.querySelector("#settingsPage .flash")?.classList.remove("flash");  // Settings' own mark for the same row
      const left = Math.max(box.left - 3, 1), top = Math.max(box.top - 3, 1);
      Object.assign(ring.style, { left: left + "px", top: top + "px", width: Math.min(box.right + 3, innerWidth - 1) - left + "px", height: Math.min(box.bottom + 3, innerHeight - 1) - top + "px" });
    }
    if (shown ? now - shown > STAY : now - start > WAIT + STAY) stop(); else frame = requestAnimationFrame(draw);
  };
  frame = requestAnimationFrame(draw);
}
