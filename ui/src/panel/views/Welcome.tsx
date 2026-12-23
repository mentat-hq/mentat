import { post } from "../host";
import { pickQuote } from "../quotes";
import type { Ev } from "../events";
import { put, s } from "../store";
import { clearLog } from "../chat";
import { fitInput, syncHint } from "./Composer";
import { chat } from "./Log";

// STUB, lane B: the start screen (logo, ghost, note, the slide on the first message).
let quote = "";
export const WelcomeBox = () => <div class="welcome"><div class="welcome-title">mentat</div><div class="welcome-sub">{quote}</div></div>;

/** fresh: mentat just loaded or a new chat was opened (not a redraw), so the logo plays. */
export function showWelcome(_fresh: boolean): void {
  clearLog();
  if (!s.welcome) { quote = pickQuote(); put((x) => { x.welcome = true; }); }
  syncHint();
  fitInput();
  chat.syncJump();
  post({ type: "list_sessions" });
  post({ type: "get_starters" });
}
export function clearWelcome(): void {
  if (!s.welcome) return;
  put((x) => { x.welcome = false; });
  syncHint();
  fitInput();
}
/** The first message: the input slides down while the logo fades. */
export function leaveWelcome(): void { clearWelcome(); }
export function flashWelcomeNote(_ev: Ev<"mode_note">): void {}
/** Incognito changed: the ghost beside the logo and the line under the wordmark. */
export function paintWelcomeGhost(): void {}
/** __mentat.pin(): the first quote, at its own height. */
export function pinWelcome(): void {}
/** For __mentat: is the logo moving, and how often did it play. */
export const logoPlaying = (): boolean => false;
export const logoPlays = (): number => 0;
export function mountWelcome(): void { showWelcome(true); }
