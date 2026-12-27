# Code map

- `src/mentat/agent.py`: Agent.run/_run loop (MAX_TURNS 200, auto-compact at 85%), chat() streaming
  with `progress` events (phase, tokens, tok/s, silent seconds, GPU %), tools, approvals and remembered
  rules (~/.config/mentat/access.json `command_rules`), DEFAULT_RULES, sessions, `json_repl` (the JSON
  protocol: `task`, `steer`/`unsteer`, `cancel`, `retry`, approvals; events `progress`, `steered`,
  `done`/`cancelled` with `actions`).
- Harness (Dec 17): `outline.py` (outline tool + code map; `replace_lines` in agent.py), `plan.py`
  (`submit_plan`, big-file edit gate, step-per-worker big plans), `checks.py` (checks after edits, 3 repair
  tries). Worker logs: `<session>.workers/`.
- `src/mentat/orchestrator.py`: orchestrator chat with `dispatch_worker` / `steer_worker`; spawns a fresh
  `Agent` per job with the user's request verbatim; workers can't spawn workers. Emits `run_start`; the
  agent emits `tool_start`/`tool_end`; the panel draws them as run cards (`ui/src/panel/jobs.ts`, `views/JobLine.tsx`).
- `src/mentat/chatrecord.py`: what belongs to one chat (an id that lasts, worktree, pull request, jobs, saved items,
  pictures): `<session>.chat.json` for the open chat, inside `<session>.history/<id>.json` for a past one. `chatswitch.py`
  moves between chats. A ghost chat's record is only in memory.
- `src/mentat/ssh.py`: ~/.ssh/config hosts, per-host rules (~/.config/mentat/hosts.json: normal / read-only /
  ask), `decide()` for every remote read/write/exec, ControlMaster sessions, Hosts view snapshot, host-key /
  password / sudo prompts as `ssh_prompt` cards, tmux jobs (`remote_job_start/status`), live activity
  (`ACTIVITY`: what runs now, Stop) and the one-click terminal (`terminal_argv`). docs/ssh.md.
- `src/mentat/access.py`: outside-project reads, credentials, .env masking, command rules.
- `ui/`: the page with its Settings, in Solid 2.0 and TSX. `node ui/build.mjs` (needs `npm ci --ignore-scripts --prefix ui`
  once; `--watch` while you work) compiles them into `page/app.js` and `page/media/views.js`, which are committed: users need no
  Node, and CI checks the types and compares the files with the source. Never edit or merge those by hand; build again.
  `src/settings/`: the Settings page, shown by `src/panel/views/Settings.tsx`, answered by `src/mentat/websettings.py`.
  `src/panel/`: `host.ts` (the way to mentat), `events.ts` (message types), `on.ts` (messages in), `store.ts` (all shared state, changed only
  with `put()`), `views/`. `put()` sets and flushes: call it from handlers, never in a component body or an effect. Read a value inside the markup, not in the component's
  body, or it never updates: the headless tests fail on it. Call `flush()`
  before you measure or focus. More: `ui/node_modules/solid-js/skills/`.
- `ui/src/shared/chat/`: the chat's shared parts (scroll area with no
  scrollbar + turn rail + jump arrow, live line, composer, message). The panel and the worker view (`ui/src/worker/`) both build from it,
  so the worker view is the main chat pointed at the worker. Change chat look/scroll there, not in either copy.
  Worker view: fixed progress line under the header (click = full step list overlay), same live line as the chat.
  Worker prompt starts with WORKER_ROLE (it is fedaykin; steers are labelled "(From the person ...)" or "(From
  mentat ...)"); a message typed in the worker view is also copied to the conductor; reports reach the conductor
  as "fedaykin's report: ...".
- `src/mentat/web.py`: the page's door (address, one-time code, key, event stream). `webhost.py`: what stands behind it (runs
  `mentat --json`, `_from_page` rebuilds each message the page may send) with a module for each part: `webfiles.py`,
  `webprojects.py`, `websettings.py`, `webengine.py`. `starter.py`: the icon in your apps, the start with the computer.
- `bench/selfhost/`: self-hosting benchmark (docs/self-hosting-benchmark.md).
- `scripts/uicheck/`: headless UI tests (see docs/testing.md).
