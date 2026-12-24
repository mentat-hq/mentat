# Harness comparison (Refs #366): done, Dec 23

With Qwen 27B on mentat's own 21 PR tasks (two seeds, 30 minutes), mentat finished more fixes than OpenCode 2.6.7: 8 v 5 tasks on both
seeds, 12 v 8 on either. That is the smallest margin the rule accepts, so it doesn't show that mentat is the better harness.

- Table and caveats: project files, harness-compare/results-qwen.md. Rules and log: design.md next to it.
- No score: OpenCode with gemma (our setup broke its tests), mini-swe-agent (0 of 18, stopped early).
- Nothing is running and no rented box is left.

## Next
- No PR yet. The adapters talk to Ollama, and this branch conflicts with main since the move to llama.cpp. Port `Tap` to
  llama-server's /v1 first. Leave out `bench/selfhost/regrade.py`; at most 400 lines a slice.
- Next comparison: use `compare_harnesses.outcomes` for early looks, tell both sides the deadline or neither, and keep newer
  mentat copies off the box (OpenCode read one once).
