# Bench on llama.cpp and the grading audit (Dec 23, wind-down)

## Merged
- #699 grading audit: PRs 700 (grading never sees MENTAT_* variables), 713 and 714 (REGRESSION skips tests the task's PR
  rewrote, plus the vsix repack test), 716 (pr97's check). All 66 reference fixes now pass. Regrading every saved set
  after #648 changed no score: M1 23/73, rerun 27/75, science 146/248.

## Open
- PR 729: bench, rentals and triage on llama.cpp. `run.py --engine`, the engine recorded in summary.json, `vast.py run
  --engine llamacpp`, and entry points pinning MENTAT_ENGINE=ollama. The engine lane holds its default flip until 729
  merges.

## Next
1. #696 after score (run fix696, 1 box, $3 cap). Collect from the maintainer's PC `~/.cache/mentat-bench/results/fix696-*`, regrade its
   pr410 runs with `regrade.py` (project files, issue-699), and compare to m1-rerun on pr204, pr206, pr326, pr342 and
   pr410. Then follow the decision rule on #696.
2. First llama.cpp baseline: plan in project files `bench-llamacpp/baseline-plan.md` (A: baseline on 4060 Ti rentals,
   about $19; B: plus the SWA_TRIM, EDITTX_RUFF and ERROR_REWIND factorial, about $41). It needs PR 711 and 729 merged
   and the person's yes. Start with the canary.
3. Done Dec 23: PROBE counts the engine's models (#766), the old hard bench is deleted (#768), review_eval and
   tripwire_score use llm.py (#769), the laptop suite runs its own llama-server (#770), and triage `--via direct` goes
   through llm.py. Neither review_eval nor the laptop suite has run on a real llama-server yet.
4. Done Dec 24: vast.py rents only llama.cpp boxes. The Ollama box, `--sources`, `--ollama-env`, the bench Dockerfile
   and its image workflow are gone. The image `reshdesu/mentat-bench` is still on Docker Hub and can be deleted there.
