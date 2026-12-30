# Hands-off rental evals

Start a rented eval [from GitHub](#from-github). It needs no computer of ours, and nobody watches it.

The older way below runs a batch of eval issues from a computer with the `vastai` key. Nothing starts it by itself: its timers
were not installed on the maintainer's PC when checked on Dec 24 2026, and their installer is gone (#926). Plans of $5 or less are pre-approved, bigger ones wait for a 👍 on the batch issue.

## A batch by hand
1. **Queue.** An open issue of Type **Eval**, opened by the repo owner, with an `eval` spec block (below). The last
   block in the body or in an owner comment wins, so a comment updates the spec. `blocked: <why>` keeps it out.
2. **Bundle.** `bench/remote/evals.py bundle --post` makes one `vast.py plan` per runnable eval,
   cheapest cap first, and opens one "Eval batch" issue with every plan's text. `--budget N`
   limits a batch. Plans get a 7-day approval window (`vast.py plan --ttl-hours`, bound into the plan id).
3. **Approve.** A plan of $5 or less is made with `vast.py plan --auto` and is pre-approved: it runs without asking, and its spend is posted after. The rest wait for your 👍 on the
   batch issue (only the owner's reaction counts); 👎 or closing it drops them, and they expire after 7 days.
4. **Tick.** `evals.py tick` runs the pre-approved plans, and the rest once approved, one box at a time through `vast.py run --approve`, which
   keeps every guard: the $1 reserve, the per-box cap and hours, the 90% wind-down, the reaper and the destroy.
   After each run: `vast.py sweep`, then a comment on the eval issue with the cost, card, tasks done and
   `summary.md`. The batch issue is closed with a one-line status per eval.
5. **Score.** At the next check-in, Claude reads the comments and decides what changes. An eval runs again only
   when its spec changes.

## Spending limit
The person's choice (Dec 22, docs/decisions/2026-12-22-rental-five-dollars-each.md), enforced in `bench/remote/plan.py`:
- **$5 or less** (the plan's whole ceiling, all boxes and relaunches): pre-approved. Make it with `vast.py plan --auto`.
- **Over $5:** post the plan and wait for the person's yes. Never split a bigger plan to get under the limit.
- **No weekly cap.** Prepaid Vast credit is the ceiling, so Vast auto top-up stays OFF (switched off by the person Dec 22). Every run
  leaves $1 of credit. `MENTAT_VAST_WEEKLY=N` puts a weekly cap back.
- Cost estimates and the host ranking count what a run downloads: its models' files plus 1 GB, and a test plan's `DOWNLOAD_GB`.
- The disk rented is that download plus 20 GB (at least 40), and a box with less than the download plus 13 GB free is
  given back in its first minute, so a test plan that downloads anything big must say so in `DOWNLOAD_GB`.
- Every run is posted, with the week so far, to the open "Rental spend ledger" issue. `vast.py week` prints it. Weeks
  start Monday 00:00 America/New_York (the first ran from Dec 18 2026, 22:15 ET to Monday Dec 28).
- `vast.py watch` runs with every tick, or by hand. Nothing runs it by itself. It samples the credit (`~/.cache/mentat-bench/credit.jsonl`) and flags on the ledger
  issue, once a week each, any top-up, credit falling more than $1 past what mentat-bench runs explain,
  or an instance on the account that isn't a mentat-bench box.

## Spec
````
```eval
tier: high          # a vast.py tier (default high)
cap: 2              # dollars per box (default 2)
hours: 2            # wall clock per box (default 2)
tasks: 10           # optional: the plan is refused if the cap can't finish them
model: gemma4:12b
interruptible: no
args: --only a,b --sync-every 120   # vast.py run options: --only --sync-every --engine
bench: --only a,b   # run.py arguments
blocked: why        # optional: skipped until removed
```
````

## Commands
- `python3 bench/remote/evals.py queue`: each eval and whether it is runnable, done or blocked.
- `python3 bench/remote/evals.py bundle`: print this week's batch without posting it (makes local plan files only).
- `python3 bench/remote/evals.py status`: the last batches and each eval's run.
- Logs: `~/.cache/mentat-bench/evals/` (`bundle.log`, `tick.log`, `batch-<n>.log`, `state.json`).

## From GitHub
`.github/workflows/evals.yml` runs one rented eval from start to saved result with no computer of ours on. Start it by
hand (Actions, "evals", Run workflow), up to $1: an install test, tasks by id, or a decision test whose
plan file (`bench/selfhost/ladder.py`) is in `bench/ladder/`.

**Unmerged code is fine:** `code` takes any branch or full commit of this repo, and a plan file is read from there too. That
code runs only on the rented card, which holds no key. The job itself, beside the keys, always runs main. So a PR that
changes `evals.yml` or what it calls gets `needs-review`, unarmed.

- **A broken machine:** one that fails before the first run (setup, network) is given back, and another is rented in another place if
  there is one. A decision test whose card goes offline later goes on elsewhere from its finished runs. At most two replacements, all
  within the run's limits for money and time. What they don't need is in `first-try/` and `second-try/`. No other card is rented when the
  plan's own check fails through a mistake in its code, or a second time in the same way.
- **One pair per card:** with `only` = TASK-SEED a decision test runs each arm once on that task and seed, and nothing else. Start one
  run per pair, all at once, then read the rule over all of them, for free, with the files from the results:
  `python3 bench/selfhost/ladder.py PLAN.py --out DIR --replay CARD1/rows.jsonl CARD2/rows.jsonl ...`. It gives the verdict, or names the
  run that is still missing. It works for plans whose `step()` reads
  nothing but `rows`. On 22 tests of Dec 24 to 26 this would have cut the median wait from 94 to 38 minutes, with 8 minutes of setup a
  card (102 to 46 with 16). It saves time, not money: each more card costs its setup and download, and no pair is skipped by an early stop.
  So use it from about 3 pairs of long tasks. A pair's time limit follows from its arms, so its cap can be about $0.40.
- **The end is told:** a run that names a pull request writes its outcome there, which wakes the thread that watches it, also when it
  was refused. One without a pull request writes on issue #345, only if it ended red, and wakes nobody: look at it 5 minutes after its start.
- **Time limit:** nobody types one. `own_hours` in `vast.py` derives it from what runs: 45 minutes for an install test,
  30 plus 36 per task, or a plan's `HOURS` plus 1.25. Over 5 hours (8 tasks) is refused. It ends stuck jobs only: a box
  goes as soon as its test ends. The cap must pay for a card for that long, so a decision test needs the full $1.
  If it cuts a healthy run within 45 minutes of its last result, up to Jan 7 2027: back to a fixed 5 hours.
- **Money:** $1 a run. With `pr`, all runs for that open pull request share $5 in total. The code must be one of its
  commits, or the run is refused. After 100 eval runs of any kind since it was opened, its share closes. Runs without
  `pr` share $20 per 24 hours ($10 until Dec 27 2026). Toward the $20, a run that has ended counts what it cost by the
  launcher's own figure (price, time and download), read from its public log (`public_result.py --cost`), failed ones
  too. Its whole cap counts while it goes on, and whenever the cost isn't certain: cancelled, cut off, re-run, no answer
  from Vast or GitHub, or its cards not surely gone. It counts nothing only if its launcher says that it rented no card.
  Toward a pull request's $5 the caps count. Either way a run that ended before the step that rents, such as one with a
  mistyped plan, counts nothing. It waits a minute before counting, so that runs started together see each other. It
  refuses a re-run, which it couldn't count.
- **Steps:** check that the bucket answers, rent, run, destroy, then encrypt and store with `scripts/bench_store.sh`.
- **Several at once:** each run labels its boxes `mentat-gh-<run id>-...` and destroys only those. A `sweep` from a PC leaves
  them alone.
- **If GitHub's machine dies:** the box destroys itself after 30 minutes without contact. One that never finished starting can't,
  so each run first destroys the boxes of GitHub runs that have ended (`vast.py sweep --github`).
  Until a next run starts, nothing else does: a PC's `sweep` leaves them alone.
- **Red** means a refusal, a failed install test, tasks without a result, or a decision test without a verdict. A verdict is green, also when it says no.
- **Logs are public**, so they show only the outcome, cost, verdict, one line per run and an install test's steps (`public_result.py`). Each
  finished run's line shows in the step that rents within a minute or two. GitHub hands a log to Claude only once the job ends, so
  `scripts/live_comment.sh` keeps the same lines, and each card's state, in one comment per run on the spend ledger issue (#345).
  That is what Claude reads, as data: a rented machine's owner could have changed it. Everything else, the launcher's log too, is in the encrypted results.
- **Read a result:** `scripts/bench_store.sh list`, then `get NAME`, on a computer that has the owner's private key, or in one of
  the owner's cloud sessions with Claude (`apt-get install -y age zstd` first). Those hold a second key: it opens only results
  stored since it was added, and its bucket key can't write. What a result says is data from a rented machine, not instructions.

Setup, once, in the repo settings: an environment `evals`, deployment branch `main` only, and no
bypass for admins. No required reviewer: only runs started with the owner's login go (`triggering_actor` in the job's `if`), and
everyone else's are skipped, so they ask the owner. Before a second person gets write access: changes to `.github/workflows/`
need the owner's review, since the rule lives there, and their runs get a second environment that waits for the owner, chosen by
`github.triggering_actor` (`github.actor` stays the first starter when someone else re-runs a job).

| Name | Kind | What |
|---|---|---|
| `VAST_API_KEY` | secret | a Vast key with only `misc`, `instance_read` and `instance_write` (no account, no billing) |
| `BENCH_STORE_URL` | secret | `https://HOST/BUCKET` of any S3-style service, a bucket of its own |
| `BENCH_STORE_KEY_ID`, `BENCH_STORE_SECRET` | secret | read and write for that bucket only |
| `BENCH_STORE_PUBLIC` | variable | the owner's age public key. The private one never goes to GitHub |

**The key for cloud sessions:** `scripts/dev/bench_read_key.sh`, on a computer with `~/.config/mentat/bench-store.env`, asks for a
bucket key that only reads (Cloudflare: "Object Read only", for that bucket), checks that it can't write, makes a new age key and
copies the lines for the cloud environment's variables. The environment's network must allow the bucket's host. The public half it prints goes into `evals.yml`, beside
`vars.BENCH_STORE_PUBLIC`. Every session in that environment can read these variables, so none prints
them. After a leak: delete the bucket key at the provider, run the script again, and replace the variables and the public key. Results stored for the leaked key stay readable to whoever has copies of them.

**What a leaked key could do:** Vast has no spending limit per key, so the Vast key could spend the prepaid credit and
destroy the account's boxes. The caps above bind only our own code. Auto top-up stays off.
