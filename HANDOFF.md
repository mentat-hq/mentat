# mentat handoff (updated 2026-12-17, extension 0.1.171)

Shared notes for every agent on this repo: Claude, Antigravity (agy) and mentat itself (gemma4:12b).
Keep this file short (under 10 KB) so a small model can read it in one go. Never paste read_file
line numbers into it. Edit it with small replace_in_file changes, not a full rewrite.
Architecture diagram (panel, agent, tools, approvals, MCP, Ollama, tests, planned parts): ARCHITECTURE.md.

## Rules (read first)
1. Before any change: `git status` and `git log --oneline -5`. If files you didn't change are modified,
   commit them as "WIP from <agent>" or ask. Never discard someone else's work.
2. Small commits, one change each, a clear message, ending with a Co-Authored-By line.
3. main is protected: no direct pushes. Work on a branch, push it, open a PR (see "Branch and PR flow").
   The Update button / `mentat update` installs from main, so main must always work. Ask the person
   before pushing anything.
4. Test before saying it works (commands in "How to test"). Say what you did not verify.
5. Write files in small parts: replace_in_file for edits; for a big new file, write_file the first part
   and append_file the rest. Big tool calls take minutes with nothing visible.
6. Fully offline at runtime. The agent and extension talk only to 127.0.0.1 (Ollama). No http modules in
   the extension (a test bans them); use CLIs like `ollama ps` and `nvidia-smi`.
7. Dune theme, readable in dark and light. No layout shift: fixed sizes, reserved slots, overlays.
8. Never put the person's email in external requests. Git identity is repo-local.
9. The person's standing rules: never create git worktrees unless asked; warnings are never ignored
   (fix or report them); never work on main, one branch per task from the latest origin/main. The full
   list the agent follows is DEFAULT_RULES in src/mentat/agent.py.

## Branch and PR flow
1. `git fetch && git switch main && git pull --ff-only`, then `git switch -c <agent>/<short-topic>`
   (e.g. `claude/stall-fix`, `agy/ssh-hosts`, `mentat/fix-typo`).
2. Commit on the branch. Run the checks locally first: `uv run --group dev pytest -q`,
   `node --check vscode-extension/extension.js`, `node scripts/webcheck.mjs`.
