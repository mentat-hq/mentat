# Worker view and full screen: checks on odin (Dec 23 2026, claude)

- "Reading context" without end: the check waited for odin's GPU lock. Checks now run mentat in a home of their own, so they never see it.
- A review that gave no usable answer counted as a failed command, on main too. mentat's own reviews are no longer counted
  as commands. The worker's line says "not reviewed" when one did not happen (`real/review-unread.json`).
- A worker that finishes while the right side is hidden closes its view, as planned. The recipes hold the fake model until
  they release it, so this can't happen halfway through a check.
- agent.py is at its size ceiling: the chat dates live in `src/mentat/chatdates.py`.
