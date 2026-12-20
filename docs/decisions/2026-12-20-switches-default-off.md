# Harness switches ship default-OFF and earn ON via paired runs

Date: 2026-12-20

**Decision:** Reverses the Dec 20 wind-down rule ("a net ships on and is turned off only if a paired run shows it hurts"). Every harness switch ships default-OFF and earns ON one change at a time via paired net flips. The 8 failed Dec 18 prose-nudge switches (`READ_LEDGER`, `TEST_FIRST`, `STRATEGY_SWAP`, `TRAILS`, `POSITION_FIX`, `INTENT`, `CHECKLISTS`, `AUTO_NOTES`) are frozen; do not add new in-loop prose nudges.

**Why:** In the Dec 20 5-seed held-out PR suite (`hbf-s1..s5`), enabling all 10 switches cut pass rate in half (`11/67` baseline to `6/74` full harness) while injecting hundreds of prefix-breaking automatic notes. Deterministic execution primitives beat prose nudges.

**Links:** handoff.d/dec20-restart.md, docs/self-hosting-benchmark.md, #432, #537
