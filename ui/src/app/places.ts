// Where the features of What's new are (News.tsx): how the page opens each one, what glows there, and the way back. Opening only
// opens: it hides nothing, changes no setting, starts no run and sends nothing.
import { tell } from "./host";
import { showPlaces } from "./Drop";
import { closePopup, openProjects, popupOpen } from "./leftProjects";
import { runOpen } from "./RunPage";
import { hideTerminal, openTerminal, terminalOn } from "./Terminal";

export interface Place {
  name: string; icon: string; open: () => void;
  spot: string;                // the control that glows
  whole?: true;                // it fills the window and shows itself: no glow, and no use but with files in hand
  area?: string;               // who is in here uses the feature. Else the control itself
  rest?: string;               // the look waits while the mouse is in here. Else the area
  on?: () => boolean; shut?: () => void;  // it was open already, and how it closes again
  calm?: () => void;           // after each look, also when the person went on there
  hidden?: () => boolean;      // no button now: to open it would close something of the person's
  act?: string; verb?: string;  // its key, in shared/keys.ts, and a word for "Open"
}

const inSettings = (): boolean => document.body.classList.contains("set-open"), leaveSettings = (): void => tell({ type: "close_settings" });
let nod = 0;
/** Gilb may be under its heap of sand: it comes up as if pointed at, nods once and stays up. Not while mentat works: a nod means done. */
function gilb(up: boolean): void {
  const at = document.getElementById("gilb"), strip = at?.querySelector(".gilb-done");
  at?.querySelector("i")?.dispatchEvent(new PointerEvent(up ? "pointerenter" : "pointerleave"));
  clearTimeout(nod);
  if (!at || !strip) return;
  if (!up) { if (at.dataset.look) { at.dataset.mood = at.dataset.mood === "done" ? at.dataset.look : at.dataset.mood; strip.getAnimations()[0]?.finish(); delete at.dataset.look; } return; }
  if (at.dataset.mood !== "rest" && at.dataset.mood !== "done") return;
  at.dataset.look = at.dataset.mood;
  at.dataset.mood = "done";
  const [move] = strip.getAnimations();
  if (!move) return;  // less motion
  move.currentTime = 0;
  move.play();
  nod = window.setTimeout(() => { move.pause(); move.currentTime = 700; }, 1250);
}
const setting = (key: string): Place => ({ name: "Settings", icon: "settings", open: () => tell({ type: "open_settings", key }), spot: `[id="set-${key}"]`, area: "#settingsPage .wrap", rest: `[id="set-${key}"]`, on: inSettings, shut: leaveSettings });
const inTerminal = (button: string): Place => ({ name: "Terminal", icon: "prompt", open: () => openTerminal(false), spot: `#term .tm-head [aria-label^="${button}"]`, area: "#term", on: terminalOn, shut: hideTerminal, hidden: () => runOpen() && !terminalOn(), act: "terminal" });
/** Something on the left side, which only glows: a click on it uses it. In a narrow window that side is away, and there is no button. */
const onLeft = (sel: string, name: string, icon: string): Place => ({ name, icon, verb: "Show", open: () => {}, spot: "#left " + sel, hidden: () => !seen("#left " + sel) });
// scripts/release_notes.py reads the names in these two: one on each line, and each a control of its own.
/** For the `where` of a note, an id of src/mentat/capabilities.json: the places that are one control. */
export const PLACES: Record<string, Place> = {
  "projects": { name: "Projects", icon: "project", open: openProjects, spot: "#projectLine", on: popupOpen, shut: () => closePopup() },
  "approved-from-cards": setting("action:rules"),
  "other-agents": { ...setting("otherAgents"), spot: '[id^="set-otherAgents."]', rest: '[id^="set-otherAgents."]' },  // the first one that is on this computer
  "sietch": setting("info:sandbox"),
  "terminal-suggestions": setting("suggest"),
  "try-pr": setting("action:try_pr"),
  "update-back": setting("info:version"),
  "update-check": setting("updateCheck"),
};
/** For the `spot` of a note: the control itself, where its place has more than one. */
export const SPOTS: Record<string, Place> = {
  "drop-area": { name: "drop area", icon: "file", verb: "Show", open: () => showPlaces(true), calm: () => showPlaces(false), spot: ".drop-all", whole: true },
  "files": onLeft('[data-act="files"]', "Files button", "file"),
  "folder": onLeft(".l-project", "folder", "project"),
  "gilb": { name: "message box", icon: "gilb", verb: "Show", open: () => gilb(true), calm: () => gilb(false), spot: "#gilb > i", area: ".composer-card, #gilb", rest: "#gilb" },
  "terminal": onLeft('[data-act="terminal"]', "Terminal button", "prompt"),
  "terminal-find": inTerminal("Find"),
  "terminal-push": inTerminal("Push commits"),
};
/** These only have a sign: an area, where a `spot` says what in it; a command (News.tsx copies the one that the note names); or a moment that has to come first. */
export const NOWHERE: Record<string, string> = { "approvals": "tick", "chart": "chart", "chat": "gilb", "hands-off-mode": "rocket", "project-files": "file", "run-file": "file", "terminal": "prompt", "undo-run": "undo" };

