// Where the features of What's new are (News.tsx): how the page opens each one, and what glows there. Opening only
// opens: it hides nothing, changes no setting, starts no run and sends nothing.
import { tell } from "./host";
import { showFiles } from "./Left";
import { openProjects } from "./leftProjects";
import { openTerminal } from "./Terminal";

export interface Place { name: string; icon: string; open: () => void; spot?: string; act?: string; verb?: string }  // spot: the control that glows. None: the place is a whole area, and only a note with an EXACT control gets a button. act: its key, in shared/keys.ts. verb: for "Open"

const setting = (key: string): Place => ({ name: "Settings", icon: "settings", open: () => tell({ type: "open_settings", key }), spot: `[id="set-${key}"]` });
const files: Place = { name: "Files", icon: "file", open: showFiles, act: "files" };
/** For the `where` of a note: an id of src/mentat/capabilities.json. */
export const PLACES: Record<string, Place> = {
  "terminal": { name: "Terminal", icon: "prompt", open: openTerminal, act: "terminal" },
  "chat": { name: "message box", verb: "Show", icon: "gilb", open: () => {} },
  "project-files": files,
  "projects": { name: "Projects", icon: "project", open: openProjects, spot: "#projectLine" },
  "approved-from-cards": setting("action:rules"),
  "other-agents": { ...setting("otherAgents"), spot: '[id^="set-otherAgents."]' },  // the first one that is on this computer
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

const WAIT = 1000, STAY = 2700, FADE = 400;  // for the control to be drawn, then with the glow, and for that to go
const MOST = 320 * 120;  // px: round anything larger a glow marks nothing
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
/** A soft glow round the control `sel`, until the next click or key. */
export function mark(sel: string): void {
  stop();
  const start = performance.now(), glow = document.createElement("div");
  glow.className = "nw-glow";
  let shown = 0, frame = 0;
  stop = () => { cancelAnimationFrame(frame); glow.remove(); };
  const draw = (now: number): void => {
    const box = seen(sel), el = document.querySelector(sel);
    if (box && el && box.width * box.height <= MOST) {
      if (!shown) { shown = now; glow.style.borderRadius = Math.max(4, parseFloat(getComputedStyle(el).borderRadius) || 0) + 2 + "px"; document.body.append(glow); }
      document.querySelector("#settingsPage .flash")?.classList.remove("flash");  // Settings' own mark for the same row
      const left = Math.max(box.left - 2, 1), top = Math.max(box.top - 2, 1);
      Object.assign(glow.style, { left: left + "px", top: top + "px", width: Math.min(box.right + 2, innerWidth - 1) - left + "px", height: Math.min(box.bottom + 2, innerHeight - 1) - top + "px" });
    }
    if (shown && !box) { stop(); return; }  // its place was closed
    if (shown) glow.classList.toggle("on", now > shown && now - shown < STAY);
    if (shown ? now - shown > STAY + FADE : now - start > WAIT + STAY) stop(); else frame = requestAnimationFrame(draw);
  };
  frame = requestAnimationFrame(draw);
}
// What's new's sign is beside Settings. In a narrow window, while it is lit, beside the button that opens the left side, or in the head of what covers that.
const SIGNS = ["#left .l-news", ".l-sign", "#term.on .tm-sign", ".pc .tm-sign", ".fv-head .tm-sign"];
/** Where What's new can be opened now. */
export const home = (): string => SIGNS.find((sel) => seen(sel)) ?? "#showChats";
/** The keyboard goes there, or into the head of what covers a narrow window. */
export function goHome(): void {
  for (const sel of [home(), "#term.on .tm-head button", ".pc .fv-head button", ".fv-head button"]) {
    if (seen(sel)) { document.querySelector<HTMLElement>(sel)?.focus(); return; }
  }
}
/** Opens the place and marks what is new there. */
export function visit(place: Place, exact?: string): void {
  stop();
  held = true;
  if (place.name !== "Settings" && document.body.classList.contains("set-open")) tell({ type: "close_settings" });
  place.open();
  const spot = exact ?? place.spot;
  if (spot) mark(spot);
}
