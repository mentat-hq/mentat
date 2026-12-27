# The web page's own editor

Merged Dec 27: pearl light theme; safe saving (`src/mentat/filesave.py`); file browser and editor (`ui/src/app/Tree.tsx`, `Editor.tsx`, `ui/src/editor/`); tabs, large size and shortcuts (`Tabs.tsx`, `ui/src/shared/keys.ts`).

Then one look for icons, buttons and yes/no boxes: the sizes are tokens in `palette.css`, keys are drawn by `ui/src/shared/Keycap.tsx`, and `scripts/webcheck.mjs` fails a size of its own unless `/* odd: reason */` says why. `LineIcon`'s `w` has no effect since the stylesheet sets the line width: a small clean-up.

Checks: `node scripts/uicheck/page_use.mjs`, `page_edit.mjs`, `page_keys.mjs`, `page_tabs.mjs`, `editor.mjs`. Solid's own errors show only in recipes run with `MENTAT_UICHECK_SOLID_DEV=1`.

Next: git-ignored folders in the tree, dimmed; Jan 2 Python help with ty; Jan 5 bottom line with errors; the person's own VS Code keys. Pictures and values are in the project's files, `web-page/`.

Changes keep mentat's own view (`filesheet.ts`, `FileText.tsx`), not CodeMirror's merge view, whose one-column form puts the old lines in a block above. Which small edits can be one line, the old piece struck beside the new one, is said in `ui/src/shared/linediff.ts`, its cases are `tests/fixtures/line_diff.json`. Next with that rule: the Changes view, the chat's edit card (`Cards.tsx`, joined before `cardDiff` counts rows), then `diff_lines` in the terminal.

Known: two quick mode changes (Shift+Tab or Ctrl+.) can bounce, because the page takes each mode that the agent says back. Older than the editor.
The names of files a person changed (`Worktree.person`) are lost when the agent restarts.
Untried: Firefox, Safari, a Mac, a screen reader, real touch.
