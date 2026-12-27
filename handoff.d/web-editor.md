# The web page's own editor (branch claude/project-thread-0hn3bn)

In the page and tested there. No pull request until v0.2.1173 has passed on the test machines (the coordinator says when).

Commits, in the order of their pull requests (each at most 400 lines, 15 files):
1. File icons and flat folders in amber and gold.
2. The file tree on the left. It needs the `events.json` and `test_webhost.py` lines of commit 3.
3. Safe saving (`file_save`, `filesave.py`), and a running agent hears `person_saved`.
4. The editor in the file view (`ui/src/app/Editor.tsx`). About 485 lines: split off `scripts/uicheck/page_edit.mjs`.
5. The old list of changes goes.
6. Large size, and the shortcuts (`ui/src/shared/keys.ts`). 17 files: two pull requests.
7. Fixes after Fable's review of 3 to 6 (each goes into the pull request of its commit).

8. Closing a file and files that can't be changed (into 4).
9. Pearl light theme (`theme.css`, `palette.css`), its own pull request; the light mockup baselines go with it.
10. Tabs and path row (`ui/src/app/Tabs.tsx`), about 440 lines: split off `scripts/uicheck/page_tabs.mjs`.

Checks: `node scripts/uicheck/page_use.mjs`, `page_edit.mjs`, `page_keys.mjs`, `page_tabs.mjs`, `editor.mjs`.

Next: generated folders in the tree; Jan 2 Python help with ty; Jan 3 CodeMirror's merge view for changes; Jan 5 bottom line with errors; the person's own VS Code keys. Pictures and values are in the project's files, `web-page/`.
Not merged by Dec 31: leave out replace.

Known: two quick mode changes (Shift+Tab or Ctrl+.) can bounce, because the page takes each mode that the agent says back. Older than this branch.
Untried: Firefox, Safari, a Mac, a screen reader, real touch.
