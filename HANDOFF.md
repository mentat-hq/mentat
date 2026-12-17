# mentat: handoff notes (updated 2026-12-16, extension 0.1.125)

Shared source of truth for every agent working on this repo (Claude and Antigravity both do).
Read this first, then README.md and AGENTS.md. Update this file when something here changes.

## Working together
- Claude works on this repo; Antigravity takes over when Claude's usage runs out (not at the same time).
  Before each change: `git status` and `git log -5`. Never overwrite or
  stash someone else's uncommitted work; if the tree is dirty with changes you didn't make, stop and ask.
- Commit small, one change per commit, message ends with a Co-Authored-By line.
- Don't push to main without the person's OK. Note: the Update button / `mentat update` reinstalls from
  GitHub, so unpushed local commits are replaced by the pushed version when it runs.
- Rules: never put the person's email in external requests; git identity is repo-local
  (reshdesu / 12244870+reshdesu@users.noreply.github.com); gitleaks runs on commit/push; no firewall
  rules without asking; don't help get around company IT blocks (Docker Hub is explicitly allowed).

## What mentat is
A fully local coding agent: Ollama on 127.0.0.1 + mentat's own agent (`src/mentat/agent.py`, `mentat agent`)
+ its own VS Code side-panel extension (`vscode-extension/`, packaged to `src/mentat/ext/mentat-agent.vsix`
and installed from disk by `mentat setup`). Python 3.11+, stdlib only. Scope is the coding agent
extension only (the person dropped the analytics/JMP/marimo direction).
Cline was dropped as the default because it contacts api.cline.bot and other hosts on every start;
`--with-cline` still installs it.

Never `pip install mentat` / `uvx mentat`: that PyPI name is a different project. Install from the repo URL.

## Layout
- `src/mentat/cli.py` setup/update/doctor/models/use/demo/offline/uninstall; `agent.py` agent loop, tools,
  approvals, modes, sessions, compaction; `mcp.py` local stdio MCP client; `ollama.py`, `models.py` tiers;
  `dockerhub.py` model fallback; `vscode.py` VS Code install + privacy settings; `windows.py` Windows path.
- `vscode-extension/extension.js` the whole extension incl. webview HTML/CSS/JS (one template literal:
  no backticks or `${` inside webview code, watch regex escaping).
- `bench/` agent benchmark (tasks.py 10 basic, tasks_hard.py 5 hard). `scripts/` vsix build, offline
  bundle, webview preview server.
- Test loop is in AGENTS.md (`node --check`, `build_vsix.py --bump --install`, pytest).

## Models (benchmark, 15 tasks x 2)
gemma4:12b 30/30 72 tok/s, Vision (default, medium tier) · gpt-oss:20b 30/30 · qwen3.5:9b 29/30, Vision
(small tier) · qwen3:14b 22/30. Installed on this PC: gemma4:12b, qwen3.5:9b, qwen3.5:4b.

## Machines
- This PC "odin": Linux, RTX 4060 Ti 16 GB, 30 GB RAM. /tmp is RAM: no big files there; big downloads to
  ~/.cache/mentat. Don't run models over ~15 GB (spills to RAM, machine lags).
- Work PC: RTX A4000 16 GB, Ubuntu on WSL2. Network blocks ollama.com (Cloudflare R2) and Hugging Face;
  Docker Hub allowed (setup pulls from there). Hard requirement: no internet traffic at runtime.
- Windows 11 VM "giskard-win11" (libvirt, ~/vms/giskard-win11, ssh helper
  ~/development/giskard-win11-vm/vmssh, port 22822), snapshot "pre-localcoder". Run installers from the
  logged-on desktop session (scheduled task with /it), not plain SSH. Not at the same time as a benchmark.

## Current state (2026-12-16 evening)
- Extension 0.1.117 built into `src/mentat/ext/mentat-agent.vsix` and installed in desktop VS Code and
  ~/.vscode-server (serve-web). origin/main is at 01313d6; local commits are unpushed (7930e8b welcome
  wordmark + starter cards, 946355c history button + recent chats, 561a607 rail styles setting, one-line working indicator, HANDOFF).
  Don't push without the person's OK. `mentat update` / the Update button reinstalls from
  GitHub and would
  drop unpushed work.
- Tests: `uv run --group dev pytest -q` = 172 passed, 1 skipped.

