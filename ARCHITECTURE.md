# mentat architecture

Everything runs on the person's own machine. The only network traffic goes to llama.cpp's server on 127.0.0.1.
Solid boxes and lines exist today. Dashed ones are planned; each links to a GitHub issue.
When a planned part ships, make it solid and remove it from the Planned row.

```mermaid
flowchart LR
  person([Person])

  subgraph VSC["VS Code"]
    direction TB
    webview["Chat panel webview<br/>vscode-extension/extension.js<br/>(chat, cards, queue, rail)"]
    host["Extension host<br/>extension.js<br/>(spawns agent, diffs, menus, settings)"]
    webview <-->|postMessage| host
  end

  subgraph AGENT["Python agent: mentat --json (src/mentat/agent.py)"]
    direction TB
    orch["orchestrator (orchestrator.py)<br/>chats, dispatch_worker, steer_worker<br/>same model, own context"]
    loop["worker = Agent loop<br/>chat, steer, cancel, progress events,<br/>loop detection, compaction<br/>(fresh context per job)"]
    prompt["System prompt<br/>SYSTEM + RULES + mode/profile<br/>+ project context"]
    tools["Tools<br/>list_files, read_file, search,<br/>replace_in_file, write_file, append_file,<br/>run_command, ask_user"]
    ssh["SSH (ssh.py)<br/>hosts from ~/.ssh/config, ControlMaster,<br/>remote_read / write / exec"]
    guard["Approvals and access<br/>allowlist, remembered approvals,<br/>always-ask list, access.py<br/>(outside reads, secrets, .env masking)"]
    mcp["MCP hub (mcp.py)<br/>servers from Claude / Kiro / agy configs,<br/>ask once to start"]
    orch -->|"job (verbatim request + notes) / steer"| loop
    loop -->|"result + actions"| orch
    loop --> prompt
    loop --> tools
    tools --> guard
    tools --> ssh
    loop --> mcp
  end

  rules[("Rules<br/>DEFAULT_RULES or<br/>~/.config/mentat/rules.md")]
  projnotes[(".mentat/rules.md, AGENTS.md,<br/>git status, repo map")]
  engine[["llama.cpp server on 127.0.0.1:11435<br/>gemma4:12b (default),<br/>nemotron-3-nano:4b (reviewer)"]]
  fs[("Project files and shell<br/>on this machine")]

  person <--> webview
  host <-->|"JSON lines over stdin/stdout"| orch
  rules --> prompt
  projnotes --> prompt
  loop <-->|"/v1/chat/completions, streamed"| engine
  orch <-->|"/v1/chat/completions"| engine
  guard -->|"approved calls only"| fs
  guard -.->|"approval cards"| host

  subgraph TEST["Test harness (headless, never on the person's display)"]
    direction TB
    pytest["pytest (tests/)"]
    uicheck["scripts/uicheck<br/>serve.py + run.mjs recipes<br/>+ fake_ollama.py, dark and light"]
    ci["GitHub CI job 'checks'<br/>pytest, node --check, webcheck"]
  end
  uicheck -.->|"MENTAT_LLAMACPP_API"| loop
  uicheck -.->|"window.__mentat hook"| webview

  subgraph PLANNED["Planned"]
    direction TB
    asyncw["Async worker thread<br/>orchestrator answers while<br/>the worker runs (#62)"]
    ssh2["SSH phase 2 (#8)<br/>prompt cards, tmux jobs,<br/>Hosts panel"]
    catalog["Model catalog (#9)<br/>models.json per VRAM tier,<br/>Try it with local bench"]
  end
  orch -.-> asyncw
  ssh -.-> ssh2
  host -.-> catalog

  classDef planned stroke-dasharray: 5 5,fill:#f6f1e7,color:#555;
  class asyncw,ssh2,catalog planned
  style PLANNED stroke-dasharray: 5 5
```

## Legend

