# mentat: handoff notes (2026-12-16)

Read this first, then README.md. Repo: github.com/reshdesu/mentat (local folder: ~/development/localcoder;
~/development/mentat is an unrelated marimo folder). Python 3.11+, stdlib only, `uv run --group dev pytest -q`.

## What mentat is
One-command setup of a fully local coding assistant: Ollama (model server on 127.0.0.1:11434) + VS Code +
Cline extension, on Linux, WSL (VS Code on Windows, everything else in WSL) and Windows. Model tiers by
GPU memory (src/mentat/models.py): small qwen3:8b, medium gpt-oss:20b, large qwen3-coder:30b.

Install / update on any machine:

    uv tool install --force git+https://github.com/reshdesu/mentat
    mentat setup          # or: mentat doctor [--speed] [--fix]

Never `pip install mentat` / `uvx mentat`: that PyPI name is a different project.

## The person's situation
- Work PC: RTX A4000 16 GB, Ubuntu on WSL2. Company network blocks ollama.com downloads (Cloudflare R2)
  and Hugging Face; Docker Hub and Kaggle are allowed. mentat setup works there now: the model came
  from Docker Hub. The firewall shows "blocked site" alerts when Cline starts.
- This PC (Linux): RTX 4060 Ti 16 GB, 30 GB RAM. /tmp is RAM (tmpfs): never write big files there.
  Big downloads go to ~/.cache/mentat. The machine lags if a model spills out of VRAM: don't run
  models over ~15 GB here.
- Wants: a coding LLM that runs locally with NO internet traffic at all. Prefers short, direct answers.

## Done (all pushed to main)
- Model downloads fall back ollama.com → Docker Hub (src/mentat/dockerhub.py: registry API, sha256
  check, Ollama's own template from src/mentat/modelfiles/) → Hugging Face. `--models-from`.
- Setup installs the `mentat` command itself (was "command not found" after uvx).
- Cline privacy: telemetry must be off in TWO places, globalState.json `telemetrySetting: "disabled"`
  AND ~/.cline/data/settings/global-settings.json `telemetryOptOut: true` (Cline resets the first from
  the second at every start). Cline also overwrites its files from memory, so setup asks to close VS
  Code first. `mentat doctor` checks telemetry / risky auto-approvals / MCP marketplace; `--fix` repairs.
- Measured: even with all that, Cline still calls api.cline.bot plus a Cloudflare and an AWS host at
  every startup (model lists, banners). No setting stops it. That is why the decision below was made.
- bench/: agent-style benchmark (bench/run.py = a small agent loop with list/read/write/replace/
  run_tests tools against Ollama; bench/tasks.py 10 basic tasks, bench/tasks_hard.py 5 harder
  multi-file/TypeScript/backend/async tasks; every task verified to fail at start and be solvable).

## Benchmark results so far (basic 10 tasks, 2 passes)
gpt-oss:20b 20/20 ~60 tok/s · gemma4:12b 20/20 ~34 tok/s · mimo-v2.6:9b 18/20 ·
devstral-small-2:24b 5.6 tok/s (spills to RAM on 16 GB: ruled out). Tasks too easy to separate models,
so harder tasks were added. RUNNING NOW (started 2026-12-16 ~01:45): gpt-oss:20b, qwen3.5:9b, qwen3:14b,
gemma4:12b × all 15 tasks × 2 passes → bench/run-hard.log and bench/results-hard.json.
Summarise with:

    grep -E 'SOLVED|failed' bench/run-hard.log | awk '{s[$1]+=($3=="SOLVED"); n[$1]++} END{for(k in n) print k, s[k]"/"n[k]}'

Current decision: gpt-oss:20b stays the default unless the hard run shows a clearly better model that
fits fully in 16 GB. An outside review ranked qwen3.5:9b and qwen3:14b above it (citing gpt-oss Harmony
tool-format issues and tight VRAM on WSL); our tests haven't shown the Harmony problem.

## Decision: build our own local-only agent (in progress, nothing committed yet)
Reason: every existing agent (Cline, Roo, Kilo, Continue, OpenCode, Aider) needs flags/patches and still
has some outbound call; ours enforces "127.0.0.1 only" in code. Plan:
1. `mentat agent` terminal agent (~1 day). DRAFT EXISTS, UNTESTED, UNCOMMITTED: src/mentat/agent.py.
   Has: streaming chat to Ollama through `local_only()` (refuses any non-localhost URL), tools
   list_files/read_file/search/replace_in_file/write_file/run_command/ask_user confined to the project
   folder, diff shown + approval before every edit, approval before commands (allowlist for test/lint
   commands), Plan mode (read-only tools) / Act mode, /undo, context trimming, AGENTS.md/README in the
   system prompt. Still to do: wire `agent` subcommand into cli.py (model default = vscode.cline_model()
   or tier model; context from ollama.read_dropin()), tests (localhost guard, path confinement,
   replace-exactly-once, plan mode hides write tools, rejected edit, trimming, fake-chat loop), try it
   on ~/mentat-demo with gpt-oss, a test that greps src/ for non-localhost URLs used at runtime.
2. VS Code side panel on top of it (2–3 days): extension in TypeScript, talks to `mentat agent` over
   stdin/stdout JSON; diff view with Accept/Reject; no npm runtime deps; .vsix shipped inside the
   Python package and installed by `mentat setup` from disk.
3. Setup installs it; Cline becomes optional.
4. VS Code's own traffic: add "update.mode": "none", "extensions.autoCheckUpdates": false,
   "extensions.autoUpdate": false to vscode.PRIVACY_SETTINGS (user agreed to the direction; confirm).

## Other open items
- Windows path untested on real Windows. Windows 11 VM "giskard-win11" (libvirt, ~/vms/giskard-win11,
  ssh helper ~/development/giskard-win11-vm/vmssh, port 22822) has snapshot "pre-localcoder": restore it,
  then run setup from the logged-on desktop session (installers fail over plain SSH; use a scheduled
  task with /it). The person approved running this test unattended. Don't run it at the same time as a
  model benchmark (RAM).
- Rules followed so far: never put the person's email in external requests; git identity is repo-local
  (reshdesu / 12244870+reshdesu@users.noreply.github.com); a gitleaks pre-push hook runs; commit
  messages end with a Co-Authored-By line; no firewall rules without asking; don't help get around
  company IT blocks (Docker Hub is explicitly allowed).