## Done today (details in Recent below and in git log)
- Agent: stop-mid-task fix (nudge when a reply only announces an action; continue on length cutoff), host
  environment in system prompt, LoopGuard loop detection, MCP from Claude Code / Kiro / Antigravity configs
  with ask-once per server, access and secrets (outside reads ask, credentials ask every time, .env masked).
- Panel (extension.js webview), Dune-styled, dark + light:
  - Palette vars `--m-spice/--m-sand/--m-ember` (darker on body.vscode-light). Use them, don't hardcode.
  - Welcome: lowercase light "mentat" wordmark (gradient), 4 starter cards (STARTERS array: icon, label,
    hint, prompt; auto-fit grid, fixed 46px), "Recent chats" (last 3 via list_sessions, first = Continue,
    "View all" opens the picker). History button (codicon) in the view title, command `mentat.history`.
  - Markdown: h1-h6, lists as .li rows, rules, safer em.
  - Turn rail: minimap line with a segment per turn, spice = current, groups into ranges past ~50 dots,
    chevron at the end jumps to latest (only when scrolled up), 10x9 hit areas, rAF-throttled.
  - Composer: sand hairline + fade above; Ask = teal, Auto = sand; MCP approve cards wrap and are labeled
    "MCP server"/"MCP tool"; "MCP:" info lines shown as .mcp-note.
  - Context ring always visible (estimate after restore). Click = usage popover: context bar with
    auto-compact tick (85%), chat/all-time tokens, speed, VRAM (all apps, nvidia-smi), model load state +
    keep-alive (`ollama ps` CLI), icon buttons Compact / Stats for Nerds (card scrolls into view).
  - Model menu fixed 220px, reserved right slot, Vision tag only when it distinguishes, no layout shift.

## Architecture map
- `src/mentat/agent.py`: agent loop (`Agent.run`, MAX_TURNS=200 steps per user message, auto-compact at
  85%), tools, approvals, modes, sessions/history (`list_sessions`, `load_history_session`), stats
  (`get_stats`), JSON protocol over stdin/stdout for the extension (`kind` handlers near the bottom).
- `src/mentat/mcp.py`: stdio MCP client and config discovery. `src/mentat/access.py`: outside-project
  access, credentials, .env masking.
- `vscode-extension/extension.js` the whole extension incl. webview HTML/CSS/JS (one template literal:
  no backticks or `${` inside webview code except intended interpolations; double the backslashes).
  `package.json` contributes commands, view/title buttons, settings (incl. `mentat.railStyle`).
- `tests/`: test_agent.py (incl. no-outbound-URL scan of the bundled vsix: no require("http") etc.),
  test_mcp.py, test_access.py, test_mentat.py.

