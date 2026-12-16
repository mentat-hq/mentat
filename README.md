# mentat

One command to set up local AI coding: [Ollama](https://ollama.com) runs an open model on your GPU,
and Mentat's own local-only VS Code extension (plus `mentat agent` in the terminal) uses it as a coding
agent. After the model download, nothing leaves your machine.

Works on Linux, inside WSL, and on Windows (where it sets up WSL for you). macOS isn't supported yet.

## Install and run

You need [uv](https://docs.astral.sh/uv/).

**Linux / WSL**

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
uvx --from git+https://github.com/reshdesu/mentat mentat setup
```

**Windows (PowerShell)**

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
uvx --from git+https://github.com/reshdesu/mentat mentat setup
```

On Windows this installs WSL with Ubuntu, VS Code and its WSL extension, then runs the Linux setup
inside WSL. The first run may stop after installing Ubuntu: open Ubuntu once to create your Linux
user, then run the same command again.

Setup also installs the `mentat` command (with `uv tool install`), so afterwards `mentat doctor`,
`mentat demo` and the rest work in a new terminal. To install or update it yourself:
`uv tool install --force git+https://github.com/reshdesu/mentat`.

> **Always install from this repo's URL.** The name `mentat` on PyPI belongs to a different,
> unrelated AI coding assistant, so a bare `uvx mentat` or `pip install mentat` installs that one,
> not this tool.

## What setup does

1. Installs Ollama (asks for sudo) and sets it to listen on localhost only, with a context window
   large enough for Cline.
2. Picks a model that fits your GPU and downloads it.
3. Installs VS Code if needed (Linux), checks it's new enough, and installs Mentat's bundled local-only
   VS Code extension from disk (zero network calls; pass `--with-cline` if you also want Cline).
4. Privacy and safety defaults: VS Code telemetry, experiments, update checks, and extension auto-updates
   off, Copilot chat hidden, and Mentat asks before editing files or running non-test commands.
5. Loads the model once and reports speed and how much of it fits on the GPU.

Setup also writes a small demo project with bugs to `~/mentat-demo`.

## Try it

```bash
mentat demo
```

(or `uvx --from git+https://github.com/reshdesu/mentat mentat demo` if you ran setup with uvx)

This opens the demo in VS Code. Click **Trust** if it says Restricted Mode, click the Cline icon,
and follow `TRY.md`: ask Cline to run the tests and fix the bugs. It asks before each command and
edit. `mentat demo --reset` puts the files back to the start.

## Stopping the model server

Ollama runs as a background service and starts with the computer. When idle it uses little memory,
and it unloads the model from the GPU after 5 minutes without requests.

```bash
ollama stop gpt-oss:20b            # free the GPU now
sudo systemctl stop ollama         # stop the server until next boot
sudo systemctl disable ollama      # don't start it at boot (enable to undo)
```

On WSL, `wsl --shutdown` from Windows stops everything.

## Model tiers

| Tier | Model | Download | GPU memory |
|---|---|---|---|
| small | qwen3:8b | 5.2 GB | 6-12 GB, or CPU only (slow) |
| medium | gpt-oss:20b | 13 GB | 14 GB+ |
| large | qwen3-coder:30b | 19 GB | 22 GB+ |

`auto` (the default) picks the largest that fits. `--vision` picks a model that can also read
images (qwen3-vl). `mentat models` shows what fits your machine and what's downloaded.

## Commands

```
mentat setup [--tier auto|small|medium|large] [--vision] [--model NAME] [--models-from SOURCE] [--dry-run] [--yes]
                 [--with-cline] [--keep-approvals] [--update-vscode] [--skip-vscode]
mentat update [--ext-only] update CLI + reinstall bundled VS Code extension
mentat agent [--dir PATH] [--model NAME] [--plan] [--sysops] [--auto-edit] [--once] [TASK]
mentat models              tiers, what fits, what's downloaded
mentat demo [--reset]      open a small project with bugs to try the agent on
mentat use MODEL           download any Ollama model and switch Cline to it
mentat doctor [--speed]    check everything
mentat offline on|off|status   block the Ollama service from the internet
mentat uninstall [--models]
```

## Other models

Any model from [ollama.com/library](https://ollama.com/library) works:
`mentat use qwen3:4b`. Hugging Face GGUF repos too: `mentat use hf.co/<user>/<repo>:Q4_K_M`.
For a local `.gguf` file, create a `Modelfile` containing `FROM ./my-model.gguf`, run
`ollama create my-model -f Modelfile`, then `mentat use my-model`.

## Networks that block Ollama's downloads

Some company networks block Ollama's download servers. Setup checks first and, if they're blocked,
gets the model somewhere else:

1. **Docker Hub** (Docker's official `ai/` models): the same model as on ollama.com. Setup downloads
   the model file, checks it against Docker Hub's checksum, and installs it into Ollama with Ollama's
   own settings for that model, so tool calling works the same.
2. **Hugging Face**, if Docker Hub is blocked too. Not every Hugging Face model calls tools correctly in
   Ollama, so these are ones that were checked: Qwen3-8B for small, Qwen3-14B for medium and large.

Choose the source yourself with `--models-from ollama|docker|hf`.

## Network

Model downloads come from `registry.ollama.ai`, which redirects to `*.r2.cloudflarestorage.com`.
Both must be reachable over HTTPS. Quick check:

```bash
curl -s https://registry.ollama.ai/v2/library/qwen3/manifests/0.6b | head -c 120
```

It should print JSON starting with `{"schemaVersion":2`.

## Status

Tested end to end on Linux (Ubuntu, RTX 4060 Ti 16 GB). The Windows/WSL path has unit tests only
and hasn't been run on real Windows yet.

## Offline / air-gapped install

Build a self-contained ~72 KB bundle (`dist/mentat-offline.tar.gz`) containing the zero-dependency wheel,
`mentat-agent.vsix`, `install.sh` (Linux/WSL), and `install.ps1` (Windows):

```bash
python3 scripts/build_offline_bundle.py
```

Copy `dist/mentat-offline.tar.gz` to the offline machine, unpack, and run `./install.sh` (or `.\install.ps1` on Windows).

## Development

```bash
uv run --group dev pytest -q
```
