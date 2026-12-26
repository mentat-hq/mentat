// Inputs to VS Code itself come at a person's pace, at least 400 ms apart. VS Code drops faster ones: a second click on an
// activity bar icon within 300 ms, and an Escape before its next look (every 250 ms) at which page has the keyboard.
// This only spaces one input from the next: a key after a step that moves the keyboard (click, js, host) needs a pause of its own.
// The first input never waits, and the time counts from the last input, not from when mentat is ready: a mentat that is
// slow at the start must still fail its check (#1327). A recipe or step that tests fast typing says "pace": false.
export const PACE_MS = 400;
const INPUTS = ["workbench", "key", "insert", "command", "reloadWindow"];

export function pacer(recipe) {
  let last = 0;
  return {
    /** How long to wait before this step. */
    wait: (step, now = Date.now()) => recipe.pace === false || step.pace === false || !INPUTS.some((k) => k in step) ? 0 : Math.max(0, last + PACE_MS - now),
    /** The step is done. A click that a check's own script makes counts too. */
    done(step, now = Date.now()) { if (INPUTS.some((k) => k in step) || /\.click\(/.test(step.workbenchAssert || "")) last = now; },
  };
}