3. `git push -u origin <branch>` and open a PR to main (Claude: GitHub API; agy/mentat: give the
   person the compare link https://github.com/reshdesu/mentat/compare/<branch>).
4. CI (.github/workflows/ci.yml, job "checks") must pass. No review approval is needed; the person
   merges with one click (squash). Never merge your own PR unless the person says so.
5. After merge: `git switch main && git pull --ff-only`, delete the branch. Only then run Update.
   A push to main is rejected; if that happens, move your commits to a branch and open a PR.

## Current state
- `origin/main` is at `df845ef` (**0.1.170**), clean, all PRs (#14-#59) squash-merged and CI green.
- Installed locally: extension **0.1.170** (desktop VS Code + `~/.vscode-server`), CLI via
  `uv tool install --force .`.
- Tests: `uv run --group dev pytest -q` = **209 passed, 1 skipped** (includes `test_vsix_in_sync` so CI
  fails if `src/mentat/ext/mentat-agent.vsix` is stale); `uicheck` = **12/12 passing** in CI.
- Ollama on `odin`: `OLLAMA_FLASH_ATTENTION=1` + `OLLAMA_KV_CACHE_TYPE=q8_0` enabled in
  `/etc/systemd/system/ollama.service.d/mentat-tuning.conf`.
- Working tree is completely clean (the 8 old scratch files were deleted).

## Done 2026-12-17 (agy, 0.1.143 -> 0.1.163, PRs #14-#49)
- **Orchestrator-Worker (`src/mentat/orchestrator.py`)**: single-model `gemma4:12b` x 2 contexts
  (beat 5-way benchmark incl. `qwen3.5:9b`/`4b` and `gemma4:26b` which spilled 23% to RAM). Persistent
  lightweight orchestrator with `dispatch_worker` + `steer_worker`, flat depth=1 disposable `Agent`
  workers, verbatim request passthrough, `load_history()` + `agent.save_session()` sync across reloads,
  enabled by default (`mentat.orchestrator`). Back-to-back duplicate `read_file` nudge in `agent.py`.
- **SSH Phase 1 + user memory (`src/mentat/ssh.py`, `tests/test_ssh.py`)**: `parse_ssh_config`,
  `SSHManager` (persistent `ControlMaster`, `BatchMode=yes`, self-host refusal via `local_identity()`),
  `remote_read`/`remote_write`/`remote_exec` wired into `Agent` when `~/.ssh/config` defines hosts.
  System prompt tries `~/.ssh/config` or current host user before asking for a username; successful
  `ssh user@host` auto-saves `{host: [default, ...]}` in `~/.config/mentat/ssh_users.json`.
- **Session image persistence (`agent.py`, `orchestrator.py`, `extension.js`)**: pasted images stored
  content-addressed under `sessions/images/<sha256[:16]>.img` with a 50 MB oldest-first cap; reloaded
  chats restore both the webview thumbnail (`addUserMsg`) and the model's image context.
- **UX / UI polish (`vscode-extension/extension.js`)**:
  - Replaced floating `.live-peek` with a dismissible `#workerPop` modal popup matching `#usagePop`
    (anchored flush above status bar, pulsing mentat SVG + `fedaykin · <phase>`, persistent `S/M/L`
    fixed-height toggle, hidden scrollbar + fade mask, streaming `renderMarkdown`, persistent shell + rAF
    updates for smooth 60fps streaming, closes on `✕`/`Esc`/outside click).
  - Concise 1-word approval buttons (`Once · Session · Always · Decline` / `Once · Always · Decline`),
    inline trash icons in Approved commands, auto-dedupe of narrower command rules in `access.py`.
  - Stats for Nerds moved to dismissible `#usagePop` popover (right-aligned `✕`, Cloud API $ saved,
    excludes `fake:*` uicheck models).
  - ANSI escape codes stripped from `tool_output`, `▶ Run` button on shell code blocks, sticky
    `Worked for … ›` drawer, `rail-head` jump circle hidden at bottom and shown only when scrolled up.
  - Lowercase naming (`mentat`, `orchestrator`, `worker`) and Mermaid diagram documented in `ARCHITECTURE.md` / `AGENTS.md`.

## Done 2026-12-17 (Claude)
- 0.1.171 run-control fixes: Stop now reaches the orchestrator's worker (shared cancel event; front
  model call is cancellable). Mid-run compaction no longer prints its summary as a reply. A failed
  edit gets one nudge and the reply foot says "Not finished". ReadBudget stops paging a whole big
  file (900 lines/file, then search + small ranges). Workers get the last few chat turns. Edits on
  main/master auto-move to a new `mentat/<task>` branch (opt out: MENTAT_ALLOW_MAIN=1).
- Built-in best-practice rules (0.1.141): DEFAULT_RULES (17 rules: git, warnings, tests, scope) go into
  every system prompt. The person edits them in ~/.config/mentat/rules.md (menu: Rules... > Edit rules /
  Reset to defaults; saving reloads them). Always-ask now also covers `git worktree add`, `--no-verify`,
  `rebase`, `commit --amend`, `stash drop/clear`. Project context reads .mentat/rules.md AND AGENTS.md.
  Command output with warnings gets a NOTE telling the model to fix or report them.
- Attribution (on by default, setting `mentat.attribution` / `--no-attribution`): the agent's `git commit`
  gets `--trailer "Co-Authored-By: mentat (<model>) <mentat@local>"` before approval; the system prompt
  asks for a "Generated with mentat · <model> · offline" PR footer. AGENTS.md has the convention for all agents.
Why runs sat on "Thinking": gemma wrote a 7k-token write_file (Ollama does not stream tool-call
arguments, so 2+ minutes of silence), forgot `path`, and regenerated it 3 more times (~8 min). It also
pasted read_file line numbers into HANDOFF.md.
- Agent (src/mentat/agent.py):
  - chat() streams on a thread and emits `progress` events about twice a second: phase (reading,
    loading, thinking, writing, drafting, compacting), tokens, tok/s, silent seconds, drafting estimate,
    GPU % when silent. "drafting" = silence after output = a tool call being generated.
  - Stop sends `cancel`: closes the Ollama connection, kills a running command, answers open tool calls,
    adds "(Stopped by the person...)", saves the session, emits `cancelled`. The process keeps running.
  - `retry` re-sends the current model request. `steer` {id,text,images} adds a user message at the next
    step boundary (emits `steered` {ids}); `unsteer` takes it back. stdin is read on a thread (JsonUI).
  - write_file/append_file: missing path keeps the content (next call with only path uses it), pasted
    line numbers are stripped, big writes get a "split it next time" note. New append_file tool.
  - Tool results say NOT RUN / FAILED (exit N) / TIMED OUT / STOPPED. ssh gets `-o BatchMode=yes`.
    ssh to this machine is refused with a hint (identity detected at runtime: hostnames, local IPs,
    ~/.ssh/config aliases, user; nothing hardcoded). Prompt: never claim unverified actions.
  - Compaction summary keeps hosts, users, paths and what failed. `done`/`cancelled` carry `actions`.
  - Approvals: `approve_command` carries `remember` {chat, project:{kind,rule}} or {why}. Exact rule for
    chained/multi-line commands, prefix (e.g. `npm test`, `ssh`) for simple ones, none for rm -rf,
    find -delete, force push, branch -D, sudo, secrets. Stored per project in
    ~/.config/mentat/access.json `command_rules`; chat rules clear with a new chat. list_rules/revoke_rule.
  - Fixed: the panel passed mentat.allowCommands as `--allow`, which REPLACED the default allowlist (git
    status, ls... all asked again). Now `--allow-add`.
- Panel (vscode-extension/extension.js):
  - Live line shows phase + detail ("Drafting tool call ~620 tokens · GPU 97%"). Click it for the peek
    overlay: full command + output tail, or the thinking text. "Waiting for you" while a card is open.
  - Stall bar (Retry step / Stop): silent 45s with idle GPU, 150s without GPU info, or no events 60s.
  - Queue items are "Steer" (default, delivered at the next step) or "After" (sent when the run ends).
    Stop keeps the queue, paused, with Send next / Resume. Open cards show "Cancelled by Stop".
  - Command card: Run · This chat · Always · Decline, or "Asks every time: <why>". Menu item
    "Approved commands..." lists and removes remembered approvals. Footer: "Done · time · 2 commands,
    1 failed" with the real action list on hover.
- Verified in VS Code web on gemma4:12b: drafting phase, thinking peek, steering (a mid-run "3 bullets,
  start with SANDWORM" message was obeyed), Stop with 2 queued items, Always on a piped command
  (second run had no card).
- Restored chats land at the latest message (0.1.140): forced scroll after restore, resize/visibility
  changes no longer unstick the bottom.
- Pasted images like the Claude app (0.1.139): composer chip with x, rounded thumbnail in the bubble,
  click to enlarge, images over 1568px are resized before sending. gemma4 read a test image correctly.

## Next tasks (queued, in order)
0. **Async background worker + queue-free orchestrator chat** (top priority):
   - Currently `orchestrator.run()` calls `worker.run()` synchronously on the `json_repl` thread, so
     messages typed while a worker is busy get queued as `Steer` instead of reaching the orchestrator.
   - Move `worker.run()` onto a background thread (with `OLLAMA_NUM_PARALLEL=2` so Ollama serves both
     `gemma4:12b` contexts concurrently), remove the message queue in orchestrator mode, and let the
     orchestrator answer immediately (e.g. "what is going on") or call `steer_worker` live while the
     worker runs.
1. UI self-test ("check it yourself"), approved; do this before the benchmark. Offline and headless
   only: never open windows on the person's screen.
   Finding (2026-12-17): VS Code's integrated browser tools (open_browser_page, screenshot_page,
   run_playwright_code...) can be called from an extension with vscode.lm.invokeTool, no Copilot needed,
   but opening a page shows a Yes/Cancel dialog, needs a desktop window, and cannot reach our webview.
   So the loop uses `code serve-web` + headless Chromium over CDP (already working).
   Phase 1 DONE (scripts/uicheck/, branch feat/ui-selftest): `window.__mentat` hook in the webview
   (state() + send/stop/clickCard); fake_ollama.py (scripted replies, MENTAT_OLLAMA_API points the agent
   at it, 127.0.0.1 only); serve.py (webview outside VS Code with real Dark/Light Modern theme vars from
   themes/*.json, real agent from src/, same message translation as the host); run.mjs (headless
   Chromium over CDP, JSON recipes, page-error and composer layout-shift checks on every step,
   screenshots per theme). Run: `node scripts/uicheck/run.mjs scripts/uicheck/recipes/*.json`
   (~80 s for 2 recipes x 2 themes, prints PASS/FAIL, exit 1 on failure). Recipes (6 total, all passing
   in dark+light): reply-streams, stop-keeps-queue, approval-remembered, steer-mid-run, pasted-image,
   restore-at-bottom (`run.mjs` also supports `attachImage` and `reload` via `serve.py` `POST /restart`).
   Next for Phase 1: done (wired into .github/workflows/ci.yml when Chrome/Chromium is available).
   Phase 2 DONE (scripts/uicheck/): computed checks on every step in run.mjs (bounding-box layout shift,
   viewport horizontal overflow, sibling control overlap in composer-bar/mode-seg, WCAG contrast >= 3.0,
   console errors); stdlib PNG pixel diff (pngdiff.py, --baseline / --threshold / --update-baselines) +
   one-click baseline approval (node scripts/uicheck/approve.mjs).
   Phase 3, agent use: invariant fuzzing DONE (`node scripts/uicheck/fuzz.mjs --seed 42 --actions 8
   --theme dark,light`, checks console errors, layout shift, overflow, overlap, contrast, lost queue items,
   stuck spinners); session replay DONE (`python3 scripts/uicheck/replay.py SESSION.json -o recipe.json`
   turns any saved session into a deterministic uicheck recipe). Remaining: assert-first habit + narrow
   vision checks for gemma4.
2. Benchmark & Orchestrator-Worker — DONE (bench/bench_orchestrator.py, src/mentat/orchestrator.py).
3. SSH module — Phase 1 DONE (src/mentat/ssh.py + remembered SSH users in ~/.config/mentat/ssh_users.json).
   Phase 2 (optional): password/sudo/host-key prompts as panel cards, tmux long jobs, Hosts panel.
4. Model catalog, approved by the person ("we can try"). models.json in the repo: picks per VRAM tier
   (8/12/16/24 GB) and role (Mentat front, Fedaykin worker), with model, size, leaderboard and local
   bench scores. When a better pick exists for this machine's tier, show a one-time panel notice:
   "Try it?" Try / Later / Don't ask. Try = pull the model (online machines only), run the hard bench
   locally, show before/after scores; the person confirms the switch; Undo is offered. Never download
   or switch silently. Offline machines get models from a bundle built on an online machine.
   A monthly scheduled Claude task opens PRs that update models.json (never pushes main).
5. Harness improvements (from 2026-12-17 homelab postmortem of gemma4:12b):
   - **Observe-before-editing rule**: before proposing or applying a fix for a live service error, require
     capturing the failing HTTP status/response body or container/service logs first (no blind guessing).
   - **Post-edit syntax validation**: run a lightweight validator after `replace_in_file`/`write_file`
     (JSON via stdlib `json.loads`, Python via `ast.parse`, YAML via `yaml.safe_load` if available or
     indentation check, `caddy validate` for `Caddyfile`) and feed parse errors straight back to the model.
   - **Pre-finish diff sanity check**: before ending a turn that edited files, check `git diff` — if the
     diff is whitespace-only (e.g. a 2-space YAML shift), nudge the model to inspect and fix it.
   - **Multi-node deploy boundaries**: in `AGENTS.md` / repo context, note that editing a file locally on
     one node does not update a service on another node without deploying/restarting on the target host.
   - **Structured edits / post-edit diff review**: prefer targeted structured edits (or show a compact
     post-edit diff snippet) so 12B models catch YAML/JSON indentation mistakes immediately.
6. Older items: rail style settled: "line" stays the default (person wants minimal and sleek); hardcoded
   teal #4ec9b0 has no light variant in places; pyproject and `mentat use` still mention Cline;
   offline trial on the work PC and Windows end-to-end not done.

## Architecture
- `src/mentat/agent.py`: Agent.run/_run loop (MAX_TURNS 200, auto-compact at 85%), chat() + Progress,
  tools (Workspace), approvals, remembered rules, sessions/history, JSON protocol (json_repl at the end).
- `src/mentat/access.py`: outside-project reads, credentials, .env masking, command_rules store.
- `src/mentat/mcp.py`: stdio MCP client and config discovery (Claude, Kiro, agy configs).
- `vscode-extension/extension.js`: extension host (spawns `mentat agent --json`, `_onAgentEvent`,
  `_onWebviewMessage`, menus) + the whole webview in `_getHtml` (one template literal: no backticks or
  `${` in webview code; double every backslash, e.g. "\\n" and /\\s+/).
- Palette vars: `--m-spice --m-sand --m-ember --m-teal` (darker on body.vscode-light). Use them.

## How to test
- `uv run --group dev pytest -q`; `node --check vscode-extension/extension.js`;
  `node ~/.cache/mentat-qtest/webcheck.mjs vscode-extension/extension.js` (checks the webview script
  after the template is evaluated, catches escaping bugs node --check misses).
- Build + install: `python3 scripts/build_vsix.py --bump --install`.
- Browser loop (~/.cache/mentat-qtest): `code serve-web --host 127.0.0.1 --port 8000 --connection-token
  $(cat tok)`; headless Chromium (snap) with `--remote-debugging-port=9334
  --user-data-dir=/tmp/mentat-qtest-prof` (snap can't write ~/.cache). Extension host changes need a
  serve-web restart and a fresh page load. `node cdp.mjs shot|click X Y|weval JS`, `node keys.mjs palette
  "mentat: Focus on mentat View"`. Stop both when done.
- Real runs: `weval 'input.value="..."; sendTask(); 1'` on gemma4:12b. Ollama log: `journalctl -u ollama`
  (GIN lines show request durations; n_gen lines show generation progress).

## Machines
- odin: Linux, RTX 4060 Ti 16 GB, 30 GB RAM. /tmp is RAM. Models: gemma4:12b (default), qwen3.5:9b,
  qwen3.5:4b. Don't run models over ~15 GB.
- Work PC: RTX A4000 16 GB, WSL2; ollama.com and Hugging Face blocked, Docker Hub allowed.
- Windows 11 VM giskard-win11 (libvirt), ssh helper ~/development/giskard-win11-vm/vmssh.
