# Halt at the usage limit, Dec 28 2026

The limit resets on Dec 29, 10 PM ET. Details: `handoff/2026-12-28-halt.md` in the project's shared folder, as are all paths below.

## Merged today
- mentat 0.2.1327 is published; its download works as an update and as a new install.
- PR 1582 completes `/rollback`, PR 1580 opens What's new inside mentat, PR 1584 repairs the chart tool's cause search: all for the next release.
- PR 1583: release page in rows, tests delete their files at once.

## Parked
- Going back from the start-up window, and Esc: on branches, one screen check failed. `web-page/start-failure/README.md`
- Chart tool (off by default): evals run 52347331748 decides, a review reads it first. `handoff/charts/HANDOFF.md`
- Qwen's first edit earlier: plan not reviewed, nothing launched. `handoff/self-fix/HANDOFF.md`
- Automatic releases: trial on `claude/project-thread-lbj2af`, not run. Until it is on, no tag without the maintainer's typed yes naming the version.

## Next, in order
1. Merge what is parked and green, then release (`web-page/handoff-next-release.md`).
2. The trial of automatic releases.
3. Two fixes from `handoff/agy/finds.md`, name beside the logo, faster working logo.
4. Undo's shared page, then its screens.
5. What's new, slices 2 to 4.
6. Tests: Qwen's first edit, wafers, small refactoring.

## Watch out
- Workflows now have read-only rights by default: one that lacks rights needs its own `permissions:` block.
- Screen check `work-turn (light)` timed out once (PR 1583, step 44, run 52367389246), then passed. Cause open.
- Left from PR 1583's review: escape the version in `release-page.yml`'s file guard; skip only bare names in `tests/conftest.py`'s guard; test that `--again` takes its words from `notes.jsonl`.
