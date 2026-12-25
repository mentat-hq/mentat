# Full screen as a dedicated mode: build note

Designed with Fable, accepted by the person on Dec 23 2026 (also the left side in the theme's colours). All
three slices are built. Pictures and the mockup's source: /mnt/project-files/mentat-ui/full-screen-dedicated/ (they draw over the
panel as it was before Solid, so they no longer run).

**Rule.** In full screen (panel 1200 px or wider) reading stays in mentat. Only editing by hand or a terminal leaves, through
one "Open in editor" icon (`{}` stands for itself; its tip says "in the editor"). Below 1200 px files open in the editor as today. Settings opens in the panel at every size, as a box over the faded panel.

**Out and back.** Out: VS Code's own restore button in mentat's title bar, always there, or "Open in editor" on a file.
Back: that same button; the mentat icon in the editor bar opens mentat as a tab (docs/plans/editor-beside.md). The files button no longer leaves.

## What leaves full screen today
VS Code un-maximizes mentat whenever an editor opens.

| Action | From now on, in full screen |
|---|---|
| Edit mode opens a diff editor by itself for every approval (`_openDiff`) | Not opened; the chat card shows the diff |
| "Open diff" on a card, file links in the chat, Context page files, logs (`open_path`) | Read-only in the right side |
| Settings row, gear, `mentat.openSettings`, "All settings" | Settings inside the panel; the editor tab is deleted |
| Files button | Swaps the chat list for files |
| Agent rules, starters, auto presets, settings.json | Editor, marked with the icon |
| Context page folders (`revealInExplorer`) | The files list, opened at that folder |
| ssh terminal, run in terminal, output log | Leaves on purpose |
| Quick picks, folder and file dialogs, browser links | No change of layout (Approved commands is a quick pick) |
| Reload window, files the person opens in VS Code | Can't be avoided; mentat never maximizes itself again |

## Left side in the theme
The person, Dec 23: the left side doesn't follow the theme. Cause: `.fs-*` in panel.css uses only VS Code's greys; it ships that
way today. Build `full-screen-theme.css` with slice 2: icons, headings and lines in the quiet mode colour, the open row in the
accent tint, all from palette.css. Colours only, nothing moves. Contrast is 4.5:1 or more for text in all four modes, dark
and light. Approve the full-screen states again.

## Slices
1. **No diff editor by itself.** Built: the panel tells the extension whether it is 1200 px or wider (`full_screen`), and
   `_openDiff` then keeps the pending diff but skips `vscode.diff`. Recipe: real/full-screen-approval.json.
2. **Settings inside.** Built: one page in the panel's own document (`ui/src/panel/views/Settings.tsx`, `ui/src/settings/`,
   `media/settings.css` under `#settingsPage`), at every width; the editor tab is gone. `settings/panel.js` answers its messages
   through the chat's webview. Esc or Back returns to the same chat, its run and the page beside it. mentat's Settings icon is
   sliders, so the gear only means VS Code (Fable's pick, the person: "I like it"). Recipes: settings-inside, settings-narrow, real/settings-resize,
   real/settings-*. It is one box at every size, one plain list per section (the person picked both on Dec 24 2026): 700 x 560 px, or the tab less 16 px.
   What grows comes last in a space of one height, so nothing scrolls or moves.
   It opens in the middle of VS Code's window when mentat stands alone and reaches that far (`ui/src/shared/place.ts` learns the place from the mouse), else in the middle of mentat's tab.
   Under 560 px wide the section names stand in one row on top. Under 600 px high the rail preview goes and 3 pull requests show, under 520 two lines of commands.
   Under 290 x 426 it keeps that layout and is drawn smaller.
3. **Files.** A file or waiting change is read in the right side (`ui/src/panel/views/FilePage.tsx`, recipes file-page
   and real/full-screen-file). The list on the left (`FileList.tsx`, recipes files-list and real/full-screen-files): Waiting (diffs), Changed (git status of the worktree mentat works in), then the project, folders read when opened,
   ignored files left out. The file view is the right side's fourth page. No create, rename, delete, search or tabs.
   Several workers: the worktree of the worker open in the right side, else the chat's own; "Open in editor" uses the same one.
   The diff there shows more lines around the change than the card. The list and the file text may scroll.
   Images, binaries and files over 200 KB or 10,000 lines open in the editor.

Later: syntax colours, side-by-side diff, images.

## Must hold (recipe steps)
- Opening and closing Settings or files moves neither the left side nor the four top buttons.
- Back or X, Esc and a click beside the box (from the page: the Settings row and the open chat's row) return to the same chat, scroll position and typed text.
- Esc in the file view closes it, also during a run, and never stops the run.
- The restore button leaves full screen and maximizing again brings the same view back.
- Esc in Settings never stops a run (`escFor`); Esc in an open dropdown only closes the dropdown, and in a half-typed field
  brings the saved value back.
- While a run is on, other chats stay dimmed and a click on them does nothing, also from Settings.
- An approval that arrives during Settings puts a dot on Back, or "Needs you" beside the box's X.
- Leaving with "Open in editor" and coming back with the full-screen button keeps the chat, the list and the open file.
- No Settings tab scrolls from 300 px up at 720 px height, also with 40 allowed commands.
- Real VS Code on odin, then `--my-profile`.

## Check first
- Does the bottom panel (terminal, Output) end full screen too? One real VS Code check with `term.show()`.
- The Settings rows may have changed: "Model sources" goes away and "Unload model" becomes "Free the GPU" (both approved, drawn here); the mockup's values are examples.
