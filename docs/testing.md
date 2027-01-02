# How to test

## Order: cheapest check first
Every test starts from the latest main. Before any experiment write its kill rule, the one result that ends it, and an end date.
Grade runs as they finish and stop once the rest can't change the decision. It ends on by default or deleted, with a line in
[switch-graveyard.md](switch-graveyard.md).

1. **Seconds:** compile, ruff, `scripts/ci_guards.py`, `node --check`, webcheck. Stop at the first failure.
2. **Python tests** (about 90 s): run them all without `-x`, then fix every failure at once.
3. **UI changes:** recipes of the changed area, dark and light, with `--regions --out DIR`. On red, fix and rerun only that one.
   The score against approved mockups (`scripts/mockups/fidelity.mjs`) is paused: [mockups.md](mockups.md#the-fidelity-gate).
4. **Push:** CI runs everything once, so don't run every recipe by hand first. Start the fix at the first red
   job, push when the others have finished (one red UI run often holds several failures), and always within 60 minutes of the
   first red, or `pr_watch.py` closes the PR.
### A broken machine says nothing about the idea
A part of a test that got no result because its machines broke has no score: not a fail, not a drop. It may be started again by hand while
the test's own money and end date allow. If they run out first, the idea is dropped as not affordable, and the write-up says "no verdict
(hardware)".

Model benchmarks and experiments: the [fail-fast ladder](self-hosting-benchmark.md#fail-fast-ladder-how-an-idea-earns-on-dec-23).

## Commands

- Try changes without committing: `uv run mentat web` in a project. Stop the mentat you use first (`systemctl --user stop mentat`),
  or it opens that one's page.
- Every change: `uv run --group dev pytest -q`; `node scripts/webcheck.mjs` (the page's scripts, controls and tips). CI runs the same.
- The page: `npm ci --ignore-scripts --prefix ui` once, `node ui/build.mjs` after a change in `ui/src`, then
  `node scripts/uicheck/run.mjs scripts/uicheck/recipes/*.json` (headless Chromium, fake model, dark and
  light; PASS/FAIL, exit 1 on failure). Fuzz: `node scripts/uicheck/fuzz.mjs --seed 42 --actions 8
  --theme dark,light`. Pixel baselines: `scripts/uicheck/pngdiff.py`, approve with
  `node scripts/uicheck/approve.mjs`. Turn a saved session into a recipe:
  `python3 scripts/uicheck/replay.py SESSION.json -o recipe.json`.
  These checks can't reach your desktop: no notices, no windows (`homeEnv()` in `scripts/uicheck/engine_env.mjs`).
- Mockups and UI fidelity (docs/mockups.md): every recipe shot is a UI state, to be scored 0-100 against its
  approved mockup (scripts/mockups/approved.json), and under 90 fails. Paused since the page left VS Code. The current design
  of every screen: https://claude.ai/artifact/BiizciY6yCt3ktBbS8KGKC (how it is made: docs/mockups.md).
- mentat web as a person has it (door, key, policy, reload): `node scripts/uicheck/page.mjs`. CI runs it.
- The Snowflake sign-in on the page with a real account, by hand: `node scripts/uicheck/page_snowflake.mjs`
  ([what it needs](../handoff.d/snowflake-page-check.md)).
- The model server's log: `~/.local/share/mentat/engine/server.log`.

- Windows Terminal with WSL (picture paste): CI job `WSL terminal` presses the real keys on a GitHub Windows machine, about 2
  minutes, no laptop. By hand: Actions > WSL terminal > Run workflow. Not covered: dragging a file in, other keyboard layouts.
- The full setup on a fresh Windows PC: CI job `WSL setup` installs Ubuntu, the engine and the smallest model on a GitHub
  Windows machine, then runs doctor on both sides, about 4 minutes. By hand: Actions > WSL setup > Run workflow.

## Try a PR
`mentat try N|main` installs a pull request in a venv of its own (devchannel.py) and opens its page beside yours, until Ctrl+C.
`mentat try --list` shows the green ones. Your own mentat stays as it is. The same in the page: Settings, App, Try a PR (webtry.py),
where the tried one opens on `~/mentat-dev-demo` and runs until you press stop there or your own page ends.
