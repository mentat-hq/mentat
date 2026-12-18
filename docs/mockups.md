# UI mockups and the fidelity gate

Every state of the chat panel has a mockup: a picture of it drawn from the real panel code with the fake model
(`scripts/uicheck/run.mjs`). The mockups serve three purposes:

1. **A gallery to review.** One page with every state in dark and light at panel widths 300, 420 and 640 px.
   The person comments on a state there, and that feedback becomes the next change.
2. **The spec for the real thing.** In CI (job `real-vscode`) every state drawn in real VS Code is scored 0-100
   against its *approved* mockup. Under 90 fails the PR.
3. **A place to try ideas before building them.** A proposal is a recipe that draws a new idea over the real
   panel and shows up in the gallery marked "proposal".

## A state

A state is one `{"shot": "name"}` step of a recipe in `scripts/uicheck/recipes/` or `scripts/uicheck/real/`
(not `"real": true`, which needs Ollama). Its id is `<recipe>/<shot>`. To add a state, add a shot to a recipe or
write a new recipe; `host` steps can put the panel in any state the extension can send (see
`recipes/cards-and-errors.json`). `scripts/mockups/catalog.json` gives states a group and a readable name;
an unlisted recipe shows under "More".

The welcome quote is random, so both runners call `window.__mentat.pin()` after the panel loads (first quote
every time). Anything else random or time-based in a state lowers its perceptual score a little.

## The gallery

```bash
node scripts/mockups/build.mjs --out /tmp/mentat-gallery        # about 5 minutes, 3 recipes at a time
node scripts/mockups/build.mjs --only starters,model-menu        # just some recipes
node scripts/mockups/build.mjs --fidelity /tmp/fid/scores.json   # show fidelity scores too
```

Output: `index.html` and `img/*.webp` (one picture per state and theme, widths side by side). It is published
as a private claude.ai artifact (link in HANDOFF.md) and republished after UI changes: publish
`index.html` and every `img/*.webp` with the same `img/` paths. Needs Chrome or Chromium, python3 and Pillow.

## Proposals

`scripts/mockups/proposals/<name>.json` is a recipe with `"proposal": {"title", "about"}` and
`"inject": ["x.css", "x.js"]`: files drawn over the real panel once it loads (see `context-pane.*`). Proposals
are not tested in CI and have no fidelity score. Once the person approves one and it is built, delete the
proposal and add a real recipe for it.

## The fidelity gate

`scripts/real-vscode-ci.sh --regions` saves, at every shot, the panel picture and its **named regions**: every
visible element with an id, plus the class selectors in `scripts/mockups/regions.mjs` (messages, cards,
buttons, popovers, rail dots...), each with its box, text colour, background colour, border, font size and
text. Then `scripts/mockups/fidelity.mjs --real DIR`:

1. reads which commit each state was approved at (`scripts/mockups/approved.json`, `default` unless the state
   is listed),
2. checks that commit out in a temporary worktree and draws the same recipes headless from it, at the real
   panel's size and with the theme variables VS Code gave the real panel (so only mentat's code differs),
3. scores each state with `scripts/mockups/fidelity.py` and writes the table to the job summary.

### The score

Regions are paired by name (when a name repeats, the nearest box).

| Part | Weight | Measures | Full marks → zero |
|---|---|---|---|
| Structure | 35 | region instances on both sides ÷ (mockup instances + app-only instances) | all present |
| Layout | 30 | per pair, the worst edge offset (x, y, w, h), averaged | ≤ max(2 px, 2% of the region) → 10 px more |
| Style | 20 | per pair, the largest OKLab ΔE×100 of background, text and border colour, averaged | ≤ 2 → ≥ 12 |
| Perceptual | 15 | SSIM of the two panel pictures (grey, 8 px blocks) | ≥ 0.98 → ≤ 0.80 |

`match` is the weighted sum. **Defects** cap it: `cap = 100 − 5 × defects`, counting each distinct region name
once per kind:

- missing in the app, or only in the app
- moved (layout score under 0.5) or recoloured (style score under 0.5)
- clipped text (cut off without an ellipsis)
- text below WCAG AA contrast against what is behind it: 4.5:1, or 3:1 at 18 px+ or 14 px+ bold (opacity
  counted)
- the two panel pictures differ in size

**score = floor(min(match, cap))**. Gate: 90. Three defects fail a state whatever the averages say.

This follows the method of the person's other projects (jander `docs/FIDELITY.md`, olivaw
`docs/ui/fidelity.md`: 40 structure / 35 layout / 25 style, min with a quality cap) and fixes what let broken
screens pass there: a weighted average alone passes a screen missing a quarter of its regions, averaging hides
one badly broken region, fixed pixel tolerances ignore region size, only backgrounds were compared, and scores
were rounded before the gate. Regions that only some states show still have to be tagged (id or selector) to be
compared; the perceptual part catches some of what is untagged.

### When a state drops under 90

- The change was not meant to change that state: fix the code.
- The person asked for or approved the change: approve the new look, then push.
  ```bash
  git commit ...                                          # the UI change
  node scripts/mockups/approve.mjs model-menu/menu        # or a whole recipe: approve.mjs model-menu
  git commit scripts/mockups/approved.json -m "Approve the new model menu mockup"
  ```
  Say in the PR which states were re-approved and why. Never loosen the scorer or the gate to pass.
- A quality defect (contrast, clipped text) is a real flaw even if the mockup shares it: fix it.

Run it locally the same way CI does:

```bash
scripts/real-vscode-ci.sh --regions --out /tmp/rv
node scripts/mockups/fidelity.mjs --real /tmp/rv --out /tmp/rv/fidelity
```

Recipes CI cannot run in real VS Code (`"realSkip"`) have no fidelity score; their states are still in the
gallery.
