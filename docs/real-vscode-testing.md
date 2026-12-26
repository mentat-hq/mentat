# Testing the extension in real VS Code

`scripts/uicheck/run.mjs` tests the panel in headless Chromium with a fake VS Code host. It is fast and runs
in CI, but it is not VS Code: the fonts, theme, sidebar, webview iframe and extension host are imitations.
Some bugs only show in the real thing (PR 163: the newest rail dot was cut 1px flat only inside VS Code).

`scripts/vscode-real-check.mjs` runs the same recipes inside a real VS Code desktop window: headless (no
window appears), at devicePixelRatio 1, with a throwaway profile, workspace and extensions folder, and the
fake model from `scripts/uicheck/fake_ollama.py`. It saves screenshots and pixel measurements, then shuts
everything down. Your own VS Code, profile and installed extensions are not touched.

Use it for any UI change before calling it done, and to reproduce a UI bug someone saw in VS Code.

**Done means two runs pass:** the everyday headless run (clean profile, 1x), then a final run with
`--my-profile`, which adds the person's own setup. Quote both PASS/FAIL lines in the PR.

Needs: VS Code (the Electron binary, e.g. `/usr/share/code/code`; set `MENTAT_VSCODE` if elsewhere,
in a cloud container to `usr/share/code/code` of the unpacked `.deb` from packages.microsoft.com),
Node 22+, python3. Pillow is optional (only for `zoom`). One run takes about 10 s.
`--my-profile` needs the person's own machine, so a cloud container can only do the first run.

## Run a recipe

```bash
node scripts/vscode-real-check.mjs scripts/uicheck/real/rail-end-dot.json
```

Output (plain lines, then exit code 0 if all passed, 1 if not):

```
RUN rail-end-dot (dark)
   VS Code 1.151.0, source .../vscode-extension, panel 298x699 at devicePixelRatio 1
   measure rail-box: [[56,296,64,389]]
   measure active-dot: [[56,378,64,386]]
   shot /tmp/mentat-real-check/rail-end-dot-dark-window.png
   shot /tmp/mentat-real-check/rail-end-dot-dark-rail.png /tmp/mentat-real-check/rail-end-dot-dark-rail-x8.png (crop at 44,284 32x117)
PASS rail-end-dot (dark)
1/1 passed. Screenshots and report.json in /tmp/mentat-real-check
```

Measurements are `[left, top, right, bottom]` in window pixels at 1x, so they match the screenshot.
`report.json` in the output folder has every failure, shot and measurement.

Any recipe in `scripts/uicheck/recipes/` also runs here. Options:

| Option | Meaning |
|---|---|
| (none) | load this checkout's `vscode-extension/`, agent from this checkout's `src/` |
| `--installed` | load the installed mentat extension (`~/.vscode/extensions`), agent = installed `mentat` CLI |
| `--vsix FILE` | load a built .vsix, e.g. `dist/mentat-agent.vsix` |
| `--ext DIR` | load any extension folder (e.g. an old copy, to show a bug before a fix) |
| `--theme dark,light` | Default Dark Modern / Default Light Modern (default: dark) |
| `--sidebar 500` or `--sidebar 0,420` | drag the sidebar to 500 px (instead of recipe `"width"`); a list runs each width (0 = 298 px of panel, the width approved pictures are drawn at; with `--my-profile`, VS Code's own) |
| recipe `"sidebar": 170` | that recipe always runs at 170 px (the phone layout), whatever `--sidebar` says |
| `--size 1280x800` | window size |
| `--setting k=v` | a VS Code setting, e.g. `--setting mentat.railStyle='"dots"'` |
| `--out DIR` | output folder (default `/tmp/mentat-real-check`) |
| `--my-profile` | your own setup: a throwaway copy of your VS Code settings, keybindings, snippets and extensions, your theme (unless `--theme` is given) and your display scaling |
| `--show` | show the window on the desktop so you can watch it (`--visible` is the same) |
| `--regions` | at every full shot also save the panel alone (`*.panel.png`) and its named regions (`*.regions.json`), for the fidelity score (docs/mockups.md) |
| `--scale N` | device scale factor (default 1; with `--my-profile`, your display's) |

## Sharing the machine

Each real VS Code costs about 0.5 GB, and several threads run checks at once. On Dec 17 about 117 launches in
an hour filled RAM and swap and froze the PC. So `open` and recipe runs first take one of
`MENTAT_REAL_MAX` (default 2) slots in `~/.cache/mentat/real-vscode-slots`, shared by every checkout, and
wait for `MENTAT_REAL_MIN_FREE_GB` (default 4) of free RAM. With swap over 90% full they want twice that. Sandboxes go in
`~/.cache/mentat/tmp` when `/tmp` is RAM (tmpfs). They wait up to `MENTAT_REAL_WAIT` seconds
(default 900), printing `waiting: ...` on stderr, then exit 3 with `GIVE UP: ...`. An `open` sandbox keeps its
slot until `stop`; a slot whose process died is freed. `MENTAT_REAL_NO_GUARD=1` skips the guard (CI only).

## Your own setup (`--my-profile`)

Headless runs use a clean profile: VS Code's default theme and fonts at 1x, no other extensions. Bugs that
depend on the person's setup (their theme, font, zoom level, display scaling, another extension) don't
show there. `--my-profile` covers them:

```bash
node scripts/vscode-real-check.mjs scripts/uicheck/real/rail-end-dot.json --my-profile
```

- It copies `~/.config/Code/User/{settings.json,keybindings.json,snippets}` and `~/.vscode/extensions` into
  the sandbox and deletes the copy afterwards. The originals are only read, never written
  (`MENTAT_VSCODE_USER` points it at another user folder, e.g. on macOS or for the dev profile).
- Your settings win, except that update checks, telemetry, tips and workspace trust are turned off. The
  installed mentat extension is left out, because the one under test replaces it (with `--installed`, it is
  the one under test).
- Scaling: headless, it uses your primary monitor's GNOME scale times the text scaling factor (from
  `~/.config/monitors.xml` and `gsettings`); `--scale N` overrides it. With `--show`, the real display decides.
- The second output line says what it used, for example
  `your profile (copy: 3 extensions, theme Solarized Light, zoom 1), panel 297x699 at devicePixelRatio 1.25`.
  The theme is the one VS Code actually applied, read from the panel: with no `workbench.colorTheme` in your
  settings that is VS Code's default (e.g. `Dark 2026` on 1.151), the same one your own VS Code shows.
  Quote it in the PR.
- At a scale other than 1, measurements stay in CSS pixels, and screenshots are in device pixels.
- Not for CI (it needs a person's profile).

`--show` works with or without `--my-profile`. It opens a real window on the desktop for about 10 seconds,
so use it when the person wants to watch, not for routine runs.

## Fidelity against approved mockups

`--regions` also saves the panel picture and its named regions at every shot. CI then scores each state 0-100
against its approved mockup and fails under 90: see docs/mockups.md.
A shot of something outside the panel, such as a native VS Code notification, takes `"regions": false`:
it is checked by its asserts and kept as a screenshot, but is not a fidelity state (no mockup to draw).
At any other uncropped shot, a notification over the panel fails the run (with `--my-profile` it is only printed). As root (cloud containers), VS Code's own
"not recommended to run Code as root user" notice is closed as soon as it shows.

## UI limits (every recipe)

At every `shot` step and at the end of a recipe, the run also fails if:

- any element in the panel has a native `title` attribute. Tooltips are mentat's themed one: `data-tip="..."`,
  drawn by `media/rail.js` as `.m-tip`. The native one is the OS's grey box, and no screenshot shows it.
- a `data-tip` line has more than six words. Paths, and a tooltip that repeats the element's own text, don't
  count, and neither does `data-tip-kind="list"`.
- an open popover (`.mode-pop`, `.usage-pop`, `.allow-pop`) or a showing tooltip (`.m-tip.on`)
  reaches outside the panel, or a popover is taller than `min(320px, 60% of the panel)`.

`"uiLimits": false` in a recipe turns this off. `--sidebar 0,420` runs every recipe at VS Code's default width
(about 298 px) and at 420 px, which is the person's own sidebar width.

## Extra recipe steps

On top of the uicheck steps (`send`, `wait`, `assert`, `click`, `press`, `js`, `shot`, ...):

- `{"measure": "#turnDots .turn-dot.active", "as": "active-dot"}`: rects of every match, printed and saved.
- `{"shot": "rail", "crop": "#turnDots", "pad": 12, "zoom": 8}`: a 1x crop around the matches, plus an
  8x nearest-neighbour copy (`-x8.png`) to see single pixels.
- `{"mouse": ".wc-title"}`: a real mouse click through VS Code (hover and focus behave as for a person).
- `{"hover": ".msg-react"}`: move the real mouse over an element (no click), so `:hover` styles and the themed
  tooltip (`.m-tip.on`) show;
  `{"hover": null}` moves it away. run.mjs has the same step.
- `{"key": "Escape"}`: a key press. `{"key": "Control+P"}` is Ctrl with one letter or digit, and VS Code's own shortcuts
  react to it. `{"insert": "text"}` types where the keyboard is, also in VS Code's own boxes.
- `{"workbench": ".mentat-part .action-label.codicon-settings"}`: a real click on a workbench element outside the
  webviews (a view title action, a tab). `.mentat-part` is the side bar mentat is in, left or right.
  `{"workbenchAssert": "JS", "msg": "..."}` checks the workbench DOM, again and again until it holds or the step's
  `timeout` (15 s) ends.
- Clicks on the workbench, keys, typed text, commands and window reloads come at least 400 ms apart, about a person's pace, because VS Code
  drops faster ones (`scripts/uicheck/pace.mjs`). The first one never waits, so a slow start of mentat still shows.
  A key right after a `click`, `js` or `host` step that moves the keyboard needs its own `sleep`.
  `"pace": false` on a step, or on the whole recipe, is for checks of fast typing.
- `{"onDisk": "words"}`: the words are in a file VS Code keeps (logs, state); with `"is": false` they must be in none.
- `{"frame": "settings"}`: waits until the Settings page is open in the panel; `{"click": "#setBack"}` goes back to the chat.
  `{"frame": "worker"}`: later steps (`js`, `assert`, `wait`, `click`, `measure`, `shot` crops) run in the editor tab with a worker's transcript (read it with
  `window.__worker.state()`); `{"frame": "panel"}` goes back to the chat. Outside the chat `s` is `{}`.
- Recipe `"vscodeSettings": {"mentat.railStyle": "dots"}`: settings for the test workspace; mentat's own go to the user settings. `"projectSettings"` puts them in the project, where they must not count.
- Step `{"terminal": ["config", "autoEdit", "off"]}`: runs `mentat config autoEdit off` in the same throwaway home, as from a terminal.
- Recipe `"sshHosts": "/tmp/mentat-ssh-hosts"`: mentat talks to the throwaway SSH hosts from
  `scripts/ssh-test-hosts.sh up` (never `~/.ssh/config`), and the Hosts view lists them. See docs/ssh.md.

Not supported here: `reload`, `attachImage`, recipe `"width"` and the layout-shift check. Use run.mjs for those.

## Poke around step by step

For exploring a bug before writing a recipe:

```bash
node scripts/vscode-real-check.mjs open --setting mentat.railStyle='"dots"'
node scripts/vscode-real-check.mjs eval 'window.__mentat.send("hi"), 1'
node scripts/vscode-real-check.mjs eval 'window.__mentat.state().messages'
node scripts/vscode-real-check.mjs measure '#composerCard'
node scripts/vscode-real-check.mjs shot composer --crop '#composerCard' --zoom 4
node scripts/vscode-real-check.mjs stop
```

`eval` runs inside the mentat panel (the webview), where `window.__mentat` (state, send, stop, clickCard) and
the whole panel are available. Always run `stop` when done; `open` refuses to start a second sandbox.

## Showing a fix

1. Copy the extension folder, put the old file back in the copy (`git show origin/main:vscode-extension/media/rail.css > copy/media/rail.css`).
2. Run the recipe with `--ext copy --out /tmp/before` (should FAIL or show the bug), then without `--ext`
   (should PASS). Compare the `-x8.png` crops and the measured numbers.
3. Put the numbers in the PR text: "active dot bottom 386, rail box bottom 385 before, 389 after".

## How it works

VS Code's Electron binary is started with `--ozone-platform=headless --remote-debugging-port=<free port>
--force-device-scale-factor=1 --user-data-dir=<tmp> --extensions-dir=<tmp> --extensionDevelopmentPath=<ext>`
and `MENTAT_LLAMACPP_API` pointing at the fake model (`MENTAT_DEV_ROOT` too, unless `--installed`). The script
speaks the Chrome DevTools Protocol to the workbench page, sets the window size, clicks the mentat icon,
auto-attaches to the webview frames and finds the one with `window.__mentat`. Everything binds 127.0.0.1.
Teardown kills the process group and anything still using the temporary profile, then deletes it.
