# mentat

One command to set up local AI coding: [Ollama](https://ollama.com) runs an open model on your GPU,
and Mentat's own local-only VS Code extension (plus `mentat` in the terminal) uses it as a coding
agent. After the model download, nothing leaves your machine.

Works on Linux, inside WSL, and on Windows (where it sets up WSL for you). macOS isn't supported yet.

## Install and run

**Linux / WSL**

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uvx --from "$(curl -fsSL https://api.github.com/repos/mentat-hq/mentat/releases/latest | grep -o 'https://[^"]*\.whl')" mentat setup
```

This needs `curl` but not git: it installs [uv](https://docs.astral.sh/uv/), then the latest release's wheel. To repair a
setup later, run `mentat setup`. `mentat update` installs the newest code from GitHub and does need git
(`sudo apt install git` on Ubuntu/WSL).

**Windows (PowerShell)**

```powershell
irm https://raw.githubusercontent.com/mentat-hq/mentat/main/install.ps1 | iex
```

This installs uv if it is missing, then runs `mentat setup` from the latest release. It asks to install git on
Windows only if that release has no wheel or can't be read, or if you picked a branch with `MENTAT_REF`. If winget can't
install git, download it from https://git-scm.com/download/win. Setup still installs git, tar and curl inside WSL if
they are missing.

On Windows this sets up WSL, VS Code and its WSL extension, then runs the Linux setup
inside WSL. Setup always asks which WSL distro to use, defaulting to an Ubuntu or RHEL-family distro you already have
(Enter keeps it), while still letting you install RHEL (AlmaLinux 10, free and compatible) or Ubuntu alongside it
(`MENTAT_DISTRO=AlmaLinux-10` or an installed distro name picks without asking; `--yes` only skips the question when there is no terminal). If Windows asks for a restart after installing WSL, restart and run the same command again.

**Repair or start over.** Running the install command again is the repair: it only fills in what is
missing and leaves a working network setup, your models and your Linux user alone. To start over, run
`$env:MENTAT_FRESH=1; irm https://raw.githubusercontent.com/mentat-hq/mentat/main/install.ps1 | iex` in
PowerShell, or `mentat setup --fresh` inside Ubuntu. It removes the offline rule and the model setup is
about to download (and downloads it again), then turns offline mode back on if it was on. You have to type
`fresh` first, and `--yes` does not skip that. It never deletes WSL, your Linux distro, your projects or
other models.

Setup also installs the `mentat` command (with `uv tool install`), so afterwards `mentat doctor`,
`mentat demo` and the rest work in a new terminal. To install or update it yourself:
`uv tool install --force git+https://github.com/mentat-hq/mentat`.

> **Always install from this repo's URL.** The name `mentat` on PyPI belongs to a different,
> unrelated AI coding assistant, so a bare `uvx mentat` or `pip install mentat` installs that one,
> not this tool.

## What setup does

1. Installs Ollama (asks for sudo) and sets it to listen on localhost only, with a `32k` context window on 12 GB+ GPUs (`16k` on smaller/CPU tiers).
2. Picks the best model that fits your GPU (`gemma4:12b` with Vision on 12–20 GB GPUs; on 12 GB+ GPUs setup also downloads the cross-family diff reviewer `nemotron-3-nano:4b`) and downloads it.
3. Installs VS Code if needed (Linux), checks it's new enough, and installs Mentat's bundled local-only
   VS Code extension from disk (zero network calls).
4. Privacy and safety defaults: VS Code telemetry, experiments, update checks, and extension auto-updates
   off, optional Copilot disable (`[Y/n]`, or `--keep-copilot`), and `mentat` starts in safe **Edit** mode
   (asks before editing files or running non-test commands).
5. Loads the model once and reports speed and how much of it fits on the GPU.

Setup also writes a small demo project with bugs to `~/mentat-demo`.

## Try it

```bash
mentat demo
```

This opens the demo in VS Code. Click **Trust** if it says Restricted Mode, click the **mentat** icon
(or right-click it → **Move to Secondary Side Bar** to dock it on the right), and follow `TRY.md`:
ask `mentat` to run the tests and fix the bugs. `mentat demo --reset` puts the files back to the start.