## How to test
- Unit: `uv run --group dev pytest -q`; `node --check vscode-extension/extension.js`.
- Build + install: `python3 scripts/build_vsix.py --bump --install` (desktop + ~/.vscode-server).
- Browser loop in ~/.cache/mentat-qtest (VS Code web via `code serve-web` on 127.0.0.1:8000, token in
  `tok`, folder ~/mentat-demo, headless Chromium with CDP on 9334, panel moved to the right sidebar):
  - Webview-only change: build --install, then `node cdp.mjs eval 'location.reload(); 1'`.
    `reload.sh` also restarts serve-web (only needed for extension-host changes; check nobody else uses it).
  - `cdp.mjs shot|click X Y|move X Y|eval JS|weval JS` (weval runs inside the mentat webview).
    `keys.mjs palette "<command>" runs a VS Code command.

`shift.sh` model-menu layout-shift check; `worm.sh` rail mockups; `dune.mjs`/`wm.mjs` standalone
renders without VS Code (RAIL=line|worm|head env). Screenshots go to .git/dune-shots (untracked).
- Panel offsets in the 1400x900 page: webview at x=1057, y=68 (add to webview coords to click).
- Real model runs: send a prompt in the panel (`weval 'input.value="..."; sendTask(); 1'`) on qwen3.5:9b
  or gemma4:12b (default). Unload with `curl 127.0.0.1:11434/api/generate -d '{"model":"X","keep_alive":0}'`.

## The person's preferences
- Dune theme everywhere (spice/sand, Mentat quotes), readable in dark and light.
- No layout shift / "dancing" UI: fixed sizes, reserved slots, measure before/after.
- Verify UI changes yourself in the browser loop with screenshots before reporting; don't hand testing back.
- Fully offline at runtime; the extension may only talk to localhost, and prefers CLIs (`ollama ps`,
  `nvidia-smi`) over http modules.
- Commit locally in small commits; don't push without asking; Update reinstalls from GitHub.

## Open items
- Rail style choice pending: setting `mentat.railStyle` = line (default) | worm (segmented sandworm body,
  rings widen toward newest) | head (line ending in a worm mouth that is the jump-to-latest and pulses while
  busy). Mockups: project files mentat-ui/rail-sandworm-options.png and rail-worm-head-ripple.gif. The
  person may want a combo (worm body + head). Both are unpolished; worm at 150 turns gets dense.
- Repo-aware starter cards (e.g. "Fix failing tests" only when tests fail, "Review changes" only with a
  dirty tree): needs a cheap scan in the extension host when the welcome shows.
- Remaining hardcoded teal #4ec9b0 (checkmarks, diff stats, ctx ring) has no light variant.
- Verification: "Always Allow" logic verification.
- Verification: Scrollbar styling verification.
- Bug: "water gauge" interactivity issue.
- Real offline trial on the work PC not done yet with the new extension.
- Windows path still untested on real Windows end-to-end with the extension.

## Open issues (from 2026-12-16 review)
1. (Fixed in e705f24) Auto-run now argument-checks find (-delete/-exec/-fprint...) and git branch/tag
   (listing only), and auto-run commands must not touch paths outside the project or secrets.
2. (Fixed, see Recent) System prompt now says the agent runs on the person's host, not a sandbox.
3. (Mitigated in c479151) Stdio MCP servers are third-party processes and may make outbound calls. Each
   server now asks once before first start (hash of command/args/env stored in
   ~/.config/mentat/mcp-approved.json), remote url/sse servers are skipped, `mentat doctor` flags online
   launchers (npx, uvx, docker, curl...). mentat can't police what an approved server does.
4. pyproject description and `mentat use` help still mention Cline.
5. Real offline trial on the work PC not done yet with the new extension.
6. Windows path still untested on real Windows end-to-end with the extension.

## Recent (2026-12-17)
- Persistence: Added persistence for `allowed_commands` in `src/mentat/access.py` via `~/.config/mentat/access.json`.
- Sync: Synchronized UI's allowed commands with backend in `src/mentat/agent.py` and implemented "Always Allow" logic.
- Queue: Added "Stop" button persistence and inline "Edit"/"Remove" buttons for queued messages in `vscode-extension/extension.js`.
- Privacy: Implemented `incognito` mode and `clear_history` in `src/mentat/agent.py` and `--incognito` in `src/mentat/cli.py`.
- UI/UX: Applied `scrollbar-gutter: stable` and custom CSS to `vscode-extension/extension.js`.
- Matching: Refined `_auto_allowed` logic with prefix matching and `type: "info"` messages.

- 2431cb9 (Claude): queued-prompt bar redesigned (muted dashed card, multiple queued prompts in order,
  edit/remove on hover). Fixed: a second queued prompt used to replace the first.
- (Claude): Dune palette CSS vars in the webview: `--m-spice` / `--m-sand` / `--m-ember` on `body`, darker
  overrides on `body.vscode-light`. Use these for new accent colors instead of hardcoding. Active turn-rail
  dot is spice; welcome screen shows a spaced MENTAT wordmark (sand-to-spice gradient). The VS Code view
  title ("mentat" on the tab) can't be colored by an extension. Preview script for dark+light renders:
  `node ~/.cache/mentat-qtest/dune.mjs vscode-extension/extension.js <outdir>`. Still hardcoded teal
  #4ec9b0 elsewhere (local dot, checkmarks, diff/stat colors, ctx ring) and no light variants for those.
- (Claude) Chat stopping mid-task fixed in agent.py: a reply with no tool call that ends by announcing an
  action ("I'll begin by writing the script.") is nudged to act (`announces_action`, `NUDGE`, max
  `MAX_NUDGES`=2 per turn, not in Ask/plan mode); a reply with Ollama done_reason "length" is continued.
  System prompt: "Act, don't narrate" + environment section (host, OS, real shell, no interactive prompts).
  Verified by replaying the homelab session on gemma4:12b: it went on to read/list/write instead of stopping.
- Webview styling (turn-rail dot color, light theme, Dune wordmark) is being done in a separate thread.
- 0.1.95 (Claude): jump-to-latest arrow (`#jumpLatest`, shows when >120px from bottom) above the composer;
  mode colors swapped per the person: Ask = teal, Auto = sand. Installed locally, not pushed.
