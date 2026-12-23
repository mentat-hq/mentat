# UI mockups and the fidelity gate

Every state of the chat panel has a mockup: a picture of it drawn from the real panel code with the fake model
(`scripts/uicheck/run.mjs`). The mockups serve three purposes:

1. **A gallery to review.** One page with every state in dark and light at panel widths 300, 420 and 640 px.
   The person comments on a state there, and that feedback becomes the next change.
2. **The spec for the real thing.** In CI (job `real-vscode`) every state drawn in real VS Code is scored 0-100
   against its *approved* mockup. Under 90 fails the PR.
3. **A place to try ideas before building them.** A proposal is a recipe that draws a new idea over the real
   panel and shows up in the gallery marked "proposal".

## Workflow & Roles

1. **Core tier (`Opus` / `Neon High`)** builds the proposal mockup (`scripts/mockups/proposals/<name>.{json,css,js}`).
2. **Frontier (`Fable` / `Carbon`)** reviews the mockup. The built UI is checked by the real VS Code run and the fidelity gate.
3. **User** approves the rendered proposal before `vscode-extension/` edits.
4. **`mentat` (local 12B)** fixes bugs inside existing approved mockups or submits proposal-only PRs (`needs-review`, auto-merge not armed), and is blocked by CI from editing `scripts/mockups/approved.json`.

## A state

