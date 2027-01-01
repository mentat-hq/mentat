# mentat — Agent Guidelines

For Claude, agy and mentat. Read HANDOFF.md first.
Max 3000 characters (all mentat reads).

- **Gauge & roles:** recon/logs & mechanical S (Haiku/Helium/Hydrogen), scoped pass/fail (Sonnet/Neon Medium), core M/L & UI (Opus/Neon High). Fable/Carbon reviews & specs (High: mockups/harness/deep, Low: docs/scripts). Split L. Claude: CLAUDE.md.
- **agy, no Fable/Carbon:** best model left reviews in a new chat; PR names it. Core/security/CI: `needs-review`, unarmed.
- **Check first:** `git status`, `git log -5`. Never discard others' work.
- **Branches & 10m PR SLA:** main is PR-only (`<agent>/<topic>` from origin/main, `git add` changed files, open PRs: agy/mentat 1, Claude: CLAUDE.md). WIP: branches (archived after 7 idle days, 1 if last commit is `Abandoned: WHY`), no drafts. Pre-verify (`prepush.sh`, PR body link), open, arm `gh pr merge <n> --auto --squash` at once. Conflict/un-armed >10m, red >60m: fix or close + update issue.
- **Test before done:** `uv run --group dev pytest -q`, `node scripts/webcheck.mjs`. The page: also
  `node scripts/uicheck/run.mjs scripts/uicheck/recipes/<name>.json`.
- **No version bumps:** the build counts commits.
- **Minimal, themed UI:** icons over text, tips max 6 words, no native controls/title= (webcheck).
  Colours: palette.css tokens only; accents var(--mode-accent).
- **UI flow (mockup-first):** New/changed UI states need a `scripts/mockups/proposals/` mockup by Opus/Neon, Fable/Carbon review & user approval BEFORE `ui/` or `src/mentat/page/` edits. Then its recipes pass, dark and light (quote it). Gate 90 is paused (docs/mockups.md). mentat: bugfixes inside existing mockups only (`needs-review`, unarmed).
- **Spare the PC:** one screen check at a time; kill no other job.
- **Verify before claiming:** say ran, merged or fixed only if output shows it. Say what's unchecked.
- **Commits:** one change, end with `Co-Authored-By: <agent> (<model>) <...>`.
- **Notes/wind-down:** write `handoff.d/<topic>.md`, not HANDOFF/AGENTS. Logs: `~/.local/share/mentat/sessions/<id>.json`.
- **mentat's own PRs** (label `needs-review`): never auto-merge; review first.
- **Issues:** 1 PR each, this week, 4 fields: docs/issue-triage.md#filing.
- **User-facing text:** 1-2 plain sentences, then bullets; no `;` lists.
- **Local-only:** 127.0.0.1 / localhost / ::1.
- **Fail fast:** kill rule + end date, cheapest first, then on or gone (docs/testing.md).
- **Any hardware:** any may be gone tomorrow: rely on none.
- **Release notes:** users notice it? Add `notes/<topic>.md` (notes/README.md), else label `no-note`.
- **Naming:** lowercase `mentat`, `orchestrator`, `worker`.
- **Hooks:** per clone `git config core.hooksPath .githooks`; no --no-verify.
- **Privacy:** no personal emails in requests; repo-local git identity; no firewall changes.
- **GPU:** `mentat gpu` = queue, run as `~/.cache/mentat/gpu-run.sh <name> <cmd>`. Rentals: `vast.py plan --auto`
  if <= $5 total; else ask. Evals: docs/rental-evals.md.
