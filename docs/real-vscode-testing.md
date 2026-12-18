# Testing the extension in real VS Code

`scripts/uicheck/run.mjs` tests the panel in headless Chromium with a fake VS Code host. It is fast and runs
in CI, but it is not VS Code: the fonts, theme, sidebar, webview iframe and extension host are imitations.
Some bugs only show in the real thing (PR 163: the newest rail dot was cut 1px flat only inside VS Code).

`scripts/vscode-real-check.mjs` runs the same recipes inside a real VS Code desktop window: headless (no
window appears), at devicePixelRatio 1, with a throwaway profile, workspace and extensions folder, and the
fake model from `scripts/uicheck/fake_ollama.py`. It saves screenshots and pixel measurements, then shuts
everything down. Your own VS Code, profile and installed extensions are not touched.

Use it for any UI change before calling it done, and to reproduce a UI bug someone saw in VS Code.

Needs: VS Code (the Electron binary, e.g. `/usr/share/code/code`; set `MENTAT_VSCODE` if elsewhere),
Node 22+, python3. Pillow is optional (only for `zoom`). Works on odin; one run takes about 10 s.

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
| `--vsix FILE` | load a built .vsix, e.g. `src/mentat/ext/mentat-agent.vsix` |
| `--ext DIR` | load any extension folder (e.g. an old copy, to show a bug before a fix) |
| `--theme dark,light` | Default Dark Modern / Default Light Modern (default: dark) |
| `--sidebar 500` | drag the sidebar to 500 px (instead of recipe `"width"`) |
| `--size 1280x800` | window size |
| `--setting k=v` | a VS Code setting, e.g. `--setting mentat.railStyle='"dots"'` |
| `--out DIR` | output folder (default `/tmp/mentat-real-check`) |
| `--visible` | show the window on the desktop instead of headless |

## Extra recipe steps

On top of the uicheck steps (`send`, `wait`, `assert`, `click`, `press`, `js`, `shot`, ...):

- `{"measure": "#turnDots .turn-dot.active", "as": "active-dot"}`: rects of every match, printed and saved.
- `{"shot": "rail", "crop": "#turnDots", "pad": 12, "zoom": 8}`: a 1x crop around the matches, plus an
  8x nearest-neighbour copy (`-x8.png`) to see single pixels.
- `{"mouse": ".wc-title"}`: a real mouse click through VS Code (hover and focus behave as for a person).
- `{"key": "Escape"}`: a key press.
- Recipe `"vscodeSettings": {"mentat.railStyle": "dots"}`: settings for the test workspace.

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
all of panel.js are available. Always run `stop` when done; `open` refuses to start a second sandbox.

## Showing a fix

1. Copy the extension folder, put the old file back in the copy (`git show origin/main:vscode-extension/media/rail.css > copy/media/rail.css`).
2. Run the recipe with `--ext copy --out /tmp/before` (should FAIL or show the bug), then without `--ext`
   (should PASS). Compare the `-x8.png` crops and the measured numbers.
3. Put the numbers in the PR text: "active dot bottom 386, rail box bottom 385 before, 389 after".

## How it works

VS Code's Electron binary is started with `--ozone-platform=headless --remote-debugging-port=<free port>
--force-device-scale-factor=1 --user-data-dir=<tmp> --extensions-dir=<tmp> --extensionDevelopmentPath=<ext>`
and `MENTAT_OLLAMA_API` pointing at the fake model (`MENTAT_DEV_ROOT` too, unless `--installed`). The script
speaks the Chrome DevTools Protocol to the workbench page, sets the window size, clicks the mentat icon,
auto-attaches to the webview frames and finds the one with `window.__mentat`. Everything binds 127.0.0.1.
Teardown kills the process group and anything still using the temporary profile, then deletes it.
