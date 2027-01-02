# mentat architecture

The page or terminal, the agent, the model and your files are all on your own computer. This page describes the code on `main`:
what runs where, who may ask whom for what, and which file decides it. Ideas and plans are GitHub issues, not here.

The pictures are drawn by `docs/diagrams/draw.py`. Edit that file and run it, never the SVGs.

## What runs where

An arrow starts at the side that acts. Two heads mean a conversation: requests one way, answers back. Dotted arrows leave the computer.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/architecture-dark.svg">
  <img src="docs/diagrams/architecture-light.svg" alt="The page in your browser talks to mentat's page server, which starts the agent as a second Python process. The agent holds the orchestrator, the worker, approvals and tools. It talks to a llama.cpp server on the same computer. Commands run in Sietch's sandbox, and a plain git push or gh command beside it.">
</picture>

| Program | Started by | Code |
|---|---|---|
| The page, in your browser | the app icon or `mentat web` | `ui/src/`, compiled into `src/mentat/page/` |
| The page's server | the app icon, the start of the computer or `mentat web` | `web.py` and `webhost.py` in `src/mentat/` |
| The agent, `mentat --json` | the page's server, one at a time | `src/mentat/agent.py`, `orchestrator.py` |
| The terminal chat, `mentat` | you | the same agent, with `termchat.py` and `tui.py` instead of the page |
| llama.cpp's server | the first of them that needs it | `src/mentat/engine.py` |

Python uses its standard library, `prompt-toolkit` for the terminal and `jeepney` for the desktop's password store. The drivers of SQL Server and Snowflake are fetched when they are first needed. The page is built with Solid and
CodeMirror. Its compiled files are committed, so nobody needs Node to run mentat.

## The page's door

`web.py` is a small web server on 127.0.0.1. It knows nothing about chats, it only decides who gets in:

- Each start has a new address (only an update keeps it, below the open window), `<random>.localhost:6767` (or port 7676, or your own in Settings), so nothing left in the browser by another program can reach the page.
- A tab gets its key once, for a one-time code. The next tab gets a new key and the old one ends.
- A second `mentat web` or the app icon asks the running server for an address through a socket file that commands in the sandbox can't see.

`starter.py` makes the app icon and the start with the computer. Neither loads the model: the first request to it does.

## The page's host

`webhost.py` starts the agent, starts it again when it ends, and passes messages both ways as lines of JSON. `_from_page` is the one gate
between the page and the agent: it lets through only the messages it lists, each rebuilt from the fields it may have.

Five parts answer the page without the agent. Each lists its messages in `KINDS`:

| Part | Answers |
|---|---|
| `webprojects.py` | the list of projects, and the trust question before anything in a folder is read |
| `webfiles.py` | the file tree, files, changes, and saving from the editor |
| `webdrop.py` | files dropped on the page: into the open project, or a new one |
| `websettings.py` | settings, allowed commands, starters |
| `webengine.py` | llama.cpp, models, updates |

## The agent

- **`orchestrator`** (`orchestrator.py`) answers you. It has no file or command tools: it can react to your message, hand a job
  to a worker, steer it, retry its stuck step, restart it or stop it.
- **`worker`** (`agent.py`) does one job in a fresh context, with your request word for word. It can't start workers of its own.
- Both use the same loaded model, so nothing is swapped in the graphics card.
- `workspace.py` holds the worker's file and command tools, `ssh.py` those for other machines.
- `ctxguard.py` makes each request fit the model's context: it shortens tool output and old chat, never the task or your newest message.

`--no-orchestrator` leaves the orchestrator out. Pipes and very small windows have none unless you start mentat with `--orchestrator`.

**Events.** `src/mentat/events.json` lists every message `type` between the agent and the page, and which side uses each. Edit it first when you
add or rename one: `tests/test_events.py` fails when code and file disagree. It checks the names, not the contents.

## One request

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/states-dark.svg">
  <img src="docs/diagrams/states-light.svg" alt="The orchestrator decides, then a worker run loops between model calls, tools, waiting for the person and checks. The orchestrator reviews the result. A request ends as done, not finished, stopped, error or interrupted.">
</picture>

This is a request on the page. "15 s skip" happens only in Hands-off: a card that nobody answers is skipped and listed at
the end. The dotted line is your next message: after any end but done, "continue" picks the work up.

## A command's way

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/command-dark.svg">
  <img src="docs/diagrams/command-light.svg" alt="A command is first checked for secrets and private data, then approvals decide whether it asks. Without a card it runs in Sietch's sandbox, a plain git push or gh command to a trusted repository runs beside it, and a command you approved runs outside with your rights.">
</picture>

| Question | Decided in |
|---|---|
| Is a secret about to be committed or pushed? | `secretscan.py` |
| Is private data about to go out, in Hands-off? | `private.py` |
| Does it ask? | `runs_unasked` in `approvals.py`, with `modes.py`, `presets.py` and `cmdrules.py` |
| May it read this file or folder? | `access.py` |
| Does it delete data in a database? | `databases.py` |
| Does it send data with `curl` or `wget`, in Hands-off? | `uploads.py`, `plaincurl.py` |
| Does it start another AI agent? | `other_agents.py` |
| What may it write? | `sandbox_argv` in `approvals.py` |
| What can it see? | `view` in `sietch.py` |
| May it use your sign-in for git or `gh`? | `signin.py`, for the sites in `sites.py` |

