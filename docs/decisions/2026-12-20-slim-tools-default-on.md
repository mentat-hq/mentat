# Graduate SLIM_TOOLS to default ON and cap bench screens at 600s

Date: 2026-12-20

**Decision:** Graduate `SLIM_TOOLS` out of experimental default-OFF switches into default ON (`switches.slim_tools_enabled()`, opt-out via `MENTAT_SLIM_TOOLS=0`), and set the per-task wall-clock cap for `--hinge` screens and the M1 `--heldout` gate to `--limit 600`.

**Why:** In the `slim-solo-1` RTX 5090 `--hinge` confirmation (seeds 42–43, 36 tasks, `$1.83`), solo `SLIM_TOOLS` (decoupled from `TRIPWIRES`) lifted pass rate from `10/20 (50.0%)` to `10/16 (62.5%)` (`10/16` vs `9/16` matched, `+1` win on `pr49`, `0` regressions) and cut Seed 42 passing median wall time by `-53%` (`139.7s -> 65.1s`). `pr49` passed at `587.1s` while stuck tasks burned the full `900s`, so `--limit 600` preserves solvable wins while reducing rental spend.

**Later result (Dec 22):** In 248 runs with gemma4:12b the short list passed 12 fewer than the full one (67 against 79), a gap that luck gives in 0.7% of cases.
It stays the default: the retest on llama.cpp was dropped on Dec 29, since the full list takes 532 more tokens of context, over the limit of about 500 set first. [Case study](../studies/one-16gb-card/README.md).

**Links:** #483, #574, [2026-12-20-switches-default-off.md](2026-12-20-switches-default-off.md)
