# PR task splits (dev-pr / sealed)

Each entry in `bench/selfhost/pr_tasks.json` has a `split` field.
- `dev-pr`: the working set, 21 tasks. Tune on them, run them any day (`run.py --prs`). What `from_prs.py` adds goes here.
- `sealed`: the 30 tasks of the code score, `"heldout": true`. Only `bench/ladder/score-code.py` runs them, and nobody reads what came out of each. How they are picked and when they are
  replaced: docs/self-hosting-benchmark.md, "The two scores".

Rules:
- Never move a task from `dev-pr` to `sealed`. Once somebody has opened a sealed task's result, all 30 move to `dev-pr`.
- A sealed prompt may be fixed only when it lacks something that its tests need, and the fix goes in a pull request of its own with a note.
- When a sealed task is graded, the test files that import the changed modules stand in for the whole suite.
