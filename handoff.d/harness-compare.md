# Harness comparison (Refs #366): OpenCode and mini-swe-agent on gemma4:12b

State Dec 23, 00:55 ET. Nothing is running, no rented box is left.

- **OpenCode 2.6.7: no score.** 27 of 42 runs finished and 2 passed, but our adapter hid uv's Python and package cache
  (private XDG_DATA_HOME and XDG_CACHE_HOME), so none of them ever got a real test result. It also summarised a median of 23 times
  per run in our 32k window, where we kept 6000 recent tokens (its default is 15000). Ollama's docs ask for 64k.
- **mini-swe-agent 3.1.0: 0 of 18, seed 42 only.** No setup fault found. Stopped early with the person's yes, so no verdict.
- Don't say mentat beats OpenCode. Spend: $2.35 and $1.50.

## Fixed on this branch
- OpenCode gets uv's normal folders, and a run stops before it starts if `uv run --group dev pytest` can't.

## Next
- The person has a card: one fair OpenCode round (21 tasks, one seed, about $2) or stop.
- Before a round: set `keep` back to the default, use 64k if gemma4:12b still fits a 4060 Ti fully on the GPU, and check that
  one task shows a real pytest result.
- Before the PR to main: `audit_harnesses.py` counts OpenCode's summaries wrongly (it sends its tool list with them). The corrected
  copy is odin's /tmp/hc-audit/audit_fixed.py. Leave out `bench/selfhost/regrade.py`; at most 400 lines a slice.
- Design and log: /mnt/project-files/harness-compare/design.md (project files). Raw results: odin, ~/.cache/mentat-bench/results/hc-*.
