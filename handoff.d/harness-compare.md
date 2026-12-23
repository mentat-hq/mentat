# Harness comparison: OpenCode and mini-swe-agent against mentat on gemma4:12b

State Dec 22 2026, 21:55 ET. Nothing merged, no PR open. Runs go on overnight on rented cards, driven by scripts on odin.

- **Question:** does another harness solve more of the same 21 tasks (seeds 42 and 43) with the same model?
- **Code:** this branch, `bench/selfhost/harnesses.py`, `compare_harnesses.py`. Boxes run fb97a22, so keep the branch until they end.
- **Until the runs end:** don't log out of odin and don't reboot it. Locking the screen is fine.
- **Status:** `tail -n 15 ~/.cache/mentat-bench/logs/hc-queue3.log ~/.cache/mentat-bench/harness-compare/final.log`.
  "CHECK HOLD" means nothing new starts until someone releases the queue.
- **Result:** `~/.cache/mentat-bench/harness-compare/final.txt`, roughly 08:00 ET Dec 23. Every arm is graded again with main
  9c56e49. Report no scores from before that.
- **Stop:** `pkill -f 'harness-compare/queue3.py'`, then `pkill -TERM -f 'vast.py run .*--run hc-'`. Repeat the second one if a launcher is left.

## Next
1. Read `final.txt`. Open transcripts only for tasks where the harnesses disagree.
2. Get one Fable review of the table, then report to the person.
3. Open a PR for the bench code, without `regrade.py` (a copy from #699), in slices under 400 lines.
