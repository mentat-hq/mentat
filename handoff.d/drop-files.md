# Files dropped on mentat's page (Jan 1 2027)

`src/mentat/webdrop.py` takes them, `ui/src/app/Drop.tsx` is the page's side, `Copying.tsx` the tab with the moving logo.
Checks: `tests/test_webdrop.py`, recipe `drop-files`.

- A browser gives the content of a dropped file, never its path, so each file is copied in pieces of 4 MiB.
- The pieces wait in `~/.local/share/mentat/drops`, not in the project: there a command in Sietch could swap one for a link and have mentat write outside.
- New projects are in `~/mentat-projects`, trusted from the start. A name that mentat ever knew isn't used again: chats and rights go by the path.

Known limits:
- A chat that works in its own worktree doesn't list the file, and the page says so.
- A file dropped while a command runs counts as the command's, like anything the person saves then (runsteps.py): undoing that run takes it away, and the undo store keeps it for 5 days.
- Without a model the table of a dropped file says "Reading" for good, as with every data file: the agent reads it.
- Excel files and folders are refused with what to do instead.