## Sietch

Sietch is the protection around commands: the checks above and a sandbox made with `bwrap`. A command that nobody approved sees your project,
the system's programs and the tools in your home folder, not your other projects unless the command names one. It writes only in your project, the folders you picked and a few caches.

The sandbox doesn't limit the network yet, and a command that you approve runs outside it. Every rule with its code, its test and its limits:
[docs/security.md](docs/security.md).

## The engine

- `engine.py` starts one llama.cpp server on 127.0.0.1, with a key that only your account can read. It loads a model at the first request and frees
  it after 10 idle minutes.
- `llm.py` sends every chat request to it, and refuses any address but this computer. `llamacpp.py` translates requests and replies.
- `enginebuild.py` pins one llama.cpp release by checksum. `sources.py` and `dockerhub.py` pin each model by digest.
- `hardware.py` reads the graphics card's memory. `models.py` picks the model that fits.

## Files

- **mentat's edits** go through `workspace.py`. `edittx.py` checks each one as it is saved and takes it back if it broke something that worked.
  `lineends.py` keeps the file's line endings and encoding.
- **Your edits** in the page's editor go through `filesave.py`: only over an existing file of the project, and only while it is still the file you were
  shown.
- **Worktrees:** with the orchestrator on, a worker that changes files in a git repository works on its own branch in `.mentat/worktrees/`, not in your checkout
  (`worktree.py`, setting `workerWorktrees`). Several projects at once: `worktrees.py` and `links.py`.
  Without the orchestrator or without git, edits land in your folder, and `workspace.py` keeps what it needs to take them back.
- **Undo:** each finished step is a commit on that branch. Going back to a step is a new commit, so it can be undone too. `rewind.py` does the same for
  editing an earlier message.
- **Checks:** after a run's edits, `checks.py` runs the project's own tests and lint, and lets the worker repair what fails.

## Saved state

All of it is plain files on your disk. `ownfolders.py` closes mentat's folders to other accounts at every start.

| Path | Holds | Written by |
|---|---|---|
| `~/.config/mentat/settings.json` | your settings | `settings.py` |
| `~/.config/mentat/access.json` | trusted projects, allowed commands, folders to read, trusted sites | `tui.py`, `access.py`, `settings.py`, `sites.py` |
| `~/.config/mentat/hosts.json` | rules for each SSH host | `ssh.py` |
| `~/.config/mentat/rules.md` | your rules for every project | you |
| `~/.local/share/mentat/sessions/` | chats, their records and worker logs | `agent.py`, `chatrecord.py` |
| `~/.local/share/mentat/context/` | pins, notes and saved items of each project | `context.py` |
| `~/.local/share/mentat/page.json` | the page's projects with their mode, how you set the starters | `webstate.py` |
| `~/.local/share/mentat/traces/`, `stats.json` | numbers about runs, no text | `trace.py`, `agent.py` |
| `~/.local/share/mentat/engine/`, `models/` | llama.cpp with its key, the models | `engine.py`, `enginebuild.py` |
| `.mentat/` in a project | its rules, checks, starters, worktrees and list of running jobs | you, `websettings.py`, `worktree.py`, `loops.py` |

A ghost chat is kept in memory only.

## Data

`src/mentat/erg/` reads CSV and Parquet files with DuckDB, asks SQL Server and Snowflake, and computes statistics, chart points and the text of a chart for `mentat chart`
and for the `chart` tool, which a worker gets when the project has a data file or the person names one. mentat puts the tool's lines into the worker's report itself.

## Decisions

- Rulings, each with its date and reason: [docs/decisions/](docs/decisions/README.md).
- What mentat took from other projects and papers, and what it left: [docs/references.md](docs/references.md).
- Names: `mentat`, `orchestrator` and `worker` are lowercase. The prompts call a worker `fedaykin`, the page calls it Worker.

## Which test guards what

| Boundary | Tests |
|---|---|
| Who gets into the page | `tests/test_web.py` |
| What the page may ask the agent | `tests/test_webhost.py` |
| Message types on both sides | `tests/test_events.py` |
| What asks, in each mode | `tests/test_hands_off.py`, `test_auto_presets.py`, `test_command_rules.py` |
| What a command in the sandbox sees and writes | `tests/test_sietch.py` |
| Your sign-ins and trusted sites | `tests/test_signin.py`, `test_sites.py` |
| Files outside the project, `.env`, credentials | `tests/test_access.py`, `test_filesave.py` |
| Requests stay on this computer | `tests/test_agent.py`, `test_llm.py` |
| Undo keeps your own changes | `tests/test_undo_keeps_yours.py`, `test_edit_message.py` |
| The page itself, against a pretend model | `scripts/uicheck/` ([docs/testing.md](docs/testing.md)) |
