# UI mockups and the fidelity gate

Every state of mentat's page has a mockup: a picture of it drawn from the real page with the fake model
(`scripts/uicheck/run.mjs`). The mockups serve two purposes:

1. **The spec for the real thing.** Every state is scored 0-100 against its *approved* mockup, by hand before a UI pull
   request. Under 90 fails.
2. **A place to try ideas before building them.** A proposal is a recipe that draws a new idea over the real
   page.

The pictures the person looks at are kept in [one place](#the-one-place-for-pictures).

## Workflow & Roles

1. **Core tier (`Opus` / `Neon High`)** builds the proposal mockup (`scripts/mockups/proposals/<name>.{json,css,js}`).
2. **Frontier (`Fable` / `Carbon`)** reviews the mockup. The built UI is checked by its recipes, and by the fidelity gate once it runs again.
3. **User** approves the rendered proposal before `ui/` or `src/mentat/page/` edits.
4. **`mentat`** fixes bugs inside existing approved mockups or submits proposal-only PRs (`needs-review`, auto-merge not armed), and is blocked by CI from editing `scripts/mockups/approved.json`.

## A state

A state is one `{"shot": "name"}` step of a recipe in `scripts/uicheck/recipes/`. Its id is `<recipe>/<shot>`. To add a state, add a shot to a recipe or
write a new recipe; `host` steps can put the page in any state mentat can send (see
`recipes/cards-and-errors.json`).

The live line's quote is random, so the runner calls `window.__mentat.pin()` after the page loads (first quote
every time). Anything else random or time-based in a state (a clock, an animation frame) can move or recolour a region a little.

## The one place for pictures

The current design of every screen is on one private page, https://claude.ai/artifact/BiizciY6yCt3ktBbS8KGKC. It is made from
the project's shared folder, `/mnt/project-files/mentat-ui/current/` (in Claude's cloud threads, not in this repo):

- `list.json` names every screen and says if it is in mentat, coming (approved, not built) or a new idea.
- `img/` has the pictures, whole windows drawn from one build that holds every approved piece.
- `README.md` says how to draw and update them.

Whatever is replaced or turned down goes to `mentat-ui/rejected/`, next to it.

- Show the person only pictures from `current/`, and open each one before you send it.
- A new design starts from the picture in `current/` and joins the list as "new idea" before the person sees it. Once
  approved, it is "coming".
- When the PR that ships a design merges, its thread sets the entry in `list.json` to "in mentat", with a new picture if it
  looks different. That folder is outside the repo, so no PR does it.

## Proposals

`scripts/mockups/proposals/<name>.json` is a recipe with
`"inject": ["x.css", "x.js"]`: files drawn over the real page once it loads (see `conversation.*`; draw it with `node scripts/uicheck/run.mjs FILE --out DIR`). Proposals
are not tested in CI and have no fidelity score. Once the person approves one and it is built, delete the
proposal and add a real recipe for it.

**What each side shows.** Today is what is shipped. Proposed starts from the approved designs below, also the ones not
built yet, and adds the new idea on top (add their files to `inject`). Never take an approved design out of Proposed to
make the two sides match: on Dec 22 2026 that hid the slim input the person had already chosen.

### Approved, not built yet

Every approved design is "coming" in `list.json`. This table has those with a recipe in the repo, until the PR that ships them.

| Design | Issue | Recipe in `scripts/mockups/proposals/` |
|---|---|---|
| Chat that talks while mentat works, with the message bar | #681, #674 | `conversation.json` |

## The fidelity gate

`scripts/uicheck/run.mjs --regions` saves, at every shot, the picture and its **named regions**: every
visible element with an id, plus the class selectors in `scripts/mockups/regions.mjs` (messages, cards,
buttons, popovers, rail dots...), each with its box, computed text, background and border colours (opacity up
the tree included), font size and text. Then `scripts/mockups/fidelity.mjs --real DIR`:

1. reads which commit each state was approved at (`scripts/mockups/approved.json`, `default` unless the state
   is listed),
2. if that commit's page is the same as the code under test, the picture *is* the approved
   look, so it is its own mockup and only quality defects can cost points;
3. otherwise checks the commit out in a temporary worktree and draws the same recipes from it, on the same machine, so only
   mentat's code differs;
4. scores each state with `scripts/mockups/fidelity.py` and writes the table to `summary.md`.

The commits in `approved.json` are from before the page left VS Code (December 2026) and can't be drawn any more. The gate
starts again once the person has approved the page's look there, in a pull request of its own.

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

The gate also fails when the page has an element that no state shows. fidelity.mjs collects every id the
page's code gives an element (`id="..."` in media/panel.html, `id=` in ui/src and
rail.js) and checks that each one is visible in at least one state. A new button, chip, popover or view
therefore needs a recipe shot in scripts/uicheck/recipes/ (and so an approved mockup)
before it can merge. The few that no recipe can show are listed under `"exempt"` in catalog.json, each
with the reason; the summary notes exempt ids that left the code.

### Where the scores go

In the folder given with `--out`: `summary.md` (state, score, structure, layout, style, SSIM, defects, worst region, and coverage),
`scores.json`, `mockups/`, and `side-by-side/<state>.png` (mockup | actual | the actual screen with each changed area outlined) for each
state under the gate. Quote the score in the pull request.

### Stacked UI pull requests

Open the second one only after the first has merged, then move it with `git rebase --onto origin/main <first
branch>`. Opened earlier, its pictures are drawn on a main without the first piece, and it goes red for nothing.

### When a state drops under 90

- The change was not meant to change that state: fix the code.
- The person asked for or approved the change: approve the new look, then push.
  ```bash
  git commit ...                                          # the UI change
  node scripts/mockups/approve.mjs attach-menu/menu       # or a whole recipe: approve.mjs attach-menu
  git commit scripts/mockups/approved.json -m "Approve the new model menu mockup"
  ```
  Main approved other states meanwhile, and approved.json conflicts in your merge or rebase? Keep both sides
  with `node scripts/mockups/approve.mjs --resolve`. It stops if both approved the same state differently.
  Say in the PR which states were re-approved and why. Never loosen the scorer or the gate to pass.
- A quality defect (contrast, clipped text) is a real flaw even if the mockup shares it: fix it.

Run it:

```bash
node scripts/uicheck/run.mjs scripts/uicheck/recipes/*.json --regions --out /tmp/states
node scripts/mockups/fidelity.mjs --real /tmp/states --out /tmp/fidelity
```
