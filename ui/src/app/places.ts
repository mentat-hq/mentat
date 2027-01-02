// Where the features of What's new are (News.tsx): how the page opens each one, and what its ring goes round. Opening only
// opens: it hides nothing, changes no setting, starts no run and sends nothing.
import { tell } from "./host";
import { showFiles } from "./Left";
import { openProjects } from "./leftProjects";
import { openTerminal } from "./Terminal";

export interface Place { name: string; icon: string; open: () => void; ring: string; act?: string; verb?: string }  // act: its key, in shared/keys.ts. verb: for "Open"

const setting = (key: string): Place => ({ name: "Settings", icon: "settings", open: () => tell({ type: "open_settings", key }), ring: `[id="set-${key}"]` });
const files: Place = { name: "Files", icon: "file", open: showFiles, ring: "#left .tree", act: "files" };
/** For the `where` of a note: an id of src/mentat/capabilities.json. */
export const PLACES: Record<string, Place> = {
  "terminal": { name: "Terminal", icon: "prompt", open: openTerminal, ring: "#term", act: "terminal" },
  "chat": { name: "message box", verb: "Show", icon: "gilb", open: () => {}, ring: "#composerCard" },
  "project-files": files,
  "projects": { name: "Projects", icon: "project", open: openProjects, ring: "#projectLine" },
  "approved-from-cards": setting("action:rules"),
  "other-agents": { ...setting("otherAgents"), ring: '[id^="set-otherAgents."]' },  // the first one that is on this computer
  "run-file": files,
  "sietch": setting("info:sandbox"),
  "terminal-suggestions": setting("suggest"),
  "try-pr": setting("action:try_pr"),
  "update-back": setting("info:version"),
  "update-check": setting("updateCheck"),
};
/** These have no place to open, only a sign: a command (News.tsx copies the one that the note names), or a moment that has to come first. */
export const NOWHERE: Record<string, string> = { "approvals": "tick", "chart": "chart", "hands-off-mode": "rocket", "undo-run": "undo" };
/** By the note's name: the new control itself, where its place has more than one. */
export const EXACT: Record<string, string> = {
  "gilb": "#gilb > i",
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
/** A still ring round `sel`, or round `else_` when that doesn't show in time, until the next click or key. */
export function mark(sel: string, else_ = sel): void {
  stop();
  const start = performance.now(), ring = document.createElement("div");
  ring.className = "nw-ring";
  let shown = 0, frame = 0;
  stop = () => { cancelAnimationFrame(frame); ring.remove(); };
  const draw = (now: number): void => {
    const box = seen(sel) || (shown || now - start > WAIT ? seen(else_) : null);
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
/** Where What's new always is: beside Settings, or behind the button that opens the left side in a narrow window. */
export const home = (): string => (seen("#left .l-news") ? "#left .l-news" : "#showChats");
/** Opens the place and marks what is new there. */
export function visit(place: Place, exact?: string): void {
  stop();
  held = true;
  if (place.name !== "Settings" && document.body.classList.contains("set-open")) tell({ type: "close_settings" });
  place.open();
  mark(exact ?? place.ring, place.ring);
}
