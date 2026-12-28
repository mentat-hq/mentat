# PR size counts new lines, and refactors have no limit

Date: 2026-12-27

**Decision:** A Claude PR may have 800 counted lines in 25 files, or 400 counted lines when it touches Sietch, approvals or secrets.

- **What counts:** added lines that match no removed line in the same PR, whitespace ignored. Deleted and moved lines, tests, generated
  files, lockfiles and snapshots don't count. Docs do. A file without a counted line isn't one of the 25.
- **Refactors and deletions:** no limit on lines or files. A PR is one when at most 100 lines count and the tests that were there only
  move or change imports. `scripts/pr_size.py` decides that, never a label. A changed fixture, recipe or snapshot
  counts as a changed test.
- **Review:** Fable reviews every PR over 400 counted lines and every refactor over 1,000 changed lines before it merges.
- **The person is asked** only above these limits, or when a PR removes something users can see or changes a default.
  Above the limits a PR needs the owner's `size-exempt` label, as before.

**Back to 400** if two of the first ten PRs over 400 counted lines cause a revert or a regression. If one refactor turns out to change
behavior, refactors need the person's yes again.

**Why:** The old limit of 400 changed lines was lifted every time the person was asked, about 8 times, so asking protected nothing. The checks
and Fable's review do. 800 is Fable's estimate: we have no numbers on bugs by size.

**Links:** Issue 421. The person's choice after a Fable review. Replaces the size limit in [Small PRs](2026-12-19-small-prs.md).
