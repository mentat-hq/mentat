# Harness comparison (Refs #366): done, Dec 23

With Qwen 27B on mentat's own 21 PR tasks (two seeds, 30 minutes), mentat finished more fixes than OpenCode 2.6.7: 8 v 5 tasks on both
seeds, 12 v 8 on either. That is the smallest margin the rule accepts, so it doesn't show that mentat is the better harness.

- Table and caveats: project files, harness-compare/results-qwen.md. Rules and log: design.md next to it.
- No score: OpenCode with gemma (our setup broke its tests), mini-swe-agent (0 of 18, stopped early).
- Nothing is running and no rented box is left.

## Next
- No PR and no port: this branch stays as the record behind the write-up until that is accepted. The adapters talk to
  Ollama and conflict with main. The write-up and its evidence are in project files, harness-compare/paper/.
- Next comparison: use `compare_harnesses.outcomes` for early looks, tell both sides the deadline or neither, and keep newer
  mentat copies off the box (OpenCode read one once).