A state is one `{"shot": "name"}` step of a recipe in `scripts/uicheck/recipes/` or `scripts/uicheck/real/`
(not `"real": true`, which needs a real model). Its id is `<recipe>/<shot>`. To add a state, add a shot to a recipe or
write a new recipe; `host` steps can put the panel in any state the extension can send (see
`recipes/cards-and-errors.json`). A recipe with `"engine": "real"` (the Settings tab, the view title: parts run.mjs's fake host has no copy of) is drawn in
real VS Code by `vscode-real-check.mjs` instead, one window at VS Code's default sidebar width; its `{"frame": "settings"}`
shots score the Settings page. `scripts/mockups/catalog.json` gives states a group and a readable name;
an unlisted recipe shows under "More".

The welcome quote is random, so both runners call `window.__mentat.pin()` after the panel loads (first quote
every time). Anything else random or time-based in a state (a clock, an animation frame) can move or recolour a region a little.

## The gallery

```bash
node scripts/mockups/build.mjs --out /tmp/mentat-gallery        # about 5 minutes, 3 recipes at a time
node scripts/mockups/build.mjs --only starters,model-menu        # just some recipes
node scripts/mockups/build.mjs --fidelity /tmp/fid/scores.json   # show fidelity scores too
```

Output: `index.html` and `img/*.webp` (one picture per state and theme, widths side by side). A strip under each picture names the
commit it was drawn from. It is published
as a private claude.ai artifact, https://claude.ai/artifact/BiizciY6yCt3ktBbS8KGKC (slug 56cec2b0-99f0-4fb3-b7c1-75e46d62569b), and republished after UI changes: publish
`index.html` and every `img/*.webp` with the same `img/` paths. Needs Chrome or Chromium, python3 and Pillow.

## Proposals

`scripts/mockups/proposals/<name>.json` is a recipe with `"proposal": {"title", "about"}` and
`"inject": ["x.css", "x.js"]`: files drawn over the real panel once it loads (see `context-pane.*`). Proposals
are not tested in CI and have no fidelity score. Once the person approves one and it is built, delete the
proposal and add a real recipe for it.

**What each side shows.** Today is what is shipped. Proposed starts from the approved designs below, also the ones not
built yet, and adds the new idea on top (add their files to `inject`). Never take an approved design out of Proposed to
make the two sides match: on Dec 22 2026 that hid the slim input the person had already chosen.

### Approved, not built yet

An entry goes in when the person approves a design and comes out in the PR that ships it.

| Design | Issue | Recipe in `scripts/mockups/proposals/` |
|---|---|---|
| Chat that talks while mentat works, with the message bar | #681, #674 | `conversation.json` |
| Worker view that matches the chat | #301 | `proposals/worker-thread.json` |
| Finished worker's line in the chat, with what it did | #570 | `proposals/worker-thread.json` (replaces the turn card) |
| One status icon, Overview in the worker's column | #293 | `proposals/worker-thread.json` |
| Full screen: left side, hide and show buttons | #762 | `proposals/full-screen.json` |

## The fidelity gate

`scripts/real-vscode-ci.sh --regions` saves, at every shot, the panel picture and its **named regions**: every
visible element with an id, plus the class selectors in `scripts/mockups/regions.mjs` (messages, cards,
buttons, popovers, rail dots...), each with its box, computed text, background and border colours (opacity up
the tree included), font size and text. Then `scripts/mockups/fidelity.mjs --real DIR`:

1. reads which commit each state was approved at (`scripts/mockups/approved.json`, `default` unless the state
   is listed),
2. if that commit's `vscode-extension/` is the same as the code under test, the real render *is* the approved
   look, so it is its own mockup and only quality defects can cost points;
3. otherwise checks the commit out in a temporary worktree and draws the same recipes from it in real VS Code
   (`--ext <worktree>/vscode-extension`, its own agent), on the same machine, so only mentat's code differs.
   In CI a mockup drawn by an earlier passing run is used again while its approval, recipe, drawing code, VS Code
   and runner image are the same and it still passes the gate (`--cache`). The rest is drawn.
   `--engine headless` draws them in headless Chromium instead (quicker, a little less like VS Code);
4. scores each state with `scripts/mockups/fidelity.py` and writes the table to the job summary.

### The score

The same formula as the person's other projects, jander (PR 27, `docs/FIDELITY.md` there) and olivaw, so a
score means the same everywhere. mentat measures regions from the DOM (computed boxes and colours) instead of
pixels. Regions are paired by name (when a name repeats, the nearest box).

| Part | Weight | Measures | Full marks → zero |
|---|---|---|---|
| Structure | 40 | paired regions ÷ (mockup regions + names only the app has) | all present |
| Layout | 35 | per pair, the worse axis: x/w offset against the region's width, y/h against its height | min(4, max(1, 10% of size)) px → min(24, max(6, 50% of size)) px |
| Style | 25 | per pair, the worst OKLab ΔE×100 of background and border (2 → 12) and, on one-line leaf regions (48 px or less, no region inside), text colour (3 → 15) | |

`match` is the weighted sum. **Defects** cap it: `cap = 100 − 5 × defects`, one per:

- mockup region missing in the app
- broken region: a pair whose layout or style mark is 0
- quality issue in the real render, even if the mockup shares it: clipped text (cut off without an ellipsis),
  or text below WCAG AA contrast against what is behind it (4.5:1, or 3:1 at 18 px+ or 14 px+ bold)

**score = min(match, cap)**, gated **unrounded** at 90 (89.96 fails and shows as 89.9). SSIM of the two panel
pictures is reported beside it, not scored.

Why this formula (a review of jander's first version, fixed in its PR 27): a weighted average alone passes a
screen missing a quarter of its regions, averaging hides one badly broken region, fixed pixel tolerances ignore
a region's size, and rounding passed 89.5. Defects in the cap fix the first two, size-relative tolerances the
third. Regions must be tagged (an id or a selector in `regions.mjs`) to be compared.

### Coverage: nothing ships without a mockup

The gate also fails when the panel has an element that no state shows. fidelity.mjs collects every id the
panel's code gives an element (`id="..."` in media/panel.html, `.id = "..."` in panel.js, chatview.js and
rail.js) and checks that each one is visible in at least one real state. A new button, chip, popover or view
therefore needs a recipe shot in scripts/uicheck/recipes/ (and so a gallery state and an approved mockup)
before it can merge. The few that real VS Code cannot drive are listed under `"exempt"` in catalog.json, each
with the reason; the summary notes exempt ids that left the code.

### Where the scores go

Every UI PR run of the real-vscode job writes:

- **Job summary**: the full table (state, score, structure, layout, style, SSIM, defects, worst region) and coverage.
- **Sticky PR comment** (`<!-- mentat-ui-fidelity -->`, edited in place each run): pass or fail, the states under
  the gate (or the lowest eight when all pass) with their worst region, and coverage.
- **Artifact** `real-vscode-screenshots`: every real render, `fidelity/mockups/`, `fidelity/scores.json`, and
  `fidelity/side-by-side/<state>.png` (mockup | actual | diff, changed pixels in ember) for each state under the gate.
- **History**: each UI merge to main appends one JSON line (sha, time, pass count, min, mean, every state's
  score, uncovered ids) to `scores.jsonl` on the `fidelity-history` branch, since main itself is PR-only:
  `git fetch origin fidelity-history && git show FETCH_HEAD:scores.jsonl`.

### Stacked UI pull requests

Open the second one only after the first has merged, then move it with `git rebase --onto origin/main <first
branch>`. Opened earlier, its pictures are drawn on a main without the first piece, and it goes red for nothing.

### When a state drops under 90

- The change was not meant to change that state: fix the code.
- The person asked for or approved the change: approve the new look, then push.
  ```bash
  git commit ...                                          # the UI change
  node scripts/mockups/approve.mjs model-menu/menu        # or a whole recipe: approve.mjs model-menu
  git commit scripts/mockups/approved.json -m "Approve the new model menu mockup"
  ```
  Main approved other states meanwhile, and approved.json conflicts in your merge or rebase? Keep both sides
  with `node scripts/mockups/approve.mjs --resolve`. It stops if both approved the same state differently.
  Say in the PR which states were re-approved and why. Never loosen the scorer or the gate to pass.
- A quality defect (contrast, clipped text) is a real flaw even if the mockup shares it: fix it.

Run it locally the same way CI does:

```bash
scripts/real-vscode-ci.sh --regions --out /tmp/rv
node scripts/mockups/fidelity.mjs --real /tmp/rv --out /tmp/rv/fidelity
```

Recipes CI cannot run in real VS Code (`"realSkip"`) have no fidelity score; their states are still in the
gallery.
