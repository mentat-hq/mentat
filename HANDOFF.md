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
   with an issue (label agy) that captures what is left.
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
Any agent can run out of usage mid-task, and the next one starts cold. So:
- Pick work from the GitHub issues queue (open issues labelled `agy`, `claude` or `mentat`;
  `good-for-mentat` = small enough for gemma4:12b). Comment on the issue that you started it.
- Open a **draft PR** right after the first push, with `Closes #N` in the body.
- Keep a progress block at the top of the PR description, updated on every push:
  `Done:` what works and how you checked it. `Next:` the exact next step. `Tried and failed:` dead ends.
- Taking over someone's branch: read its PR notes, `git switch <branch> && git pull`, carry on there.
  Don't start a second branch for the same issue.
- When done: run all checks, mark the PR ready, turn on auto-merge, tell the person.
- New work you discover goes into a new issue, not into this file's task list.

## Branch and PR flow
1. `git fetch && git switch main && git pull --ff-only`, then `git switch -c <agent>/<short-topic>`
   (e.g. `claude/stall-fix`, `agy/ssh-hosts`, `mentat/fix-typo`).
2. Commit on the branch. Run the checks locally (see "How to test").
3. `git push -u origin <branch>`, then open a draft PR to main (Claude: GitHub API; agy/mentat without
   gh: give the person https://github.com/reshdesu/mentat/compare/main...<branch>).
4. When the PR is ready (not a draft): `gh pr merge <n> --auto --squash` (Claude without porcelain gh:
   `gh api -X PUT repos/reshdesu/mentat/pulls/<n>/ccr/auto_merge -f merge_method=squash`; agy/mentat
   without gh: ask the person to click "Enable auto-merge"). It merges itself once CI
   (.github/workflows/ci.yml, job "checks", and real-vscode.yml, job "real-vscode") passes. real-vscode
   runs real VS Code on a GitHub runner only when a PR touches UI files (vscode-extension/, src/mentat/ext/,
   scripts/uicheck/, the real-check scripts); other PRs pass it in seconds. No review approval is needed. A red check blocks
   it: fix and push. The branch is deleted on merge. Repo setting allow_auto_merge is on (Dec 17).
5. After merge: `git switch main && git pull --ff-only`. Only then run Update / `mentat update`
   (it installs from GitHub main, so unmerged local work is overwritten by it).

## Where things stand (Dec 18, 00:00 UTC)
- main = 0.1.206 with #145 (worker line + split view) and #150. Today: #116 hang fix, #119 conductor self-recovery, #120 graceful
  recovery, #117/#124 benchmark, #125 worker step list, #126/#127/#133 by mentat itself, then fixes from
  reviewing that session: #141/#144/#147 rail (line style back; dots fade into dashes, sand/spice,
  centred, a click selects that turn), #142 vsix test covers every file, #143 harness refuses
  commit/merge/push on main, #146 no "done" claims without a worker + `(mentat check: ...)` on unbacked
  git claims, #148 step time includes thinking + no restart of a busy worker, #149 AGENTS.md under the
  3000 chars mentat reads, #150 a message typed mid-run no longer ends the run (#121).
- Benchmark baseline: mentat 11/15 vs Claude 15/15 (docs/self-hosting-benchmark.md). 3 fails were #121
  (fixed by #150). Still open: #122 (checks-bash flails), #123 (review ~190 s). **agy next:** read the
  after-fixes re-run and run the approved review A/B (off vs gemma4:12b, `--reviewer`, PR 153), then decide the
  review default: steps in docs/self-hosting-benchmark.md "Next".
- Dec 18 00:10 UTC: main 0.1.210. #152 lessons file, #153 bench `--reviewer` + same-model review without
  reload, #154 round active dot + uicheck waits 60 s for a cold Chrome, rail fits inside the chat (no dot
  under the arrow or the composer; #157, recipe rail-edges), #158 a restored panel no longer opens into an
  empty worker view and Back always returns to the chat. Open rail edge cases: #156.
- Worker line (0.1.206, #145) + transcript inside the panel (0.1.208): the conductor posts a one-line ack
  (`job_start` event: job, title, ack), then ONE fixed 22px line per worker job (title + mark: dots working,
  "needs you", ✓, ■). Hover/click the mark = step checklist overlay. Click the title = the worker transcript
  inside the mentat view (media/worker.js `mentatWorker.mount`): a drill-down page with a back button (Esc)
  when narrow, a second column beside the chat at 600px+ (panel.css `body.wv-open`). Its reply box steers the
  running worker (`worker_steer`). "Open in editor" in its header is the only path to the editor tab
  (worker.html). Steps come from the worker's `checklist(steps, done)` tool, else an accepted plan, else four
  phases ticked from real activity. Checks: recipes worker-chips, worker-split (narrow), worker-wide
  (`"width": 900`), tests/test_worker_chips.py; real gemma run: scripts/uicheck/real/.
- Lessons: `.mentat/rules.md` lists rules from mentat's own logged mistakes (issue per rule, under
  3000 chars, loaded into every run). The gemma-written docs/evolution roadmap was removed (#149).
- Session logs: `~/.local/share/mentat/sessions/<id>.json` (chat) and `<id>.workers/<time>.json` (one per
  worker run: brief, summary, cancelled, actions, timeline, messages). Read these, not the code, to
  analyse a session.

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
- Version: mentat has one version. `vscode-extension/package.json` is the source; `build_vsix.py --bump`
  (or `--sync`) copies it to pyproject.toml, `__init__.py` and uv.lock, and tests/test_version.py checks it.
  The model is told its version (src/mentat/version.py); the extension passes its own in MENTAT_EXT_VERSION.
  On a merge conflict in any of them, take main's and re-run `--bump`. No SHAs here (they go stale).
- Built: single-model orchestrator + disposable worker (on by default, setting `mentat.orchestrator`),
  SSH phase 1 (`remote_read`/`remote_write`/`remote_exec` when ~/.ssh/config has hosts, remembered users
  in ~/.config/mentat/ssh_users.json), rules + attribution, remembered approvals, steer/stop/queue,
  pasted images (persisted), worker lines with a step popover and a split-view transcript (see "Where things stand"), Stats popover, uicheck phases 1-3.
- Run control (0.1.171): Stop reaches the worker; failed edit gets one nudge; ReadBudget caps paging at
  900 lines; first edit on main/master moves to a `mentat/<task>` branch (MENTAT_ALLOW_MAIN=1 opts out).
- Tests: `uv run --group dev pytest -q` = 279 tests (Dec 17). uicheck runs in CI when Chromium is present.
- Ollama on odin has `OLLAMA_FLASH_ATTENTION=1` and `OLLAMA_KV_CACHE_TYPE=q8_0`
  (/etc/systemd/system/ollama.service.d/mentat-tuning.conf).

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
- `vscode-extension/extension.js`: extension host (spawns `mentat agent --json`, `_onAgentEvent`,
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
- Extension changes: `python3 scripts/build_vsix.py --bump --install` (the bundled .vsix must match;
  `test_vsix_in_sync` fails otherwise), then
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
