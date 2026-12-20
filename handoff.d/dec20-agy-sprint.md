# Dec 20 Sprint Handoff (`agy` / `claude` / `mentat`)

## 1. Merged Today (Dec 20, `origin/main` at `50b60e8`)
- `#551` (`scripts/exp.py` + DuckDB `experiments` view), `#552` (`--hinge` 10-task screening preset), `#553` (`pytest-xdist` cutting `odin` suite `112s -> 12s`), `#554` (parallel sharded `uicheck`, path-gated CI, `MENTAT_NO_GPU_PROBE=1`, fixed `pr-size.yml`), `#555` (`ruff` `F,E9,B006,B011,B018,B023`), `#556` (`scripts/ci_guards.py`, wildcard `MENTAT_*`/`OLLAMA_*` test env cleanup, settings CSS checks), `#557` (`bench/milestones.jsonl` seeded with `M0: 16.4%`, `11/67` + `scripts/exp.py promote`), `#558` (fixed `localise.py` `.json` + dotted config key split).
- `#559` (`agy/real-vscode-cache-and-tiers`, auto-merge armed): 12-shard cached `real-vscode` mockups + updated `AGENTS.md` / `.mentat/rules.md` / `docs/mockups.md` tier rules.

## 2. Global Rules & Bookkeeping
- `~/.gemini/config/rules/model-tiering.md` (symlinked to `~/.claude/CLAUDE.md`): enforces Helium (recon) / Hydrogen (S/tests) / Neon (M/L/mockups) / Carbon Low (routine reviews) / Carbon High (deep arch/DOE/security/self-fix only, never implements), plus **Section 4: Mandatory Session Hygiene & Fresh-Chat Handoff** (auto-prompt fresh chat on compaction, phase transitions, pivots, or ~25 turns).
- Bookkeeping updated on `#345` (`agy: $100/mo`; Vast spend `$23.11` week / `$37.96` all-time).

## 3. Stage A1 (`abh-stageA2`, RTX 5090, 38 tasks, `$1.19`, destroyed) Verdict
- `before` (`b4d4f23`): `9/16` (`56.2%`, `74.5s`); `after` (`06002c2`, switches OFF): `6/14` (`42.9%`, `50.5s`); `slim` (`SLIM_TOOLS,TRIPWIRES`): `5/8` (`62.5%`, `44.2s`).
- `SLIM_TOOLS` is real signal; decouple from `TRIPWIRES` (killed `always-allow` at 57 tools). Bonus catch: `test-env-file` ran `0` tools in `2.4s` on `s43` (`orchestrator.py:803` skipped `dispatch_worker`).

## 4. Hard UI & Feature Freeze Until `M1` (`>= 35%` `--heldout`)
- `mentat` is in Stage 3 (Teenager/Hardening): run 100% `Bug` + `Task` until `M1 >= 35%`. Keep `27` open Features parked behind `M1`.
- Parked local UI branch: `agy/ui2-sandworm-progress` (`95bbdb6`, Carbon-Low reviewed, `--my-profile` passed) — DO NOT push until `M1` clears.

## 5. Exact Ordered Phase 1 Queue (Execute 1 PR at a time in a fresh chat)
1. **PR 1 — Harness Bugfix Baseline:** Fix inverted `scoped` in `src/mentat/agent.py:1865`, fix `search(glob=...)` without `rg` in `src/mentat/workspace.py:490`, tighten `orchestrator.py:803` dispatch fallback (`test-env-file` 0-tool skip), and evict masked line ranges from `ReadBudget`/`RereadGuard`.
2. **PR 2 — `SLIM_TOOLS` Solo Confirmation:** Confirm `SLIM_TOOLS` alone (no `TRIPWIRES`, post-`#558`) at 2–3 seeds on `--hinge` (`<= $2` Vast run), flip default ON if net positive.
3. **PR 3 — Prefix Cache (`#397`) + SWA Block Masking:** Freeze `messages[0]` (drop `on_reroot` system rewrite), keep last `N=5` tool outputs verbatim for `gemma4:12b`'s `2,048`-token SWA window (`40/48` layers), batch-mask older outputs (`75% -> 45%`), remove mid-run LLM `compact()`.
4. **PR 4 — `edittx` Fast `ruff` (`F,E9`) + Ephemeral Error Rewind (`#395`):** `<20ms` `ruff` + export checks on save, splice failed `(assistant, tool)` retry turns out of `self.messages`.
5. **M1 Gate:** 5-seed `--heldout` run, confirm `>= 35-40%`, run `scripts/exp.py promote M1`, then start Phase 2 (AST + PageRank `RepoMap` + 25-turn `Agentless` `Localize -> Oracle -> Best-of-2 Patch`) and lift UI freeze.

## 6. Coordination with `claude` (Dec 22 quota reset)
- Claude runs the 5-repeat Haiku & Sonnet `--heldout` baselines to anchor `M1`/`M2` against Sonnet.
- Keep `odin`'s GPU free for interactive `mentat` use; use Vast.ai for evals (ask user before any rental `> $3`).
