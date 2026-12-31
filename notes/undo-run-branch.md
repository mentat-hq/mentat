kind: fixed
where: undo-run

Undoing a run is safer on another branch and after a rename
- If you switched mentat's worktree to another branch, the undo changes nothing and says so.
- A file whose name changed only in capitals goes back and comes again, also on Windows drives.
- Folders without git that the run edited are named, since their changes aren't listed.
