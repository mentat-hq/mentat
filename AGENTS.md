# mentat — Agent Guidelines

Claude, agy and mentat (gemma4:12b) work here. Read HANDOFF.md first.
Keep this file under 3000 characters: mentat reads no more.

- **Gauge & roles:** recon/logs & mechanical S (Haiku/Helium/Hydrogen), scoped pass/fail (Sonnet/Neon Medium), core M/L & UI (Opus/Neon High). Fable/Carbon reviews & specs (High on mockups/harness/deep, Low on docs/scripts). Split L. Claude: CLAUDE.md.
- **agy without Fable/Carbon:** strongest model left reviews in a new session; PR names it. Core/security/CI: `needs-review`, unarmed, until Fable reviews.
- **Check first:** `git status`, `git log --oneline -5`. Never discard others' work.
- **Branches & 10m PR SLA:** main is PR-only (`<agent>/<topic>` from origin/main, `git add` changed files, open PRs: agy/mentat 1, Claude 3). Keep WIP on branches (no draft PRs). Pre-verify (`prepush.sh` + PR body link), open, arm `gh pr merge <n> --auto --squash` at once. Red/conflict/un-armed >10m: fix or close + update issue.
- **Test before done:** `uv run --group dev pytest -q`, `node --check vscode-extension/extension.js`,
  `node scripts/webcheck.mjs vscode-extension/extension.js`. Extension changes: also
  `node scripts/uicheck/run.mjs scripts/uicheck/recipes/<name>.json`.
- **No version bumps, no .vsix:** both are made at build time (commit count), never committed.
- **Minimal, themed UI:** icons over text, tips of 6 words max, no native controls/title= (webcheck).
  Colours: palette.css tokens only; accents var(--mode-accent) (tested).
- **UI flow (mockup-first):** New/changed UI states need a `scripts/mockups/proposals/` mockup by Opus/Neon, Fable/Carbon review & user approval BEFORE `vscode-extension/` edits. Pass `node scripts/vscode-real-check.mjs <recipe.json>` + `--my-profile` (quote both); CI gate 90 (docs/mockups.md). mentat: bugfixes inside existing mockups only (`needs-review`, unarmed).
- **Spare the PC:** max 2 real VS Code checks at once; `stop` each sandbox; kill no other job.
- **Verify before claiming:** say something ran, merged, pushed or was fixed only if command output
  shows it. Say what is unchecked.
- **Commits:** one change each, ending with `Co-Authored-By: <agent> (<model>) <...>`.
- **Notes/wind-down:** write `handoff.d/<topic>.md`, not HANDOFF/AGENTS. Logs: `~/.local/share/mentat/sessions/<id>.json`.
- **Self-fix PRs** (label `needs-review`): never auto-merge; review first.
- **Issues:** one problem, 4 fields set, rules: docs/issue-triage.md#filing.
- **User-facing text:** 1-2 plain sentences, then short bullets; no `;` lists.
- **Local-only:** only 127.0.0.1 / localhost / ::1.
- **Naming:** lowercase `mentat`, `orchestrator`, `worker`.
- **Hooks:** per clone `git config core.hooksPath .githooks`; no --no-verify.
- **Privacy:** no personal emails in requests; repo-local git identity; no firewall changes.
- **GPU:** odin: `mentat gpu` = queue, run as `~/.cache/mentat/gpu-run.sh <name> <cmd>`. Rentals: `vast.py plan --auto`
  if <= $5 total; else post the plan, await a yes. Evals: docs/rental-evals.md.
