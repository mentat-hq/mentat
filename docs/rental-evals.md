# Hands-off rental evals

Evals that need a rented GPU run on their own: small ones are pre-approved under the weekly budget, bigger ones
wait for one 👍 on the weekly batch, and a timer on odin does the rest. No Claude session watches the runs, so they cost no tokens. A later session scores the results from the
issue comments.

## How it works
1. **Queue.** An open issue of Type **Eval**, opened by the repo owner, with an `eval` spec block (below). The last
   block in the body or in an owner comment wins, so a comment updates the spec. `blocked: <why>` keeps it out.
2. **Monday 09:00, bundle.** `bench/remote/evals.py bundle --post` makes one `vast.py plan` per runnable eval,
   cheapest cap first, up to $10, and opens one "Eval batch" issue with every plan's text. Evals over budget wait
   for next week. Plans get a 7-day approval window (`vast.py plan --ttl-hours`, bound into the plan id).
3. **Approve.** A plan of $2 or less that fits what is left of this week's $10 is made with `vast.py plan --auto`
   and is pre-approved: it runs without asking, and its spend is posted after. The rest wait for your 👍 on the
   batch issue (only the owner's reaction counts); 👎 or closing it drops them, and they expire after 7 days.
4. **Hourly, tick.** `evals.py tick` runs the pre-approved plans, and the rest once approved, one box at a time through `vast.py run --approve`, which
   keeps every guard: the $1 reserve, the per-box cap and hours, the 90% wind-down, the reaper and the destroy.
   After each run: `vast.py sweep`, then a comment on the eval issue with the cost, card, tasks done and
   `summary.md`/`fixup.md`. The batch issue is closed with a one-line status per eval.
5. **Score.** At the next check-in, Claude reads the comments and decides what changes. An eval runs again only
   when its spec changes.

## Weekly budget
Person's rule (Dec 19), enforced in code because a Vast auto top-up means credit is no longer a ceiling:
- The ledger starts Dec 18 2026, 22:15 ET (the earlier $10.27 was setup). Its first period runs to Monday Dec 28
  00:00 ET; the person reviews the budget after that week of stable baseline. After it, a week runs from Monday
  00:00 America/New_York. It counts every launch started that week (its cost, or its full
  cap while running), and holds the whole ceiling of each open pre-approved plan until it expires or the eval
  runner closes it.
- `vast.py plan --auto` is refused above $2 or past what is left of $10, and `vast.py run` re-checks a pre-approved
  plan before renting. Anything else needs a plan the person said yes to, as before.
- Every run is posted, with the week so far, to the open "Rental spend ledger" issue. `vast.py week` prints it.
- Vast auto top-up is on ($10 when the balance reaches $5; Vast has no weekly limit). Every tick runs
  `vast.py watch`: it samples the credit (`~/.cache/mentat-bench/credit.jsonl`) and flags on the ledger issue, once
  a week each, a second top-up in a week, credit falling more than $1 past what mentat-bench runs explain, or an
  instance on the account that isn't a mentat-bench box.

## Spec
````
```eval
tier: high          # a vast.py tier (default high)
cap: 2              # dollars per box (default 2)
hours: 2            # wall clock per box (default 2)
tasks: 10           # optional: the plan is refused if the cap can't finish them
model: gemma4:12b
interruptible: no
args: --review-eval nemotron-3-nano:4b --repeat 3 --fixup   # vast.py run options: --only --review-eval --repeat --fixup --sync-every
bench: --only a,b   # run.py arguments
blocked: why        # optional: skipped until removed
```
````

## Commands
- `python3 bench/remote/evals.py queue`: each eval and whether it is runnable, done or blocked.
- `python3 bench/remote/evals.py bundle`: print this week's batch without posting it (makes local plan files only).
- `python3 bench/remote/evals.py status`: the last batches and each eval's run.
- Logs: `~/.cache/mentat-bench/evals/` (`bundle.log`, `tick.log`, `batch-<n>.log`, `state.json`).

## Install on odin
`bench/remote/install-eval-timers.sh` (needs `vastai` with its key and `gh` logged in). It runs the jobs from their
own detached worktree of origin/main at `~/.cache/mentat-bench/evals-src`, so the main checkout's branch never
changes what rents. `--remove` takes it all out. Uses no local GPU.