## VS Code Extension Highlights

- **100% local-only** — Zero runtime dependencies, zero telemetry, zero outbound network calls.
- **Vision-first** — Paste screenshots directly (`Ctrl+V`) or attach images; powered by `gemma4:12b` (30/30 on our coding benchmark, 72.5 tok/s) and `qwen3.5:9b` (29/30).
- **Four permission modes** (`Shift+Tab` cycles **Ask / Edit / Auto**, remembered per workspace; **Shai-Hulud** resets on reload):
  - **Ask** — Read-only analysis, code review, and planning.
  - **Edit** — Safe default: asks before editing files or running commands.
  - **Auto** — Applies project edits and runs allowlisted commands; click **Auto** again for presets (**Default**, **Aggressive** for in-project commands, or custom `mentat.autoPresets`).
  - **Shai-Hulud** — Acts without asking inside folders you pick (never `$HOME` or system dirs; sandboxed with `bwrap` on Linux when available; still asks on `$VARS`, `cd`, inline code, VS Code extension installs, or outside paths).
- **Safety & workflow** — Side-by-side diff previews, 1-click **Undo**, per-turn **Rollback**, **Chat History**, **Prompt queuing**, **Git diff** context attach, `.mentat/rules.md` / `AGENTS.md` auto-load, and local stdio **MCP** discovery.
- **Stats for Nerds** — Circular context ring gauge, live `tok/s` sparkline, GPU/VRAM status, and all-time local history.
- **1-click updates** — Type `/update` (or **mentat menu → Update mentat**) to update and auto-reload VS Code.

## Stopping the model server

Ollama runs as a background service and starts with the computer. When idle it uses little memory,
and it unloads the model from the GPU after 5 minutes without requests.

```bash
ollama stop gemma4:12b             # free the GPU now (or click Unload GPU in the model popover)
sudo systemctl stop ollama         # stop the server until next boot
sudo systemctl disable ollama      # don't start it at boot (enable to undo)
```

On WSL, `wsl --shutdown` from Windows stops everything.

## Model tiers

| Tier | Model | Download | GPU memory | Context | Benchmark (30 runs) |
|---|---|---|---|---|---|
| cpu | `qwen3.5:4b` (Vision) | 3.4 GB | 0–6 GB / CPU | 16k | — |
| small | `qwen3:8b` (`--vision`: `qwen3.5:9b`, 6.6 GB) | 5.2 GB | 6–12 GB | 16k | `qwen3.5:9b`: 29/30 (96.7%, 42 tok/s) |
| medium | `gemma4:12b` (Vision) | 9.6 GB | 12–20 GB *(default)* | 32k | 30/30 (100%, 72.5 tok/s) |
| large | `qwen3-coder:30b` (`--vision`: `gemma4:12b`, 9.6 GB) | 19 GB | 22 GB+ | 32k | — |

`auto` (the default) picks the largest tier that fits your GPU. `mentat models` shows what fits your machine and what's downloaded. You can also download, switch, or remove models directly from the **Model · Local** popover in VS Code.

## Commands

```
mentat [--dir PATH] [--model NAME] [--plan] [--sysops] [--auto-edit] [--once] [TASK]   chat in this folder
mentat setup [--tier auto|cpu|small|medium|large] [--vision] [--model NAME] [--models-from SOURCE] [--dry-run] [--yes]
                 [--fresh] [--keep-copilot] [--update-vscode] [--skip-vscode]
mentat update [--ext-only] update CLI + reinstall bundled VS Code extension
mentat models              tiers, what fits, what's downloaded
mentat sources [on|off SOURCE]   show or toggle model download sources
mentat demo [--reset]      open a small project with bugs to try the agent on
mentat use MODEL           download any Ollama model and switch mentat to it
mentat doctor [--speed]    check everything
mentat offline on|off|status   block the Ollama service from the internet
mentat uninstall [--models]
```

`mentat doctor` reports a problem when other machines can reach Ollama. mentat doesn't support pointing a laptop
at a remote Ollama: its API has no login, and the agent, files and chats would be on the wrong machine. To work on
another computer, connect to it with SSH and run `mentat` there.

## Rules, attribution & workflow

