# mentat: handoff notes (updated 2026-12-16)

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

## Recent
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
- 6ddc00d (Claude) Loop detection: `LoopGuard` in agent.py keys calls on (tool, args, result), counts only
  since the last file edit, window 12, limit 3. First hit sends LOOP_NUDGE; repeating after that stops the
  turn with "Stopped: mentat kept repeating ...". Replaces the old repeat_count check.
- e705f24 + 0.1.111 (Claude) Access and secrets, `access.py` + ~/.config/mentat/access.json
  (read_folders, env_read_projects, env_trusted_projects):
  - Reads outside the project ask (Allow once / Always allow this folder / No). Writes outside always
    show the edit approval (auto-edit is off for them). CLI: `--read-dir`, `/add-folder`; panel menu
    "Add readable folder...".
  - Credentials (~/.ssh, .aws, .gnupg, .kube, gcloud, .docker, .netrc, *.pem/*.key, id_*...) ask every time.
  - .env/.envrc ask once per project (or always). Values from .env files and the direnv diff are masked as
    •••• in every tool result and streamed command output unless the project is trusted (panel ".env
    values" item, `/trust-env on|off`). run_command gets the direnv environment (`direnv exec`).
  - Protocol: agent emits `approve_access` {id, path, kind, choices, question}; reply `approval` with
    `choice` (once/always) or approved:false. Requests: add_read_folder, trust_env, access_status.
  - Verified in VS Code web on qwen3.5:9b: both cards, answer correct, secret value never in the panel.