- 0.1.100 (Claude): markdown renderer handles h1-h6, `*`/`-`/`+` and `1.` lists (as .li flex rows), `***`/`___`
  rules; em no longer eats `3 * 4 * 5`. Jump-to-latest is now a chevron at the bottom of the turn rail
  (#turnRail > #turnDots + #jumpLatest). Turn dots have a 10px hit area. Composer has a sand hairline + fade.
  Browser test loop: ~/.cache/mentat-qtest/reload.sh (build+install+restart serve-web+reload) then
  paneltest.sh <tag>; keys.mjs palette "<command>" runs a VS Code command.
- 0.1.102 (Claude): clicking the context ring opens a usage popover (#usagePop, renderUsagePop) instead of
  posting a Stats card; data comes from the agent's `stats` event plus `vram` read by the extension host via
  nvidia-smi (readVram, offline). Auto-compact threshold is mirrored as AUTO_COMPACT_PCT=85 in the webview;
  if agent.py ever changes its 0.85, add `compact_at_pct` to get_stats() (the webview already prefers it).
- 0.1.104-0.1.111 (Claude): ring always visible (estimated after restore); popover reads loaded models via
  `ollama ps` CLI (no http in the extension: test_bundled_vsix_..._no_outbound_urls bans require("http"));
  rail shows ruler ticks, groups turns into ranges past ~50; model menu fixed 220px with .m-slot; MCP
  approve cards labeled/wrapped; "MCP:" info lines shown as .mcp-note. Layout-shift check: ~/.cache/mentat-qtest/shift.sh.
  Webview-only changes don't need a serve-web restart: build --install, then reload the page.
- c479151 (Claude) MCP: `mcp.py` reads, in precedence order (first name wins): .mentat/mcp.json,
  .kiro/settings/mcp.json, .kirocrew/mcp.json, project .mcp.json, ~/.claude.json projects[root],
  ~/.config/mentat/mcp.json, ~/.kiro/settings/mcp.json, ~/.kirocrew/mcp.json, ~/.claude.json mcpServers,
  ~/.gemini/config/mcp_config.json, ~/.gemini/antigravity/mcp_config.json. Honors `disabled`,
  `disabledTools`, `${VAR}` expansion (missing var = failed). Tools are `mcp__<server>__<tool>`. Stats
  shows per-server status; doctor lists without starting. Verified with Claude/agy formats and with a
  server added by the real `kiro-cli mcp add` (workspace -> .kiro/settings/mcp.json, global ->
  ~/.kiro/settings/mcp.json). Test server: ~/.cache/mentat-qtest/echo_mcp.py.
- Loop detection: `LoopGuard` in agent.py keys calls on (tool, args, result), counts only
  since the last file edit, window 12, limit 3. First hit sends LOOP_NUDGE; repeating after that stops the
  turn with "Stopped: mentat kept repeating ...". Replaces the old repeat_count check.
- e705f24 + 0.1.111 (Claude) Access and secrets, `access.py` + ~/.config/mentat/access.json
  (read_folders, env_read_projects, env_trusted_projects):
  - Reads outside the project ask (Allow once / Always allow this folder / No). Writes outside always
    show the edit approval (auto-edit is off for them). CLI: `--read-dir`, `/add-folder`; panel menu
    "Add readable folder...".
  - Credentials (~/.ssh, .aws, .gnupg, .kube, gcloud, .docker, .netrc, *.pem/*.key, id_*...) ask every time.
  - .env/.envrc ask once per project (or always). Values from .env files and the direnv diff are masked as
    ••••
- 0.1.117 (Claude): and `build_vsix.py` updates and `mentat update` logic.

## Recent Work (2026-12-17)
- Persistence: Added persistence for `allowed_commands` in `src/mentat/access.py` via `~/.config/mentat/access.json`.
- Sync: Synchronized UI's allowed commands with backend in `src/mentat/agent.py` and implemented "Always Allow" logic.
- Queue: Added "Stop" button persistence and inline "Edit"/"Remove" buttons for queued messages in `vscode-extension/extension.js`.
- Privacy: Implemented `incognito` mode and `clear_history` in `src/mentat/agent.py` and `--incognito` in `src/mentat/cli.py`.
- UI/UX: Applied `scrollbar-gutter: stable` and custom CSS to `vscode-extension/extension.js`.
- Matching: Refined `_auto_allowed` logic with prefix matching and `type: "info"` messages.

## Remaining Steps
1. Perform final end-to-end verification of "Always Allow" behavior.
2. Perform final end-to-end verification of scrollbar styling.
3. Investigate and fix the "water gauge" interactivity issue.
