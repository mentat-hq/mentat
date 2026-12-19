# Dev tooling: fix causes, add little

Date: 2026-12-19

**Decision:** Conflict poller, HANDOFF fragments, flake ledger, inspect-ai spike, and the pre-push timing gate made advisory. Dropped: the hourly Claude stall thread, the Oracle dev box, and expanding the triage gym.

**Why:** Four layers existed to cover two causes: flaky required checks and too many PRs open at once (Fable).

**Links:** Issues 416-421; PRs 423, 424, 426
