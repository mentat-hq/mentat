# The web page's own editor (branch claude/project-thread-0hn3bn)

Built on main 3894c105, in the page and tested there. No pull request until v0.2.1173 has passed on the test machines (the coordinator says when).

Commits, in the order of their pull requests (each at most 400 lines, 15 files):
1. File icons and flat folders in amber and gold.
2. The file tree on the left. It needs the `events.json` and `test_webhost.py` lines of commit 3.
3. Safe saving (`file_save`, `filesave.py`), and a running agent hears `person_saved`.
4. The editor in the file view (`ui/src/app/Editor.tsx`). About 485 lines: split off `scripts/uicheck/page_edit.mjs`.
5. The old list of changes goes.
6. Large size, and the shortcuts (`ui/src/shared/keys.ts`). 17 files: two pull requests.

7. Fixes after Fable's review of 3 to 6 (each goes into the pull request of its commit): a save names the very file it was read from, linked projects, going back names the person's own changes, unsaved text is never dropped in silence.

Checks: `node scripts/uicheck/page_use.mjs`, `page_edit.mjs`, `page_keys.mjs`, `editor.mjs`.

Next: the pearl light theme on every screen; Jan 1 tabs and path row; Jan 2 Python help with ty; Jan 3 CodeMirror's merge view for changes; Jan 5 bottom line with errors; the person's own VS Code keys. Pictures and values are in the project's files, `web-page/`.
Not merged by Dec 31: leave out replace.

Known: two quick mode changes (Shift+Tab or Ctrl+.) can bounce, because the page takes each mode that the agent says back. Older than this branch.
Untried: Firefox, Safari, a Mac, a screen reader, real touch.
