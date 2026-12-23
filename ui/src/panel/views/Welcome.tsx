import { createStore, flush, Show } from "solid-js";
import { clearLog } from "../chat";
import type { Ev } from "../events";
import { post } from "../host";
import { MENTAT_QUOTES, pickQuote } from "../quotes";
import { put, s } from "../store";
import { fitInput, syncHint, wrap } from "./Composer";
import { chat } from "./Log";

// The start screen: the logo, the ghost beside it, the line under the wordmark, and the slide on the first message.

interface Note { text: string; worm: boolean; folders: string[] }
// ghost follows s.incognito, but only once the line's room is held (see hold).
const [w, setW] = createStore<{ quote: string; ghost: boolean; note: Note | null; height: string; width: string }>({ quote: "", ghost: false, note: null, height: "", width: "" });
type State = typeof w;
function set(change: (x: State) => void): void { setW((x) => { change(x); }); flush(); }
const line = () => (w.ghost ? "Nothing in this chat is saved." : w.quote);
let box: HTMLElement | undefined, sub: HTMLElement | undefined, logo: SVGSVGElement | undefined;

/** The line under the wordmark keeps the room of its first text, so another text there (ghost, a mode notice) never
 *  moves the logo: its height where it is under the wordmark, its width (panel.css --sub-w) where it is beside it. */
function hold(): void {
  if (!box || !sub || w.height) return;
  const height = sub.offsetHeight + "px", width = getComputedStyle(box).flexDirection === "row" ? sub.getBoundingClientRect().width + "px" : "";
  set((x) => { x.height = height; x.width = width; });
}

// The logo starts as </> and makes a half turn into itself (panel.css): once when mentat loads, once per new chat, and
// on hover, again after LOGO_REST while the pointer stays. In a ghost chat the ghost haunts it: once when ghost turns on,
// after the half turn, and on hover. Reduced motion (the system's, or VS Code's own setting) gets a fade instead, and
// no repeat.
const LOGO_REST = 3000;
const lessMotion = () => document.body.classList.contains("vscode-reduce-motion") || matchMedia("(prefers-reduced-motion: reduce)").matches;
let resting = 0, plays = 0;
function playLogo(hover: boolean): void {
  if (!logo?.isConnected || logo.dataset.play) return;
  clearTimeout(resting);
  plays++;
  const calm = lessMotion();
  if (calm) runLogo(hover ? "fade-hover" : w.ghost ? "haunt-fade" : "fade");
  else runLogo((w.ghost ? "haunt" : "turn") + (hover ? "-hover" : ""));
}
/** Plays what panel.css has for this name, the ghost beside the logo included, then goes back to rest. A half turn that
 *  runs already goes on when the new name has it too. */
function runLogo(play: string): void {
  const it = logo, slot = it?.parentElement;
  if (!it || !slot) return;
  it.dataset.play = play;
  void Promise.allSettled(slot.getAnimations({ subtree: true }).map((a) => a.finished)).then(() => {
    if (it.dataset.play !== play) return;  // ghost was switched meanwhile
    delete it.dataset.play;
    if (!lessMotion()) resting = window.setTimeout(() => { if (slot.matches(":hover")) playLogo(true); }, LOGO_REST);
  });
}
/** For __mentat: is the logo moving, and how often did it play. */
export const logoPlaying = (): boolean => !!logo?.isConnected && !!logo.dataset.play;
export const logoPlays = (): number => plays;

const Sigil = () => <svg ref={(e) => { logo = e; }} class="w-sigil" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="butt">
  <g class="lg-turn"><g transform="rotate(-45 12 12)"><path class="lg-a" d="M22 7 H10 Q7 7 7 10 V17" /><path class="lg-b" d="M2 17 H14 Q17 17 17 14 V7" /></g><path class="lg-slash" pathLength="1" d="M14 4.5 10 19.5" /></g>
  <g class="lg-code"><g transform="rotate(-45 12 12)" stroke-dasharray="0 7.4 14 40"><path transform="translate(-2.1 -2.1)" d="M22 7 H10 Q7 7 7 10 V17" /><path transform="translate(2.1 2.1)" d="M2 17 H14 Q17 17 17 14 V7" /></g><path d="M14 4.5 10 19.5" /></g>
</svg>;
// A ghost chat is still mentat: the logo and wordmark stay. A small ghost haunts the logo, then stays at its corner as
// a badge, and the line under the wordmark says what it means.
const Ghost = () => <svg class="w-ghost" aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round">
  <path d="M2.5 14V7.5a5.5 5.5 0 0 1 11 0V14c-.9.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0-.85.9-1.9.9-2.75 0z" fill="currentColor" fill-opacity=".16" />
  <ellipse cx="6" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none" /><ellipse cx="10" cy="7.6" rx="1" ry="1.3" fill="currentColor" stroke="none" />
