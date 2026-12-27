# The web page's own editor (branch claude/project-thread-0hn3bn)

No pull request until the release that switches to the web page is tagged. Everything here is new files, used by nothing yet.

- Done: `src/mentat/filesave.py` (safe saving, reviewed), line endings, the CodeMirror bundle `src/mentat/page/editor.min.js` from `ui/src/editor/`, `scripts/uicheck/editor.mjs`.
- File browser: built on the page's branch, kept as `tree.patch` with pictures and a README in the project's files, `web-page/file-browser/`.
- Next, each its own pull request: the file browser; the `file_save` message and telling the agent which files the person saved; the editor in place of the read-only file view, without "Open in my editor"; then removal of the old file text and list of changes; then Python help with ty.
- If the editor isn't merged by Dec 31: leave out replace and the removal of the old view.