const WAIT = 2000, STAY = 2500, FADE = 400, AGAIN = 800, TWICE = 400;  // ms: for the control to be drawn, then with the glow, for that to go, once more after the mouse was there, and a double click
const MOST = 320 * 120;  // px: round anything larger a glow marks nothing
let stop = (): void => {}, held = false;  // held: the key that opened the place is still down, and must not press what has the keyboard there
let looks: ((e: Event) => void) | null = null;  // while What's new is aside, every press goes through this
let dead = false;  // the press that ended a look: its click, which could reach the box that is back, does nothing. One of a key or a screen reader has no detail
window.addEventListener("click", (e) => { if (dead && e.detail) { e.preventDefault(); e.stopImmediatePropagation(); } dead = false; }, true);
// Here since the page loaded, so before the listener of keys.ts, which keeps its own keys from all others.
window.addEventListener("pointerdown", (e) => { dead = false; if (looks) looks(e); else stop(); }, true);
window.addEventListener("keyup", () => { held = false; }, true);
window.addEventListener("keydown", (e) => {
  dead = false;
  if (e.repeat && held) { e.preventDefault(); e.stopImmediatePropagation(); return; }
  held = false;
  if (looks) looks(e); else stop();
}, true);
const seen = (sel: string): DOMRect | null => {
  const el = document.querySelector(sel);
  if (!el?.checkVisibility({ visibilityProperty: true })) return null;
  const box = el.getBoundingClientRect();
  return box.width && box.bottom > 0 && box.right > 0 && box.top < innerHeight && box.left < innerWidth ? box : null;
};
/** A soft glow round the control `sel`, but not round a `whole` window. It waits while `hold` says so. done: it went by itself, or the control never showed. Gives back what ends it. */
function glow(sel: string, hold: () => boolean, done: (shown: boolean) => void, whole = false): () => void {
  const ring = document.createElement("div"), began = performance.now();
  ring.className = "nw-glow";
  let left = STAY + FADE, last = 0, frame = 0;
  const end = (): void => { cancelAnimationFrame(frame); ring.remove(); };
  const draw = (): void => {
    const now = performance.now(), box = seen(sel), el = document.querySelector(sel);
    if (box && el && (whole || box.width * box.height <= MOST)) {
      if (!last) { last = now; ring.style.borderRadius = Math.max(4, parseFloat(getComputedStyle(el).borderRadius) || 0) + 2 + "px"; if (!whole) document.body.append(ring); }
      else ring.classList.toggle("on", left > FADE);
      document.querySelector("#settingsPage .flash")?.classList.remove("flash");  // Settings' own mark for the same row
      const x = Math.max(box.left - 2, 1), y = Math.max(box.top - 2, 1);
      Object.assign(ring.style, { left: x + "px", top: y + "px", width: Math.min(box.right + 2, innerWidth - 1) - x + "px", height: Math.min(box.bottom + 2, innerHeight - 1) - y + "px" });
      left = hold() ? Math.max(left, AGAIN + FADE) : left - (now - last);
      last = now;
    } else if (last || now - began > WAIT) left = 0;  // its place was closed, or it never came
    if (left > 0) frame = requestAnimationFrame(draw); else { end(); done(last > 0); }
  };
  frame = requestAnimationFrame(draw);
  return end;
}
/** Marks the control `sel` until the next click or key. */
export function mark(sel: string): void { stop(); stop = glow(sel, () => false, () => {}); }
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
/** back: the look is over. stays: the person went on there. lost: there was nothing to see. */
export type Look = "back" | "stays" | "lost";
/** Opens the place and shows what is new there for a moment. Then it closes again what it opened, unless that is used. Gives back what breaks it off. */
export function look(place: Place, back: (how: Look) => void): () => void {
  const sel = place.spot, area = place.area ?? sel, rest = place.rest ?? area, began = performance.now(), was = place.on?.() === true;
  const within = (at: EventTarget | null, of = area): boolean => !place.whole && at instanceof Element && at.closest(of) !== null;
  let inside = false, tabbed = false;  // inside: the mouse is. tabbed: a place that takes the keyboard by itself isn't used yet
  const typing = (): boolean => tabbed && within(document.activeElement);
  const over = (e: PointerEvent): void => { inside = within(e.target, rest); }, out = (e: PointerEvent): void => { if (!e.relatedTarget) inside = false; };
  const drag = (e: DragEvent): void => { if (e.dataTransfer?.types.includes("Files")) end("stays"); };  // the two places to drop them show (Drop.tsx)
  const quit = (): void => { looks = null; unglow(); place.calm?.(); window.removeEventListener("pointermove", over, true); window.removeEventListener("pointerout", out, true); window.removeEventListener("dragover", drag, true); };
  const end = (how: Look): void => { quit(); try { if (how !== "stays" && !was) place.shut?.(); } finally { back(how); } };
  stop();
  held = true;
  if (place.name !== "Settings" && inSettings()) leaveSettings();
  place.open();
  const unglow = glow(sel, () => inside || typing(), (shown) => end(shown ? "back" : "lost"), place.whole);
  window.addEventListener("pointermove", over, true);
  window.addEventListener("pointerout", out, true);
  window.addEventListener("dragover", drag, true);
  looks = (e) => {
    const key = e instanceof KeyboardEvent ? e.key : "";
    if (/^(Shift|Control|Alt|Meta|AltGraph)$/.test(key)) return;
    if (key === "Tab" && typing()) return;
    const early = !key && performance.now() - began < TWICE;
    if (!early && (key ? typing() && key !== "Escape" : within(e.target))) { end("stays"); return; }
    e.preventDefault(); e.stopImmediatePropagation();
    dead = !key;
    if (early) return;
    if (key !== "Tab" || place.whole) { end("back"); return; }
    tabbed = true;
    const el = document.querySelector<HTMLElement>(sel);
    (el?.matches("button, a, input") ? el : el?.querySelector<HTMLElement>("button, a, input"))?.focus();
  };
  return quit;
}
