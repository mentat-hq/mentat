import type { JSX } from "@solidjs/web";
import { LogoShapes } from "../../shared/chat/Logo";
import { lessMotion } from "../../shared/dom";

// The logo that plays: on the start screen and on an empty Overview. It starts as </> and makes a half turn into itself
// (panel.css), then rests. On hover it plays again, and again after LOGO_REST while the pointer stays. Reduced motion (the
// system's, or VS Code's own setting) gets a fade instead, and no repeat.
const LOGO_REST = 3000;

export interface Sigil { view: () => JSX.Element; play: (hover: boolean) => void; run: (name: string) => void; name: () => string | undefined; plays: () => number }
/** pick: the name of what plays, when it isn't the plain turn. */
export function sigil(pick = (hover: boolean, calm: boolean): string => (calm ? "fade" : "turn") + (hover ? "-hover" : "")): Sigil {
  let logo: SVGSVGElement | undefined, resting = 0, plays = 0;
  function play(hover: boolean): void {
    if (!logo?.isConnected || logo.dataset.play) return;
    clearTimeout(resting);
    plays++;
    run(pick(hover, lessMotion()));
  }
  /** Plays what panel.css has for this name, what stands beside the logo included, then goes back to rest. A half turn that
   *  runs already goes on when the new name has it too. */
  function run(name: string): void {
    const it = logo, slot = it?.parentElement;
    if (!it || !slot) return;
    it.dataset.play = name;
    void Promise.allSettled(slot.getAnimations({ subtree: true }).map((a) => a.finished)).then(() => {
      if (it.dataset.play !== name) return;  // another one started meanwhile
      delete it.dataset.play;
      if (!lessMotion()) resting = window.setTimeout(() => { if (slot.matches(":hover")) play(true); }, LOGO_REST);
    });
  }
  const view = () => <svg ref={(e) => { logo = e; }} class="w-sigil" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="butt">
    <LogoShapes />
  </svg>;
  return { view, play, run, name: () => (logo?.isConnected ? logo.dataset.play : undefined), plays: () => plays };
}
