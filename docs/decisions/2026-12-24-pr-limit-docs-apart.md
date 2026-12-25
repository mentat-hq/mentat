# Docs and rental scripts don't count toward the 3 open PRs

Date: 2026-12-24

**Decision:** At most 3 open Claude PRs that change mentat itself, 1 per area (extension UI, agent core, CI/release; `scripts/` counts as
CI/release). A PR whose every file is under `docs/`, `handoff.d/`, `bench/`, a top-level `*.md`, or a test of `bench/` code does not count
toward the 3: at most 2 of those open at once, sharing no files with each other or with any other open PR. A PR that touches anything else
counts in full. This replaces the count in [Small PRs](2026-12-19-small-prs.md); its size and branch age limits stay.

**Why:** Write-ups and rental scripts need few checks and rarely clash, yet they took places and held up fixes. The 3 stay for the rest:
GitHub runs 20 of our check jobs at a time and one UI change uses 12, so more at once would slow each other down.

**Links:** The person's choice after a Fable review. No code enforces the count.
