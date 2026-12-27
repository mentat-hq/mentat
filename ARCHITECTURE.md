# mentat architecture

The model, mentat and its files are on the person's own computer. Model requests go only to llama.cpp's server on
127.0.0.1. Commands and SSH hosts can reach further. Everything drawn here exists today; ideas and plans
are GitHub issues. The pictures are drawn by `docs/diagrams/draw.py`: edit that file and run it, never the SVGs.

## Components

An arrow starts at the side that acts. Two heads mean a conversation: requests one way, answers back. Dotted arrows
leave the computer.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/architecture-dark.svg">
  <img src="docs/diagrams/architecture-light.svg" alt="mentat's page and the CLI start the mentat agent, one Python process with the orchestrator, the worker, tools and approvals. It talks to a llama.cpp server on the same computer. Tools reach project files, shell commands and SSH hosts.">
</picture>

The terminal chat runs the same session in its own process. `--no-orchestrator` leaves the orchestrator out, and pipes and very small windows have none unless you start mentat with `--orchestrator`.

### Legend

| Part | Where | What it does |
|---|---|---|
| Page | `ui/src/`, compiled into `src/mentat/page/` | What the person sees: messages, approval and diff cards, queue, Stop/Steer. |
| Page host | `src/mentat/webhost.py` and the `web*.py` beside it | Starts `mentat --json`, passes on only the messages the page may send, answers for files, projects and settings. |
| Page door | `src/mentat/web.py`, `src/mentat/starter.py` | Serves the page on this computer to this account only: a one-time code, then a key. Its icon in your apps, its start with the computer. |
| orchestrator | `src/mentat/orchestrator.py` | Front chat. Answers directly or dispatches a worker job; relays steering. On by default (setting `orchestrator`). |
| worker (Agent loop) | `src/mentat/agent.py` | Talks to the model, runs tools, emits progress, handles steer/cancel. Fresh context per job, discarded after. |
| SSH | `src/mentat/ssh.py` | `remote_read`/`remote_write`/`remote_exec` on hosts from ~/.ssh/config; never ssh to itself. |
| System prompt | `SYSTEM`, `DEFAULT_RULES`, `project_context()` | Base instructions, the rules list, mode/profile, project notes and git status. |
| Approvals and access | `src/mentat/approvals.py` (`_ALWAYS_ASK`), `src/mentat/access.py` | Decides what runs without asking; destructive and secret commands ask every time. |
| llama.cpp | `src/mentat/engine.py`, `src/mentat/llamacpp.py` | Local models only, on the person's own computer: `llm.py` refuses any other address. |
| Test harness | `tests/`, `scripts/uicheck/`, `.github/workflows/ci.yml` | Unit tests, headless UI recipes against a fake model server, CI on every PR. |

## States of one request

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/states-dark.svg">
  <img src="docs/diagrams/states-light.svg" alt="The orchestrator decides, then a worker run loops between model calls, tools, waiting for the person and checks. The orchestrator reviews the result. A request ends as done, not finished, stopped, error or interrupted.">
</picture>

This is a request on the page. "15 s skip" happens only in Hands-off: a card that nobody answers is skipped and listed at
the end. The dotted line is your next message: after any end but done, "continue" picks the work up.

## Decisions

- **100% local, almost no dependencies:** Python's standard library plus `prompt-toolkit` for the terminal chat and `python-tds` (pure Python) for SQL Server; the page is served by Python's own web server. Model requests go only to its own llama.cpp server (`127.0.0.1`). The code that reads data files and databases (`src/mentat/erg/`) isn't connected to the chat yet.
- **Single-model `orchestrator` + disposable `worker` (depth=1 flat):** same loaded model serves both roles via two contexts — avoids VRAM swapping and beats mixed `4b`/`12b` pairings on routing (`6/6`) and total latency (measured with gemma4:12b). Workers cannot spawn sub-workers.
- **Verbatim user request passthrough:** when `orchestrator` dispatches a `worker`, Python always includes the user's original message verbatim alongside orchestrator notes so edge-case requirements are never lost to paraphrasing.
- **Compact repo map:** `repo_map()` in `src/mentat/repomap.py` injects file paths and top symbols into `project_context()` up front (~500 tokens) to save exploratory turns.
- **Local stats and traces:** Stats for Nerds is one small local JSON file; run traces are append-only `.jsonl` files.
- **Lowercase naming:** stylize `mentat`, `orchestrator`, and `worker` in lowercase across UI, docs, and code. Worker run cards are labelled `fedaykin` (Dune flavour for the worker); older docs say Mentat/Fedaykin for orchestrator/worker.
- **Decisions and external references:** architectural rulings live in [docs/decisions/](docs/decisions/README.md) and clean-room open-source / paper patterns (adopted and skipped) live in [docs/references.md](docs/references.md).

## Events contract

`src/mentat/events.json` lists every message `type` between mentat and its page,
and which side uses each. Edit it first when you add or rename a type; `tests/test_events.py` fails if code and
file disagree. Only the type names are checked, not the payloads. The `mentat` side only sees types it sends (a
`"type": "x"` literal), so a type it only receives lists just `page`.