</svg>;
const Worm = () => <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round">
  <path d="M.8 15h1.4M6.2 15h9" stroke-width="1.3" /><path d="M3.5 15C3.5 8 6 4 10 3.2" stroke-width="3" /><path d="M10 3.2 14.6 1.4M10 3.2l3.8 3" stroke-width="2.2" />
</svg>;
export const WelcomeBox = () => <div ref={(e) => { box = e; }} class={["welcome", { ghost: w.ghost }]}>
  <span class="w-sigil-slot" onPointerEnter={() => playLogo(true)}><Sigil /><Ghost /></span>
  <div class="welcome-title">mentat</div>
  <div ref={(e) => { sub = e; }} class={["welcome-sub", { note: !!w.note, worm: !!w.note?.worm }]} role={w.note ? "status" : undefined} data-tip={w.note?.folders.join("\n") || undefined}
    style={{ "min-height": w.height || undefined, "--sub-w": w.width || undefined }}>
    <Show when={w.note} fallback={line()}>{(n) => <><Show when={n().worm}><Worm /></Show><span>{n().text}</span></>}</Show>
  </div>
</div>;

/** fresh: mentat just loaded or a new chat was opened (not a redraw), so the logo plays. */
export function showWelcome(fresh: boolean): void {
  if (s.log.length) clearLog();
  if (s.welcome) paintWelcomeGhost();  // already on screen: its quote stays and a playing logo is not cut
  else {
    for (const a of wrap.getAnimations()) a.cancel();  // a new chat right after the first message
    for (const e of document.querySelectorAll(".welcome.leaving")) e.remove();
    set((x) => { x.quote = pickQuote(); x.ghost = s.incognito; x.note = null; x.height = x.width = ""; });
    put((x) => { x.welcome = true; });
  }
  syncHint();
  fitInput();
  chat.syncJump();
  post({ type: "list_sessions" });
  post({ type: "get_starters" });
  if (fresh) playLogo(false);
}
export function clearWelcome(): void {
  if (!s.welcome) return;
  clearTimeout(noteTimer);
  put((x) => { x.welcome = false; });
  syncHint();
  fitInput();
}
/** The first message: the input slides from the middle to the bottom while the logo and its line fade where they are.
 *  The one movement on this screen (issue 721), and none with reduced motion. */
export function leaveWelcome(): void {
  if (!s.welcome || !box || lessMotion()) { clearWelcome(); return; }
  const at = box.getBoundingClientRect(), from = wrap.getBoundingClientRect().top, opacity = getComputedStyle(box).opacity;
  const copy = box.cloneNode(true);  // the view's own box goes with the chat's first message
  clearWelcome();
  const dy = from - wrap.getBoundingClientRect().top;
  if (!dy || !(copy instanceof HTMLElement)) return;
  const timing = { duration: 200, easing: "ease-out" };
  wrap.animate([{ transform: "translateY(" + dy + "px)" }, { transform: "none" }], timing);
  copy.querySelector("[data-play]")?.removeAttribute("data-play");
  copy.classList.add("leaving");
  Object.assign(copy.style, { left: at.left + "px", top: at.top + "px", width: at.width + "px", height: at.height + "px" });
  document.body.append(copy);
  void copy.animate([{ opacity }, { opacity: 0 }], timing).finished.catch(() => {}).then(() => copy.remove());
}

let noteTimer = 0;
/** A short mode notice: it takes the tagline's place (same height, one line), then the quote comes back. Nothing moves
 *  and nothing is added to the chat. */
export function flashWelcomeNote(ev: Ev<"mode_note">): void {
  if (!s.welcome) return;
  clearTimeout(noteTimer);
  hold();
  set((x) => { x.note = { text: ev.text || "", worm: ev.mode === "shai-hulud", folders: ev.folders ?? [] }; });
  noteTimer = window.setTimeout(() => set((x) => { x.note = null; }), 3500);
}
/** Incognito changed: the ghost beside the logo and the line under the wordmark. */
export function paintWelcomeGhost(): void {
  if (!s.welcome || w.ghost === s.incognito) return;
  if (!w.note) hold();
  set((x) => { x.ghost = s.incognito; });
  const now = logo?.dataset.play;
  if (!now) { if (w.ghost) playLogo(false); }
  else if (w.ghost) runLogo(lessMotion() ? "haunt-fade" : "haunt");
  else runLogo(lessMotion() ? "fade" : "turn");  // the ghost is gone: a first half turn ends, the rest stops at once
}
/** __mentat.pin(): the first quote, at its own height. */
export function pinWelcome(): void {
  set((x) => { x.quote = MENTAT_QUOTES[0] ?? ""; if (!x.note) x.height = x.width = ""; });
}
export function mountWelcome(): void { showWelcome(true); }
