# How to test

## Order: cheapest check first
Every test starts from the latest main. Before any experiment write its kill rule, the one result that ends it, and an end date.
Grade runs as they finish and stop once the rest can't change the decision. It ends on by default or deleted, with a line in
[switch-graveyard.md](switch-graveyard.md).

1. **Seconds:** compile, ruff, `scripts/ci_guards.py`, `node --check`, webcheck. Stop at the first failure.
2. **Python tests** (about 90 s): run them all without `-x`, then fix every failure at once.
3. **UI changes:** recipes of the changed area, headless and dark. Then real VS Code with `--regions` and
   `scripts/mockups/fidelity.mjs --real DIR --gate 90` for changed states. On red, fix and rerun only that one.
4. **Push:** CI runs everything once, so don't run the full real VS Code set by hand first. Start the fix at the first red
   job, push when the others have finished (one red UI run often holds several failures), and always within 10 minutes of the
   first red, or `pr_watch.py` closes the PR.
5. **Your own PC with `--my-profile`** (your settings and theme): once, on the commit that is green.

### A broken machine says nothing about the idea
A part of a test that got no result because its machines broke has no score: not a fail, not a drop. It may be started again by hand while
the test's own money and end date allow. If they run out first, the idea is dropped as not affordable, and the write-up says "no verdict
(hardware)".

Model benchmarks and experiments: the [fail-fast ladder](self-hosting-benchmark.md#fail-fast-ladder-how-an-idea-earns-on-dec-23).

## Commands

- Try changes without committing: F5 ("Run mentat extension") runs vscode-extension/ and the agent
  from src/ in ~/mentat-demo (menu says "dev"). Or `python3 scripts/build_vsix.py --try`, then reload the window.
- Every change: `uv run --group dev pytest -q`; `node --check vscode-extension/extension.js`;
  `node scripts/webcheck.mjs vscode-extension/extension.js` (evaluates the webview template, catches
  escaping bugs node --check misses). CI runs the same.
- Extension changes: `python3 scripts/build_vsix.py --install` to try it in your VS Code (nothing to
  commit), then
  `node scripts/uicheck/run.mjs scripts/uicheck/recipes/*.json` (headless Chromium, fake model, dark and
  light; PASS/FAIL, exit 1 on failure). Fuzz: `node scripts/uicheck/fuzz.mjs --seed 42 --actions 8
  --theme dark,light`. Pixel baselines: `scripts/uicheck/pngdiff.py`, approve with
  `node scripts/uicheck/approve.mjs`. Turn a saved session into a recipe:
  `python3 scripts/uicheck/replay.py SESSION.json -o recipe.json`.
- Mockups and UI fidelity (docs/mockups.md): every recipe shot is a UI state. CI real-vscode, started by hand, scores each one
  0-100 against its approved mockup (scripts/mockups/approved.json) and fails under 90. The current design
  of every screen: https://claude.ai/artifact/BiizciY6yCt3ktBbS8KGKC (how it is made: docs/mockups.md).
- Real VS Code (any UI change, and to reproduce a bug seen in VS Code):
  `node scripts/vscode-real-check.mjs RECIPE.json [--installed|--vsix F|--ext DIR] [--theme dark,light]`
  (final check of a UI PR: add `--my-profile` for the person's own settings/theme/extensions/scaling;
  `--show` to watch the window)
  runs a uicheck recipe in a sandboxed, headless VS Code at 1x (own profile, fake model), prints
  measurements and screenshot paths, tears down. `open` / `eval JS` / `shot NAME --crop SEL --zoom 8` /
  `measure SEL` / `stop` explore step by step. Docs: docs/real-vscode-testing.md. Example:
  scripts/uicheck/real/rail-end-dot.json. It replaces the old serve-web + ~/.cache/mentat-qtest/cdp*.mjs loop.
  CI (workflow real-vscode, only by hand since Dec 26 2026, start it on main: a red run closes the PR of its branch) runs `scripts/real-vscode-ci.sh`: every recipe in
  scripts/uicheck/{recipes,real} except `"real": true` and `"realSkip": "why"`, dark and light;
  screenshots are the run's `real-vscode-screenshots` artifact. Run the same script locally to reproduce.
  The model server's log: `~/.local/share/mentat/engine/server.log`.

- Windows Terminal with WSL (picture paste): CI job `WSL terminal` presses the real keys on a GitHub Windows machine, about 2
  minutes, no laptop. By hand: Actions > WSL terminal > Run workflow. Not covered: dragging a file in, other keyboard layouts.
- The full setup on a fresh Windows PC: CI job `WSL setup` installs Ubuntu, VS Code, the engine and the smallest model on a GitHub
  Windows machine, then runs doctor on both sides, about 4 minutes. By hand: Actions > WSL setup > Run workflow.

## Try a PR
Menu "Try PR" / `mentat try N|main`: a green PR into VS Code profile "mentat dev" (own venv
and extension id, devchannel.py); prod untouched. Dev Update = back to main.