| Part | Where | What it does |
|---|---|---|
| Chat panel | `vscode-extension/extension.js` (webview HTML/JS) | What the person sees: messages, approval and diff cards, queue, Stop/Steer. |
| Extension host | `vscode-extension/extension.js` | Starts `mentat --json`, relays JSON lines, opens diffs, menus (Rules..., Approved commands...), settings. |
| orchestrator | `src/mentat/orchestrator.py` | Front chat. Answers directly or dispatches a worker job; relays steering. On by default (`mentat.orchestrator`). |
| worker (Agent loop) | `src/mentat/agent.py` | Talks to the model, runs tools, emits progress, handles steer/cancel. Fresh context per job, discarded after. |
| SSH | `src/mentat/ssh.py` | `remote_read`/`remote_write`/`remote_exec` on hosts from ~/.ssh/config; never ssh to itself. |
| System prompt | `SYSTEM`, `DEFAULT_RULES`, `project_context()` | Base instructions, the rules list, mode/profile, project notes and git status. |
| Approvals and access | `agent.py` (`_ALWAYS_ASK`, `remember*`), `src/mentat/access.py` | Decides what runs without asking; destructive and secret commands ask every time. |
| MCP hub | `src/mentat/mcp.py` | Starts local MCP servers found in other tools' configs, after one approval. |
| llama.cpp | odin, RTX 4060 Ti 16 GB | Local models only. No other outbound calls (CI test enforces it for the extension). |
| Test harness | `tests/`, `scripts/uicheck/`, `.github/workflows/ci.yml` | Unit tests, headless UI recipes against a fake model server, CI on every PR. |
| Planned (dashed) | issues #62, #8, #9 | Async worker thread, SSH phase 2, model catalog. |

Data flow for one turn: person types → webview → host → orchestrator (stdin) → worker → llama.cpp → tool call → approval check
→ tool runs → result back to the model → progress/messages to host (stdout) → webview.

## Decisions

- **100% local, zero runtime dependencies:** pure Python stdlib + zero-dependency VS Code extension. Talks only to its own llama.cpp server (`127.0.0.1`).
- **Single-model `orchestrator` + disposable `worker` (depth=1 flat):** same loaded model (`gemma4:12b` on 12–16 GB GPUs) serves both roles via two contexts — avoids VRAM swapping and beats mixed `4b`/`12b` pairings on routing (`6/6`) and total latency. Workers cannot spawn sub-workers.
- **Verbatim user request passthrough:** when `orchestrator` dispatches a `worker`, Python always includes the user's original message verbatim alongside orchestrator notes so edge-case requirements are never lost to paraphrasing.
- **Compact repo map:** `repo_map()` in `src/mentat/agent.py` injects file paths and top symbols into `project_context()` up front (~500 tokens) to save exploratory turns.
- **Append-only `.jsonl` local stats:** lightweight local event log (zero locks, zero dependencies) for Stats for Nerds and productivity tracking.
- **Lowercase naming:** stylize `mentat`, `orchestrator`, and `worker` in lowercase across UI, docs, and code. Worker run cards are labelled `fedaykin` (Dune flavour for the worker); older docs say Mentat/Fedaykin for orchestrator/worker.
- **Decisions and external references:** architectural rulings live in [docs/decisions/](docs/decisions/README.md) and clean-room open-source / paper patterns (adopted and skipped) live in [docs/references.md](docs/references.md).

## System Integration Flow

```mermaid
sequenceDiagram
  actor User
  participant Panel as VS Code Panel
  participant Orch as orchestrator (mentat)
  participant Work as worker (disposable)
  participant LLM as llama.cpp (127.0.0.1)

  User->>Panel: message / prompt
  Panel->>Orch: task (JSON over stdio)
  Orch->>LLM: chat (small context + repo_map)
  alt Direct chat / status question
    LLM-->>Orch: reply (no tool call)
    Orch-->>Panel: stream answer (~1.5s)
  else Coding / stats / ops task
    LLM-->>Orch: dispatch_worker(notes)
    Orch->>Work: spawn fresh context (verbatim user request + notes)
    loop Tool steps (depth = 1)
      Work->>LLM: chat (focused context + 7 tools)
      LLM-->>Work: tool call (read / edit / run_command)
      opt Needs approval
        Work-->>Panel: approval card (Once / Session / Always / Decline)
        User->>Panel: approve
        Panel->>Work: approval reply
      end
      Work-->>Panel: live progress (phase, tok/s, GPU %)
    end
    opt Mid-run user message
      User->>Panel: "actually use JSON instead"
      Panel->>Orch: steer
      Orch->>Work: inject steer at next step boundary
    end
    Work-->>Orch: done(summary + real actions log)
    Note over Work: worker context discarded
    Orch-->>Panel: final summary + actions footer
  end
```

## Events contract

`src/mentat/events.json` lists every message `type` between the agent, `extension.js` and the panel scripts,
and which side uses each. Edit it first when you add or rename a type; `tests/test_events.py` fails if code and
file disagree. Only the type names are checked, not the payloads. The agent side only sees types it emits (a
`"type": "x"` literal), so a type the agent only receives lists just `extension` or `panel`.
