# Dec 20 Sprint Handoff

## Merged Today (`origin/main` at `20cdca5`)
- `#551` (`scripts/exp.py`), `#552` (`--hinge`), `#553` (`pytest-xdist` 112s->12s), `#554` (sharded `uicheck`/path-gated CI), `#555` (`ruff`), `#556` (`ci_guards.py`), `#557` (`M0: 16.4%` `11/67` + `promote`), `#558` (`localise.py` dotted keys), `#559` (12-shard `real-vscode` + tier rules), `#561` (tiering/handoff), `#562` (Phase 1 PR 1 harness bugfixes).

## Rules & Budget
- Model tiering: `~/.gemini/config/rules/model-tiering.md` (Helium recon, Hydrogen S/tests, Neon M/L/mockups, Carbon Low/High reviews only, fresh-chat handoff).
- Vast budget: `$23.11` wk / `$37.96` total (`#345`); keep `odin` free for interactive `mentat`; ask user before any Vast rental `> $3` (`<= $2` auto via `vast.py plan --auto`).

## Stage A1 & Freeze
- Stage A1 (`abh-stageA2`, `$1.19`): `SLIM_TOOLS` (`5/8`, `62.5%`) is real signal; decouple from `TRIPWIRES`.
- Hard UI/Feature freeze until `M1 >= 35% --heldout` (`Bug`+`Task` only; `27` Features + `agy/ui2-sandworm-progress` parked).

## Phase 1 Queue (1 PR / fresh chat)
1. **PR 1 (`#562` merged):** Harness bugfix baseline (`scoped`, `search(glob=...)`, `orchestrator` dispatch, `ReadBudget`/`RereadGuard`).
2. **PR 2:** `SLIM_TOOLS` solo confirmation (2–3 seeds `--hinge`, `<= $2`), flip default ON if net positive.
3. **PR 3:** Prefix Cache (`#397`, freeze `messages[0]`) + SWA masking (last `N=5` verbatim for `2048`-tok window, batch-mask older, drop `compact()`).
4. **PR 4:** `edittx` fast `ruff` (`F,E9`, `<20ms`) + ephemeral error rewind (`#395`).
5. **M1 Gate -> Phase 2:** 5-seed `--heldout` (`>= 35%`), `scripts/exp.py promote M1`, then `RepoMap` + `Agentless` and lift UI freeze. (`claude` runs 5-repeat Haiku/Sonnet `--heldout` baselines after Dec 22 reset.)
