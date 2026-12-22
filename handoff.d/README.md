# handoff.d: one small file per PR or topic

Feature PRs do NOT edit HANDOFF.md or AGENTS.md (every thread appended to the same lines, so they conflicted).
Add `handoff.d/<topic>.md` instead (a new file never conflicts), at most 2000 bytes:

    # <topic> (<date>, <agent>)
    Done: what landed and how it was checked.
    Next: the exact next step, or "none". Delete this file when the work is finished.

Read everything with `cat handoff.d/*.md`. Whoever finishes the work deletes its file in the same PR.
`history/` holds old status moved out of HANDOFF.md. It is not part of that read and has no size limit.
Rules and stable how-tos still go in HANDOFF.md/AGENTS.md, but only in a PR whose point is that edit.

Decisions (what we chose and why) live one per file in docs/decisions/ (index: docs/decisions/README.md).