- **Built-in rules (`~/.config/mentat/rules.md`):** `mentat` ships with built-in engineering rules (`DEFAULT_RULES`: git hygiene, never ignore warnings, test before claiming done, stay in scope). Edit or reset them anytime from **mentat menu → Rules...**; saving reloads them automatically. Project-level `.mentat/rules.md` and `AGENTS.md` are also loaded automatically.
- **Attribution (`mentat.attribution`):** On by default (`--no-attribution` to disable). Commits made by `mentat` include a `Co-Authored-By: mentat (<model>) <mentat@local>` trailer, and PR descriptions end with `Generated with mentat · <model> · offline`.
- **PR-only `main`:** `main` is protected — all changes go through a branch (`<agent>/<topic>`) and a pull request with green CI (`pytest`, `node --check`, `webcheck.mjs`, `uicheck`).

## Other models

Any model from [ollama.com/library](https://ollama.com/library) works:
`mentat use qwen3:4b`. Hugging Face GGUF repos too: `mentat use hf.co/<user>/<repo>:Q4_K_M`.
For a local `.gguf` file, create a `Modelfile` containing `FROM ./my-model.gguf`, run
`ollama create my-model -f Modelfile`, then `mentat use my-model`.

## Where models download from

mentat gets every model from the first of these sources that works:

1. **Docker Hub** (Docker's official `ai/` models): the same weights as on ollama.com, pinned by digest and
   checked against Docker Hub's checksum, installed into Ollama with Ollama's own settings for that model.
2. **Ollama library** (ollama.com), if Docker Hub fails or is blocked.
3. **Hugging Face** GGUF, if both are blocked, with the same Ollama settings applied.

Each model installs under its usual name whatever the source, and must call a tool correctly before setup
counts it. Fallbacks are printed as warnings.

- `mentat sources` shows the order. `mentat sources off hf` turns one off, `mentat sources on hf` back on.
- `--models-from docker|ollama|hf` uses only that source for one run.
- `scripts/model_sources.py` prints which models are available where (run weekly in CI).

## Network

Model downloads come from `registry.ollama.ai`, which redirects to `*.r2.cloudflarestorage.com`.
Both must be reachable over HTTPS. Quick check:

```bash
curl -s https://registry.ollama.ai/v2/library/qwen3/manifests/0.6b | head -c 120
```

It should print JSON starting with `{"schemaVersion":2`.

## Status

Tested end-to-end on Linux (Ubuntu, RTX 4060 Ti 16 GB) and Windows 11 + WSL2 (RTX A4000 16 GB).
1100+ automated tests (`uv run --group dev pytest -q`).

## Offline / air-gapped install

Build a self-contained ~96 KB bundle (`dist/mentat-offline.tar.gz`) containing the zero-dependency wheel,
`mentat-agent.vsix`, `install.sh` (Linux/WSL), and `install.ps1` (Windows):

```bash
python3 scripts/build_offline_bundle.py
```

Copy `dist/mentat-offline.tar.gz` to the offline machine, unpack, and run `./install.sh` (or `.\install.ps1` on Windows).

## Architecture, decisions & references

<!-- decisions:start -->
Latest 5 of 16 architectural decisions ([all decisions](docs/decisions/README.md) · [open-source & paper references](docs/references.md) · [architecture](ARCHITECTURE.md)):

- 2026-12-22 [Rentals of $5 or less run without asking, no weekly cap](docs/decisions/2026-12-22-rental-five-dollars-each.md)
- 2026-12-21 [Windows installer: always prompt to choose WSL distro, defaulting to existing](docs/decisions/2026-12-21-always-prompt-wsl-distro.md)
- 2026-12-20 [Harness switches ship default-OFF and earn ON via paired runs](docs/decisions/2026-12-20-switches-default-off.md)
- 2026-12-20 [Graduate SLIM_TOOLS to default ON and cap bench screens at 600s](docs/decisions/2026-12-20-slim-tools-default-on.md)
- 2026-12-20 [KiroCrew architecture review: adopt five local-fit patterns, skip gateway machinery](docs/decisions/2026-12-20-kirocrew-architecture-review.md)
<!-- decisions:end -->

## Development

```bash
uv run --group dev pytest -q
```
