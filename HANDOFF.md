# mentat handoff

Shared notes for every agent on this repo: Claude, Antigravity (agy) and mentat itself (gemma4:12b).
Read this, then AGENTS.md. ARCHITECTURE.md has the diagram. Keep this file under 10 KB so a 12B model
can read it in one go. It holds current state and how to work, not history: history is `git log` and
the merged PRs. Edit it with small replace_in_file changes. Never paste read_file line numbers into it.

## Rules (read first)
1. Before any change: `git fetch`, `git status`, `git log --oneline -5`. If files you didn't change are
   modified, commit them as "WIP from <agent>" on a branch or ask. Never discard someone else's work.
2. Never work on main. One branch per task, from the latest origin/main. No git worktrees unless the
   person asks.
3. Push your own branch as often as you like (after every meaningful step). Never push to main (it is
   protected and rejects it). Merge only through auto-merge (`gh pr merge <n> --auto --squash`), which
   waits for CI "checks"; never merge red. The person wants zero open PRs: finish each PR, or close it
   with an issue (Agent agy) that captures what is left.
4. Small commits, one change each, a clear message, ending with a Co-Authored-By line (AGENTS.md).
5. Test before saying it works (see "How to test"). Say what you did not verify. Warnings are never
   ignored: fix them or report them.
6. Write files in small parts: replace_in_file for edits; for a big new file, write_file the first part
   and append_file the rest. Ollama does not stream tool-call arguments, so one huge write looks like
   minutes of silence.
7. Fully offline at runtime: the agent and extension talk only to 127.0.0.1 (Ollama). No http modules in
   the extension (a test bans them); use CLIs like `ollama ps` and `nvidia-smi`.
8. Dune theme, readable in dark and light (use the `--m-*` palette vars). No layout shift: fixed sizes,
   reserved slots, overlays.
9. Never put the person's email in external requests. Git identity is repo-local.
10. Tests are headless only: never open windows on the person's display.
The full rule list the agent itself follows is DEFAULT_RULES in src/mentat/agent.py.

## Continuous handoff
Status notes for your PR go in a new file `handoff.d/<topic>.md` (see handoff.d/README.md), not in this file: shared lines
are what made PRs conflict. Read them all with `cat handoff.d/*.md`.
Any agent can run out of usage mid-task, and the next one starts cold. So:
- Pick work from the GitHub issues queue (open issues whose Agent field is `agy`, `claude` or `mentat`;
  `good-for-mentat` = small enough for gemma4:12b). Comment on the issue that you started it.
- Keep WIP on your pushed `<agent>/<topic>` branch — **no draft PRs** (max 1 open PR per agent).
- Pre-verify locally (`scripts/prepush.sh` + `python3 scripts/ci_guards.py --pr-body "$BODY"`) before opening a PR.
- Open a ready PR with `Closes #N` (or `Refs #N` + `Left on #N: ...`) and arm `gh pr merge <n> --auto --squash` in the same step.
- **10-minute PR SLA:** If a PR is draft, un-armed (without `needs-review`), conflicting, or red >10 min after open, fix it in one verified push or close it (`gh pr close <n>`) and record leftovers on the issue. Armed PRs with active green CI / merge-queue runs wait normally.
- Taking over someone's branch: `git switch <branch> && git pull`, carry on there; don't start a second branch for the same issue.
- New work you discover goes into a new issue, not into this file's task list.

## Branch and PR flow
1. `git fetch && git switch main && git pull --ff-only`, then `git switch -c <agent>/<short-topic>`
   (e.g. `claude/stall-fix`, `agy/ssh-hosts`, `mentat/fix-typo`).
