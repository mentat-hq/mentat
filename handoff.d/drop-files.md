# Files dropped on mentat's page (Jan 1 2027)

In two parts, because the first is security code with a limit of 400 lines:
1. mentat's side, `src/mentat/webdrop.py` and `POST /piece` in `web.py`. Nothing on the page uses it yet.
2. The page's side (the two places, the copy with its moving logo, Stop): written and tested, kept whole with part 1 in
   `/mnt/project-files/mentat-ui/jmp-convert/src/drop-files-whole.patch`.

- A browser gives the content of a dropped file, never its path, so each file is copied in pieces of 4 MiB.
- The pieces wait in `~/.local/share/mentat/drops`, not in the project: there a command in Sietch could swap one for a link and have mentat write outside.
- New projects are in `~/mentat-projects`, trusted from the start. A name that mentat ever knew isn't used again: chats and rights go by the path.

Known limits:
- A chat that works in its own worktree doesn't list the file, and the page says so.
- A file dropped while a command runs counts as the command's, like anything the person saves then (runsteps.py): undoing that run takes it away, and the undo store keeps it for 5 days.
- Without a model the table of a dropped file says "Reading" for good, as with every data file: the agent reads it.
