# Restart plan and wind-down (Dec 20 00:30 UTC, claude)
Done: merged 499 503 506 507 508 512 515 (Windows installer), 516 (held-out bench slice 1, #269 prompt fix),
513 (Settings tabs). 494 closed, branch claude/project-thread-0gys42 kept. main green at 2f30e5d.
Open: 520 distro menu with --yes (armed). 522 held-out bench slice 2 (armed). 521 Settings git graph, draft:
needs the person's approval of the changed build states, then ready + arm.
Running: held-out 5-seed baseline on a rental (plan 24cddfc929, due ~02:40 UTC, results in
~/.cache/mentat-bench/results on the maintainer's PC, post on #366). Laptop model eval (#493 context, 8k CPU tier
cannot start a worker: prompt needs ~7281 tokens of 5734).
Next, in order:
1. Full-harness arm beside the baseline, same commit/tasks/seeds:
   run.py --switch EMPTY_DONE,TRIMMED_REREAD,AUTO_NOTES,POKA_YOKE,STRATEGY_SWAP,TRAILS,POSITION_FIX,INTENT,TRIPWIRES,FOCUSED_DONE
   Ran: 6/74 against 11/67, so full is not the default.
2. #311 (P1 bug). 3. #485, #493, 8k CPU worker. 4. #518 reactions. 5. #296 + #364.
6. #297 self-fix pilot. 7. #318. 8. #415. 9. re-slice 494, then #486.
Rules: harness switches ship OFF and earn ON in a paired run (docs/decisions/2026-12-20-switches-default-off.md,
replacing tonight's "ships on"); every model verdict says which harness it ran under.
#463 was mentat's to try (PR 527, closed as pilot data); done directly on Dec 22, see cli-small-issues.md.
Not filed yet (ask the person): hardware profile line + tier icons (mentat-ui/tier-icons in project
files), CLI sandworm progress bar mockup, three harness nets (read-before-edit, checklist from plan,
warning count in report).