2. Commit on the branch. Run the checks locally (see "How to test").
3. `git push -u origin <branch>` (after `scripts/prepush.sh` + `ci_guards.py --pr-body` pass), then open a ready PR to main (no draft PRs; agy/mentat without gh: give the person https://github.com/mentat-hq/mentat/compare/main...<branch>).
4. Immediately arm auto-merge in the same step: `gh pr merge <n> --auto --squash` (Claude without porcelain gh:
   `gh api -X PUT repos/mentat-hq/mentat/pulls/<n>/ccr/auto_merge -f merge_method=squash`; agy/mentat
   without gh: ask the person to click "Enable auto-merge"). It merges itself once CI
   (.github/workflows/ci.yml, job "checks", and real-vscode.yml, job "real-vscode") passes. real-vscode
   runs real VS Code on a GitHub runner only when a PR touches UI files (vscode-extension/, src/mentat/ext/,
   scripts/uicheck/, the real-check scripts); other PRs pass it in seconds. No review approval is needed. A red check blocks
   it: fix and push. The branch is deleted on merge. Repo setting allow_auto_merge is on (Dec 17).
5. After merge: `git switch main && git pull --ff-only`. Only then run Update / `mentat update`
   (it installs from GitHub main, so unmerged local work is overwritten by it).

## Where things stand (Dec 18, night, for agy)
- FIRST next session: restart mentat's self-fix queue on the new main once 275, 236 and 294 have landed.
  Before that, commit `bench/selfhost/drive.py` (still untracked in the odin worktree
  `.worktrees/self-fix`) through a PR, make sure nemotron review is on, score each run against the issue's own
  checks, and write the results into `docs/self-hosting-benchmark.md`. The queue is stopped (Dec 18, 18:48 EST, issue 8 was
  mid-run with no PR); remove `~/.cache/mentat/selffix/PAUSE` before restarting.
- SECOND: issue #296, the reviewer as stateless tripwires (P1; the person wants it "sooner than later").
- Merged today: release 277 (0.1.251; carried 237, 241, 246, 249, 253, 254, 256, 260, 265, 267), 274
  (real-vscode in 6 shards, about 10 min), 268 (context overflow guard), 279 (status icons follow the mode),
  281 (SSH terminal resumes), 285 (GPU job memory watch), 286 (PR template + issue-link check).
- PR queue, in this order, one at a time:
  1. 275 version at install (version becomes 0.2.N from package.json major.minor + commit count; no committed
     vsix, no `--bump`). Armed for auto-merge. If it conflicts again: merge main in, keep
     `dynamic = ["version"]`, package.json version 0.2.0, no vsix, run `uv lock`. After it merges run
     `mentat update` on odin and check `mentat --version` and
     `code --list-extensions --show-versions | grep mentat`. That update is still owed.
  2. 283 theme rule (armed). Its only red was steer-mid-run (#282), fixed in 275: merge main in after 275.
  3. 236 reviewer tiers: merge main in (take main's version files, no bump). It also holds the reviewer eval
     (`bench/selfhost/review_eval.py --run/--fixup`, `vast.py run --review-eval`).
  4. The one-accent UI PR and the single status icon belong to the UI thread; the person wants the status
     and hardware icons merged into one.
- Closed without merging: 280 (mentat's fix for #156 left a debug console.log, both checks red; #156 open).
- Why PRs were slow, and what changed: every extension PR committed a version bump and a vsix, so each merge
  conflicted with all others (275 ends that); real-vscode took 35 min (274); ten PRs were bundled; several
  agents pushed to one branch; the gate had timing races (#282, #288, #289; rail settle and covered-region
  fixes are in 275). Not yet done: `checks` takes 9 min, 8 of them the uicheck step, which is not parallel.
- Parked: #288 flaky checks, #213, #269, #276, #287 (hatch-vcs instead of our commit-count code), the
  issue-link check is not yet a required check, a release workflow (GitHub Releases are stale), #5 (reopened:
  PR 273 only did vision.py), `docs/self-hosting-benchmark.md` still lacks the self-fix results.
- Reviewer: the person picked nemotron-3-nano:4b (verdict eval: 13/22 broken diffs caught, 2/15 good ones
  flagged), with qwen3.5:4b (20/22, 10/15) as the swap through the existing setting (`--reviewer NAME` or
  `mentat.reviewer`); `mentat setup` downloads nemotron. All of that is in 236. Review is on by default
  from 236 on (the person tests it while stage two runs); `--reviewer off` turns it off. It only advises. Its points go to the worker for one fix-up run (`reviewer.note`). Verdict eval
  results are in `~/.cache/mentat-bench/results/reveval-a-vast-high` on odin. Stage two (does the worker
  break good diffs or repair bad ones with the notes) is built in 236 and needs an approved rental plan.
- odin froze on Dec 18 (RAM: Ollama's prompt cache and context checkpoints). Now: `gpu-run.sh` stops a job
  under 2 GB free RAM (`~/.cache/mentat/gpu-run.log`), Ollama caches are capped
  (`/etc/systemd/system/ollama.service.d/mentat-ram.conf`), real-check scratch is on disk.
- Self-fix queue: stopped for the night; when running it lives in (systemd scope mentat-selffix.scope; `status.sh` and STATUS.md in
  `~/.cache/mentat/selffix/`). Unaided fixes so far: 0. Its PRs are never auto-merged: review them first.
- The person's standing rules: PRs merge fast with no check loosened; zero open PRs (finish, or close with an
  issue with Agent agy); every PR says `Closes #N` or `Refs #N` (or has the `no-issue` label); no big bundled
  PRs; one agent per branch; a UI change needs the fidelity gate (>= 90) in real VS Code, ending with
  `--my-profile`, and every new UI element follows the mode colour (`var(--mode-accent)`), Dune theme, icons
  over text; "released" means installed on odin; warnings are fixed, never hidden; never skip git hooks;
  rentals only through `vast.py plan` ids the person approved, or `plan --auto` ones (<= $2, inside $10/week); benchmarks run on rented
  GPUs, odin's GPU is for self-fix runs; KISS.

## Role factorial round 1 (#366, Dec 19 overnight)
- Status, spend and the morning collection steps are in the #366 comment of Dec 19 04:50 ET. Scripts and cell files: `~/.cache/mentat-bench/factorial/` (driver.py, rescore.py, analyze.py, *.cells). Results: `~/.cache/mentat-bench/results/factorial-*`.
- All boxes self-destroy (on-box watchdog + plan cap). A final `vast.py sweep` runs at 07:45 ET Dec 19. Nothing new launches. Hold batch D and confirmation runs until the noise bar is known (cGGN seeds 42/44/45, cGGG 42/43/44).
- Nemotron-3-nano:4b as worker is near zero (untuned 2/72 task runs, tuned think-off 0/36). Best-of-N nemotron was skipped. PR 410 (text tool-call recovery) has main merged and auto-merge armed.
- Bug to file: a Vast rent call that reports "not rented" can still create a box (66760995 on Dec 19). `vast.py sweep` catches it; the launcher should list instances by label after a failed rent.

## Current state
- Dec 18 (reactions mean one thing): the conductor's `react` tool takes only 👀 seen it, looking into it;
  👍 got it, working on it; ✅ done, nothing more needed; ✋ stopped, as you asked (`orchestrator.REACTIONS`,
  an `enum` in the tool schema). Anything else is rejected: the model gets a tool error once and is asked again,
  then the message gets 👍. A stop gets ✋ by itself, a steer 👍. Hovering (or focusing) a reaction shows its
  meaning in a small sand-edged hint (`.msg-react[data-hint]`, panel.css); panel.js keeps the same four meanings.
  Checks: tests/test_react.py, recipe reactions (with the new `hover` step).
- Dec 18 (worker worktrees, `mentat.workerWorktrees`, on by default with the orchestrator): a worker's first change
  (a write, or a command not on the allow list) moves the work into `<repo>/.mentat/worktrees/<slug>` on branch
  `mentat/<slug>` (src/mentat/worktree.py; excluded via .git/info/exclude). The person's checkout is never switched.
  The harness commits a checkpoint per finished checklist step and per worker run; the step popover lists them with
  "Undo to here" (`restore_checkpoint`, a new commit, so it can be redone). The chat keeps its worktree across
  workers and reloads (`<session>.workers/worktree.json`); New chat starts fresh. Tests: tests/test_worktrees.py,
  recipe checkpoints (also in real VS Code).
- Dec 17 (0.1.198, graceful recovery): Ollama dropping mid-run (crash, restart, evicted model, HTTP 5xx)
  no longer ends the task: `Agent._wait_for_ollama` waits up to `OLLAMA_WAIT_SECONDS` (180) with
  heartbeats, then redoes the same step (max 3 outages per run); Stop works while waiting; a rejected
  request (404 etc.) is not retried. A task that never finished (agent crash/kill, VS Code window reload)
  leaves `<session>.inflight.json`; the next agent start adds a chat note with the task and the files git
  sees as changed and emits `interrupted`, so "continue" picks it up. The extension turns an unexpected
  agent exit mid-task into a `cancelled` message and restarts the agent. Tests: tests/test_graceful_recovery.py.
- Dec 17 (0.1.197, conductor handles hangs): `Orchestrator._watchdog` runs beside each worker. When the
  UI sees no activity (`JsonUI.last_activity`, `_is_activity`) for `STALL_SECONDS` (180) and nobody is
  waiting on the person, it retries the stuck step (`worker.retry`, which now also kills a running
  command and skips a stuck review), then on the next stall restarts with a fresh worker and a failure
  note (`MAX_RESTARTS` 2), then stops and says why. The person only sees "(conductor: ...)" lines; the
  panel's "might be hung" bar is off in orchestrator mode except when the backend goes silent for 90 s.
  The front model has `retry_step`/`restart_worker`/`stop_worker`; typed "retry"/"do last step again"
  goes straight to `retry_step`. Tests: tests/test_conductor_hangs.py.
- Dec 17 (0.1.196, hang fix): in orchestrator mode the worker's `_wait` and json_repl's main loop both
  read one queue, so an approval click could be dropped (worker waited for hours on "Running command") and
  questions typed mid-run were held. Now the stdin reader files card replies (`REPLY_TYPES`) by id in
  `JsonUI._replies`; `_wait` never reads the main queue and sends `heartbeat` events. The front model gets a
  `Live worker status` line (`Orchestrator.status_line`, from `ui.waiting`/`ui.current_tool`) and never
  starts a second worker mid-run. `run_command` reads output on a thread: hard deadline (cap
  `MAX_COMMAND_SECONDS`), kills the whole process group, `TIMED OUT` result; a bare file path (or
  `bash -c "file"`) is read instead of run. Tests: tests/test_hang_regressions.py.
- Dec 17 (0.1.188): Ghost chat = switch in the middle of the new-chat screen (pick before the first
  message; locked after; pill above the composer while on; saves no session/history/worker logs). New chat
  returns to a normal chat. History: x on Recent chats, multi-select delete, Clear all, `mentat.historyKeep`.
  Starters: 8 defaults in the webview (DEFAULT_STARTERS) + markdown files in `.mentat/starters/` (repo)
  and `~/.mentat/starters/` (user), front matter label/icon/hint/pin, body = prompt, file name = `/id`.
  Pinned first (menu pins, then file pins), then repo, user, defaults; max 8; right-click hides. Menu
  "Starters..." adds (creates the file and opens it), pins, hides, edits. Issue #100: read other tools'
  prompt files. Menu slimmed (PR 82), dev channel "Try PR" (PR 97). Research issues #83-#87 (agy).
  Open bugs: #91 timer, #92 stall watchdog off during review, #93 stale summary, #94 Node 20 actions.
- F5 runs the working tree: `git pull` first. A stale checkout looked like "F5 shows an old version".
- Version: mentat has one version, made at build time and never committed: major.minor from
  `vscode-extension/package.json` (patch stays 0) + the commit count (src/mentat/vsix.py). The wheel build
  (hatch_build.py) sets it and packs mentat/ext/mentat-agent.vsix with it, so PRs bump nothing and don't
  conflict over it. The model is told its version (src/mentat/version.py); the extension passes its own in
  MENTAT_EXT_VERSION. No SHAs here (they go stale).
- Built: single-model orchestrator + disposable worker (on by default, setting `mentat.orchestrator`),
  SSH phase 1 (`remote_read`/`remote_write`/`remote_exec` when ~/.ssh/config has hosts, remembered users
  in ~/.config/mentat/ssh_users.json), rules + attribution, remembered approvals, steer/stop/queue,
  pasted images (persisted), worker lines with a step popover and a split-view transcript (see "Where things stand"), Stats popover, uicheck phases 1-3.
- Run control (0.1.171): Stop reaches the worker; failed edit gets one nudge; ReadBudget caps paging at
  900 lines; first edit on main/master moves to a `mentat/<task>` branch (MENTAT_ALLOW_MAIN=1 opts out).
- Tests: `uv run --group dev pytest -q` = 279 tests (Dec 17). uicheck runs in CI when Chromium is present.
- Ollama on odin has `OLLAMA_FLASH_ATTENTION=1` and `OLLAMA_KV_CACHE_TYPE=q8_0`
  (/etc/systemd/system/ollama.service.d/mentat-tuning.conf).

## Rental evals run themselves (dev tooling)
Weekly rental budget (person, Dec 19; ledger starts Dec 18 22:15 ET, first period to Mon Dec 28, then the person
reviews it): plans of $2 or less inside $10/week (Monday 00:00 ET) are pre-approved
(`vast.py plan --auto`, `vast.py week`); bigger ones still need their yes. Every run is posted to the "Rental spend
ledger" issue. Vast auto top-up is on ($10 at $5), so the hourly `vast.py watch` flags a second top-up in a week,
outside spend or foreign boxes there too. Evals that need a rented GPU are issues of Type Eval with an `eval` spec block. Mondays a timer on
odin plans them within $10 and opens one "Eval batch" issue: small plans run pre-approved, the rest after the
person's 👍. An hourly timer runs them one box at a time through `vast.py run` and comments results on each issue. Score them at check-in; never
watch runs. Queue at Dec 19: #338 reviewer stage two (runnable), #339 triage model (blocked on the triage bot).
26B on the odin twin is running outside the queue (#291, PR 317). Details: docs/rental-evals.md.

## Panel bug queue (paused Dec 19 for the refactor)
The person put the agent.py refactor and the agent<->panel events schema first (Dec 19 04:12 UTC). The panel
queue is paused: no new panel.js/extension.js changes until the schema lands.
- Merged Dec 19: 294 one accent, 327 (#213 Stop keeps queue), 330 (#282 steer before run), 337 (#307 worker tail).
- In flight, armed: 333 (#313/#303/#300/#305 live worker line), 343 (#306/#310 report line, steady live bar),
  346 (#321-323 Settings sections/icons/plain words), 347 (#312 rail moves one turn per scroll step).
- Paused, in order: #288 (soak real-vscode 10x on main via workflow_dispatch, close if all green; run 1 of 10 RED:
  stop-keeps-queue-light-paused 40, actual missing .done-foot/#turnRail, i.e. Stop landed before the first turn
  finished; also scored 40 once on PR 347; make that recipe wait for the first turn before Stop),
  #156 rail edge cases, #293 single status icon, #295 pasted-text chip, #301 worker pane = main chat, #320.
- Borderline states that dip to 85 by run: `#cxBtn`/`#ovBtn` lit-or-not timing (approval-remembered,
  shai-hulud-escapes, overview `#liveAction`). Make those recipes deterministic before more approvals.

## Dropped and frozen (Dec 19, person)
- The Oracle dev box ("oracle-arm") plan is dropped: dev tools stay on odin, and rentals cover parallel test runs.
- The triage gym (`scripts/dev/triage_gym.py`) is not to be expanded, with one exception the person approved on Dec 19: a frozen local test set from public repos (see the triage bot section).
- The pre-push suite-time check is advisory: it prints a warning and never blocks a push (#420).
- Fix causes, add little: flaky required checks and too many open PRs are what the watchers (pr-watch, stall check, loops ledger) exist to cover.

## Issue metadata
Type (Bug/Feature/Task, plus Eval for the rental eval queue), Priority (P1-P3), Effort (S/M/L) and Agent (claude/agy/mentat) are native issue fields, not labels. Only flags stay labels (`no-issue`, `needs-review`, `needs-triage`, `mentat-selffix`). `.github/workflows/issue-triage.yml` flags issues missing a field.

## Issue triage bot (dev tooling)
Open issues should carry Type, Priority, Effort and Agent. `scripts/dev/triage.py` fills missing ones with the local model through the headless `mentat --json` CLI and logs overrides. How to run, reinstall or remove it: docs/issue-triage.md.

**State (Dec 19, end of night):**
- Merged: PR 379 (triage through the CLI), 406 (CLI fixes #375/#376/#380: piped stdout carries only the answer, an answer left in thinking is recovered, `--temperature`/`--seed`), 411 (triage gym + fixed folder: run spread 0 pts), 427 (prompt v2, one question per field with unsure).
- Gym scores, nemotron-3-nano:4b, 49 hand-labelled GitHub issues: Type 71% (majority 45%), Priority 52%, Effort 54%, Agent 12% (a keyword rule only reaches the 57% majority). ADO: area 85%, priority 55%, kind 84%.
- **Timer stays OFF.** Nothing is written automatically: Type is under the 80% gate (Fable review). Priority and Effort are suggest-only. Writes would get a `triage:auto` tag and never overwrite a person's value. `triage.py` passes `--temperature 0 --seed 1`, so it needs a mentat with PR 406 (`mentat update`).
- Issue fields on the 31 issues opened Dec 19 were set by Claude by hand (the person approved). #382 was merged into #394, #398 into #431, #418 into #403, and #402 was closed as done.

**Next (in order):**
1. Public-repo test set (approved, not started): kubernetes, rust, TypeScript, flutter, vscode, dotnet. Use Fable's plan on #403: authenticated read-only fetch with PRs filtered out, title and body only (strip `/kind` and other bot commands and template headers), Type everywhere, Priority only for k8s, flutter and rust, Effort from TypeScript's Effort labels or linked PR size, a reject class from state_reason. Eval only from issues created after Jan 2026 (nemotron 4B's pretraining cutoff is Sep 2024), with older issues for future training. About 400-500 eval items, frozen on odin in `~/.cache/mentat/triage-data/` with a manifest. Report the 49 mentat issues separately as the gold set. Skip Jira for now. Label names were checked Dec 19 (k8s `kind/*` and `priority/*`, rust `C-*` and `P-*`, TS `Bug`/`Suggestion`/`Effort: *`, flutter `c: *` and `P0-P3`, vscode `bug`/`feature-request`/`debt`, dotnet `bug`/`api-suggestion`).
2. Fable's Nemotron A/Bs, one change at a time on the gym: instructions after the issue text, a per-field enum `format` schema (test think on/off with /api/chat vs /api/generate), 3-5 few-shot examples per confused class, field order type then effort then priority, logprob scoring, and think on at temperature 1.0 vs off at 0.
3. Agent needs redefining: have a second person re-label about 30 issues before using it.

## Next tasks (priority order; each should be a GitHub issue)
- #121 first (mid-run message ends the run), then #122, #123. Then the dots-rail fixes.
- Self-hosting benchmark (project goal: mentat works on itself, close to Claude on scoped tasks):
  design and status in docs/self-hosting-benchmark.md. Code in bench/selfhost/.
0. Redo #70 (split webview out of extension.js) from main, then #83-#87 (cache-friendly prompt, fixed num_ctx, chunked masking,
   typed tool errors, fresh-worker retry).
1. Async worker + queue-free orchestrator chat (#62). Today `orchestrator.run()` calls `worker.run()` on the
   json_repl thread, so messages typed while a worker runs are queued as Steer instead of reaching the
   orchestrator. Run the worker on a background thread (`OLLAMA_NUM_PARALLEL=2` so both gemma4:12b
   contexts are served), drop the queue in orchestrator mode, let the orchestrator answer at once or
   call `steer_worker` live.
2. Harness checks from the homelab gemma4:12b postmortem (#63): observe before editing, validate after
   edits, flag whitespace-only diffs, remember cross-node deploys.
3. UI self-test leftovers (#5): assert-first habit and narrow set-of-marks vision checks for gemma4.
4. Remove the dead Cline code (#10): `vscode.py` still has a Cline config section and `CLINE` id,
   `cli.py` `mentat use` calls `vscode.cline_model()`, `ollama.py` docstring. pyproject is clean.
5. README sections for rules, attribution, PR-only main (#12).
6. SSH phase 2 (#8): password/sudo/host-key prompts as panel cards, tmux long jobs, Hosts panel.
7. Model catalog (#9): models.json per VRAM tier (8/12/16/24 GB), one-click Try it with local bench,
   confirm and Undo. Never download or switch silently.
8. Not done yet: offline trial on the work PC, Windows end-to-end.

## Code map
- `src/mentat/agent.py`: Agent.run/_run loop (MAX_TURNS 200, auto-compact at 85%), chat() streaming
  with `progress` events (phase, tokens, tok/s, silent seconds, GPU %), tools, approvals and remembered
  rules (~/.config/mentat/access.json `command_rules`), DEFAULT_RULES, sessions, `json_repl` (the JSON
  protocol: `task`, `steer`/`unsteer`, `cancel`, `retry`, approvals; events `progress`, `steered`,
  `done`/`cancelled` with `actions`).
- Harness (Dec 17): `outline.py` (outline tool + code map; `replace_lines` in agent.py), `plan.py`
  (`submit_plan`, big-file edit gate, step-per-worker big plans), `checks.py` (checks after edits, 3 repair
  tries), `reviewer.py` (other-family model reviews the diff once). Worker logs: `<session>.workers/`.
- `src/mentat/orchestrator.py`: orchestrator chat with `dispatch_worker` / `steer_worker`; spawns a fresh
  `Agent` per job with the user's request verbatim; workers can't spawn workers. Emits `run_start`; the
  agent emits `tool_start`/`tool_end`; the panel draws them as run cards (panel.js "Worker step list").
- `src/mentat/ssh.py`: ~/.ssh/config hosts, per-host rules (~/.config/mentat/hosts.json: normal / read-only /
  ask), `decide()` for every remote read/write/exec, ControlMaster sessions, Hosts view snapshot, host-key /
  password / sudo prompts as `ssh_prompt` cards, tmux jobs (`remote_job_start/status`), live activity
  (`ACTIVITY`: what runs now, Stop) and the one-click terminal (`terminal_argv`). docs/ssh.md.
- `src/mentat/access.py`: outside-project reads, credentials, .env masking, command rules.
- `src/mentat/mcp.py`: stdio MCP client, config discovery (Claude, Kiro, agy), ask once to start.
- `vscode-extension/media/chatview.js` (`window.mentatChat`): the chat's shared parts (scroll area with no
  scrollbar + turn rail + jump arrow, live line, composer, message). panel.js and worker.js both build from it,
  so the worker view is the main chat pointed at the worker. Change chat look/scroll there, not in either copy.
  Worker view: fixed progress line under the header (click = full step list overlay), same live line as the chat.
  Worker prompt starts with WORKER_ROLE (it is fedaykin; steers are labelled "(From the person ...)" or "(From
  mentat ...)"); a message typed in the worker view is also copied to the conductor; reports reach the conductor
  as "fedaykin's report: ...". Real check: scripts/uicheck/real/worker-chat.json.
- `vscode-extension/extension.js`: extension host (spawns `mentat --json`, `_onAgentEvent`,
  `_onWebviewMessage`, menus) + the whole webview in `_getHtml` (one template literal: no backticks or
  `${` in webview code; double every backslash, e.g. "\\n" and /\\s+/).
- `bench/selfhost/`: self-hosting benchmark (docs/self-hosting-benchmark.md).
- `bench/`: hard bench (`run.py`, `tasks_hard.py`) and `bench_orchestrator.py` (model-pairing matrix).
- `scripts/uicheck/`: headless UI tests (see below). `scripts/build_vsix.py`: build/bump/install.

## Try a PR
Menu "Try PR" / `mentat try N|main`: a green PR into VS Code profile "mentat dev" (own venv
and extension id, devchannel.py); prod untouched. Dev Update = back to main.

## How to test
- Try changes without committing: F5 ("Run mentat extension") runs vscode-extension/ and the agent
  from src/ in ~/mentat-demo (menu says "dev"). Or `python3 scripts/build_vsix.py --try`, then reload the window.
- Every change: `uv run --group dev pytest -q`; `node --check vscode-extension/extension.js`;
  `node scripts/webcheck.mjs vscode-extension/extension.js` (evaluates the webview template, catches
  escaping bugs node --check misses). CI runs the same.
- Extension changes: `python3 scripts/build_vsix.py --install` to try it in your VS Code (nothing to
  commit), then
  `node scripts/uicheck/run.mjs scripts/uicheck/recipes/*.json` (headless Chromium, fake Ollama, dark and
  light; PASS/FAIL, exit 1 on failure). Fuzz: `node scripts/uicheck/fuzz.mjs --seed 42 --actions 8
  --theme dark,light`. Pixel baselines: `scripts/uicheck/pngdiff.py`, approve with
  `node scripts/uicheck/approve.mjs`. Turn a saved session into a recipe:
  `python3 scripts/uicheck/replay.py SESSION.json -o recipe.json`.
- Mockups and UI fidelity (docs/mockups.md): every recipe shot is a UI state. CI real-vscode scores each one
  0-100 against its approved mockup (scripts/mockups/approved.json) and fails under 90. Gallery of every state,
  dark/light, 300/420/640 px: `node scripts/mockups/build.mjs`, page https://claude.ai/artifact/BiizciY6yCt3ktBbS8KGKC.
- Real VS Code (any UI change, and to reproduce a bug seen in VS Code):
  `node scripts/vscode-real-check.mjs RECIPE.json [--installed|--vsix F|--ext DIR] [--theme dark,light]`
  (final check of a UI PR: add `--my-profile` for the person's own settings/theme/extensions/scaling;
  `--show` to watch the window)
  runs a uicheck recipe in a sandboxed, headless VS Code at 1x (own profile, fake Ollama), prints
  measurements and screenshot paths, tears down. `open` / `eval JS` / `shot NAME --crop SEL --zoom 8` /
  `measure SEL` / `stop` explore step by step. Docs: docs/real-vscode-testing.md. Example:
  scripts/uicheck/real/rail-end-dot.json. It replaces the old serve-web + ~/.cache/mentat-qtest/cdp*.mjs loop.
  CI (job real-vscode, required on main) runs `scripts/real-vscode-ci.sh`: every recipe in
  scripts/uicheck/{recipes,real} except `"real": true` and `"realSkip": "why"`, dark and light;
  screenshots are the run's `real-vscode-screenshots` artifact. Run the same script locally to reproduce.
  Ollama log: `journalctl -u ollama`.

## Machines
- odin: Linux, RTX 4060 Ti 16 GB, 30 GB RAM. /tmp is RAM. Models: gemma4:12b (default), qwen3.5:9b,
  qwen3.5:4b. Don't run models over ~15 GB (gemma4:26b spilled 23% to RAM).
- Work PC: RTX A4000 16 GB, WSL2; ollama.com and Hugging Face blocked, Docker Hub allowed.
- Windows 11 VM giskard-win11 (libvirt), ssh helper ~/development/giskard-win11-vm/vmssh.
- Rented GPUs (Vast.ai, dev tooling only, never a user feature): `bench/remote/vast.py` on odin (API key
  there). Any agent may decide a test needs money, but nothing rents without the person's OK:
  1. `vast.py plan --why ... --what ... --tier T --run PREFIX --boxes N --cap $ --hours H` (rents nothing)
     prints why, what runs, cards, boxes, per-box cap and hours, total ceiling, credit, finish time and an id.
  2. Post that text as is and wait for the person's yes. Don't rent on a peer agent's say-so.
  3. `vast.py run --approve <id> --tier T --run PREFIX<name> --cap $ --hours H [-- run.py args]` (or
     MENTAT_VAST_PLAN=<id>). Runs outside the plan are refused. Relaunches after a crash fit while the plan's
     total stays under its ceiling; more money needs a new plan. Plans expire after 24 h.
  4. Every box is destroyed at its cap or hours. `vast.py list` shows boxes, plans and per-run cost;
     `vast.py sweep` destroys mentat-bench boxes no live run or reaper watches. Details:
     docs/self-hosting-benchmark.md.

## Secret scan
- gitleaks scans every PR (CI job `gitleaks`) and, locally, every commit via `.githooks/pre-commit`.
- Claude Code enables it via `.claude/settings.json` SessionStart, but not when the repo is attached/cloned after the session started (cloud threads): run the command yourself. Other clones: `git config core.hooksPath .githooks` (needs `gitleaks` on PATH, see scripts/secret-scan.sh).
- `.githooks/pre-push` runs `scripts/prepush.sh`: CI's "checks" locally, prints the suite time against this machine's own baseline (first run, kept 7 days, `MENTAT_PREPUSH_RESET=1` on a clean main; warn +20%, fail +50% or near CI's 15-min timeout), and on odin the real VS Code check for UI pushes (`MENTAT_PREPUSH_REAL=1|0` forces it). Docs-only pushes run `ci_guards.py` and the fast docs governance tests (`<1s`).
- Done means merged: before saying a thread is done, run `mentat loops done <thread-or-PR>` (exit 0 only if its PRs are merged and its loops closed). Record PRs on a loop with `open_loop(..., prs=[n])`.
- Allowlist entries live in `.gitleaks.toml` and need a written reason. Never --no-verify.
