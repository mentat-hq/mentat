# Agent core PRs may be open side by side

Date: 2026-12-26

**Decision:** Still at most 3 open Claude PRs that change mentat itself, with at most 1 for the extension UI and 1 for CI/release. Agent core
(`src/mentat/`) may use every place left, when no two open PRs share a file (tests included) or change the same thing in different files, and at
most one needs a before/after score. The full wording is in CLAUDE.md. This replaces "1 per area" in
[Docs and rental scripts don't count](2026-12-24-pr-limit-docs-apart.md); the rest of it stays.

**Why:** Most open issues are in agent core, so one PR at a time there left places empty. By estimate, three core PRs take 18 to 40 minutes side
by side instead of 39 to 48. The gain is limited because every merge in `src/` makes the merge queue draw the pictures of the next PR again.

**Risk:** The merge queue tests PRs together, but it can't see a clash in meaning that no test covers. That is why PRs that change the same
thing wait for each other even when their files differ.

**Links:** The person's choice after a Fable review. No code enforces the count.
