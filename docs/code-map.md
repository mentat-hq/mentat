# Code map

Where to look for what. How the parts work together is in [ARCHITECTURE.md](../ARCHITECTURE.md). A file named without a folder is in
`src/mentat/`, and each one begins with what it does and why. `tests/test_docs_paths.py` fails when a code file named in the docs is gone.

## The agent

| Look for | File |
|---|---|
| The worker's loop, its prompts (`SYSTEM`, `WORKER_ROLE`), chats, the JSON messages (`json_repl`) | `agent.py` |
| The front chat, handing work to a worker, steering, its report | `orchestrator.py`, `requestchat.py`, `facts.py` |
| The worker's file and command tools, files too big to read whole | `workspace.py`, `bigfile.py` |
| What the worker knows at the start: rules files, pins and notes, code map, likely files | `projects.py`, `context.py`, `repomap.py`, `localise.py`, `outline.py` |
| Several projects at once | `projects.py`, `links.py` |
| A run for a page that opens in the middle of it | `runlog.py` |
| Planning first, one worker per step | `plan.py` |
| Fitting the chat into the model's context, what survives it | `ctxguard.py`, `guards.py`, `corrections.py` |
| Getting a stuck model going: no progress, silence, bad tool calls, early stops | `churn.py`, `editpush.py`, `silence.py`, `badcalls.py`, `nudges.py` |
| Messages while it works, Stop | `steer.py`, `stopping.py`, `typedanswer.py` |
| Tests and lint after edits, taking back an edit that broke something | `checks.py`, `focused.py`, `edittx.py` |
| Worktrees, undo, editing an earlier message | `worktree.py`, `worktrees.py`, `rewind.py`, `runsteps.py`, `runcommits.py`, `runundo.py`, `undostore.py` |
| What belongs to one chat, changing chats | `chatrecord.py`, `chatswitch.py`, `chatdates.py` |
| Pull request text, waiting for a pull request, open jobs | `prtext.py`, `prwatch.py`, `loops.py`, `donegate.py` |
| Message types between agent and page | `events.json`, checked by `tests/test_events.py` |
| Switches for experiments, numbers about each run | `switches.py`, `trace.py` ([fields](trace-schema.md)) |

## Approvals and Sietch

[security.md](security.md) has each rule with its code and test.

| Look for | File |
|---|---|
| Does a command ask, and what may it write | `approvals.py` |
| The four modes, Auto's presets, skipped cards | `modes.py`, `presets.py`, `skipped.py` |
| How much "always allow" remembers | `cmdrules.py` |
| Files outside the project, credentials, `.env` | `access.py` |
| What a command in the sandbox can see | `sietch.py`, `holds.py`, `scope.py`, `boxsetup.py` |
| `git push` and `gh` beside the sandbox, trusted sites | `signin.py`, `sites.py`, `blocked.py` |
| Secrets in a commit, private data going out | `secretscan.py`, `private.py` |
| Database commands, uploads, other AI agents, pushes to main | `databases.py`, `uploads.py`, `plaincurl.py`, `other_agents.py`, `main_guard.py` |
| `git` and `gh` in the sandbox: no push that overwrites or deletes | `src/mentat/guard/` |
| Limits on the network, still off | `netgate.py`, `roomnet.py`, `outside.py` |

## Other machines

`ssh.py` has the hosts from `~/.ssh/config`, the rules for each (`decide()`), sessions, prompts and long jobs. `remoteread.py` knows
which commands only look and run there without a card. More: [ssh.md](ssh.md).

## The page

| Look for | File |
|---|---|
| Who gets in: address, one-time code, key | `web.py` |
| The agent behind the page, what the page may ask it (`_from_page`) | `webhost.py` |
| Projects, files and changes, settings, engine and updates, notifications | `webprojects.py`, `webfiles.py`, `websettings.py`, `webengine.py`, `webnotify.py` |
| Saving from the editor | `filesave.py` |
| Files dropped on the page | `webdrop.py`, on the page `Drop.tsx` |
| The terminal: your shell in the sandbox, the button to your own terminal | `terminal.py`, `ownterminal.py` |
| The push button of the page's terminal | `pushing.py`, by way of `signin.py` |
| `git fetch`, `git pull` and `git push` typed there | `typedgit.py`, in the sandbox `guard/typed.py` |
| `gh` typed there | `typedgh.py`, at the door of `typedgit.py`. What changes GitHub: `ghcard.py`, its card is `GhBox.tsx` |
| What the terminal suggests while you type | `completions.py`, its data is made by `scripts/dev/completions.py`, newer tools by `scripts/dev/completions_help.py` |
| What it remembers between starts | `webstate.py` |
| The icon in your apps, the start with the computer | `starter.py` |
| Tab for `mentat` in your own bash, zsh and fish | `shelltab.py` |
| The window for when mentat can't start | `start.py`, `lost.py` (nothing but the standard library, `release.py`, `basics.py`) |
| The window: tabs, file tree, editor, menus | `ui/src/app/` |
| The code editor | `ui/src/editor/` |
| The terminal beside the chat, its screen (xterm.js), its commands | `ui/src/app/Terminal.tsx`, `ui/src/term/` |
| The chat: cards, composer, run lines | `ui/src/panel/`, its parts in `ui/src/shared/chat/` |
| The view of one worker | `ui/src/worker/` |
| Settings | `ui/src/settings/` |
| Colours, and the look of each part | `palette.css`, the other `.css` files in `src/mentat/page/` |

**Changing it.** `ui/` is Solid 2.0 and TSX.

- Run `npm ci --ignore-scripts --prefix ui` once, then `node ui/build.mjs` after each change (`--watch` while you work).
- Four files in `src/mentat/page/` are compiled and committed: `app.js`, `views.js`, `editor.min.js` and `term.min.js`. CI compares them with the source, so never edit or merge
  them by hand, build again. The other files there are written by hand.
- In `ui/src/panel/`, `on.ts` takes the messages in and `store.ts` holds all shared state. Change it only with `put()`, from handlers, never in a component's
  body or an effect.
- Read a value inside the markup, not in the component's body, or it never updates. Call `flush()` before you measure or focus.
- Change the chat's look or scrolling in `ui/src/shared/chat/`: the chat and the worker view both use it.

## The terminal

| Look for | File |
|---|---|
| Every `mentat` command and its options | `cli.py` |
| The chat, its input box, its menus | `termchat.py`, `tui.py`, `screen.py`, `menu.py`, `slashlist.py` |
| Slash commands | `commands.py`, `allowed.py`, `msgcmds.py`, `resume.py` |
| How answers and questions are drawn | `answer.py`, `asking.py`, `replytext.py`, `banner.py` |
| Pipes and small windows | `plain.py` |
| `mentat demo` and its tour | `demo.py`, `demo_files.py`, `tour.py` |

## The engine, setup and updates

| Look for | File |
|---|---|
| Starting llama.cpp's server, its models in memory | `engine.py`, `enginebuild.py` |
| Requests to it | `llm.py`, `llamacpp.py` |
| Which model fits this computer | `hardware.py`, `models.py` |
| The model list and downloads | `sources.py`, `model_sources.json`, `dockerhub.py` |
| Sharing the graphics card with other jobs | `gputurn.py`, `gpuqueue.py` ([queue](gpu-queue.md)) |
| Settings, saved folders closed to other accounts | `settings.py`, `ownfolders.py` |
| Updates, trying a pull request beside your mentat | `release.py`, `updates.py`, `daemons.py`, `devchannel.py` |
| Windows, removing Ollama | `windows.py`, `ollama_removal.py` |

## Data

`src/mentat/erg/` reads data files, SQL Server and Snowflake and computes statistics, chart points and the text of a chart (`mentat chart`, docs/group-comparison.md). In WSL, `winsql.py` reads a SQL Server as the signed-in Windows user, through `winsql.ps1` in Windows' own PowerShell; `wincheck.py` is the check of `mentat doctor --database`, and `odbc.py` looks up once which server is behind an ODBC source (nothing connects through ODBC); `inputs.py` binds what a person fills in (dates, a tool, lots) to a query for both readers, never in its text; `tests/winsql_check.py` tries them on GitHub's Windows machine. As a database user, `sqlserver.py` reads it through Microsoft's driver, which `drivers.py` fetches the first time (`sqlserver.lock` pins it) and which runs as a program of its own (`sqldriver.py`); `sqltls.py` looks at the server's certificate before that. `snowonly.py` is the same check of one SELECT and its inputs for Snowflake. `snowflake.py` reads Snowflake into Parquet through Snowflake's own driver, which it fetches the first time (`snowflake.lock` pins it) and which runs as a program of its own, signed in for many queries (`snowdriver.py`); `keep.py` keeps a sign-in in the desktop's password store, `script.py` runs a Python script that makes a table of a mentat file, in a sandbox of its own, `fetched.py` gets the rows of a mentat file's query, through `sqlfetch.py` those of a SQL Server (`tests/sqlserver_check.py` tries it on a real one), `runfile.py` is `mentat run` and `record.py` what each run leaves (docs/mentat-file.md) and `convertfile.py` is `mentat convert` (docs/jmp-files.md); and `tests/snowflake_check.py` tries the real driver against a stand-in server. `why.py` answers which step, tool or number is behind a measurement, from `layout.py` (what the columns are), `search.py` and `slide.py`; `bench/erg/` counts how often it is wrong. `odd.py` holds wild readings in and `missing.py` empties placeholders such as -999. `tool.py` gives the same answers to a worker in the chat. `demo.py` makes the file of `mentat chart --demo`. `wafer.py` is the terminal chat's `/wafer`: which columns, the counts and the map.

`src/mentat/chartpage.py` works out an answer's charts for the page, `analysispage.py` opens and runs a saved analysis there (docs/mentat-file.md, "On mentat's page"; `ui/src/app/analyses.ts` keeps the open ones, `Analysis.tsx` draws them), `chartbuild.py` what fits on the Chart Builder's places and its numbers, `ui/src/chart/` paints them.

## Tests and tools

| Look for | Where |
|---|---|
| Python tests, with a pretend model server | `tests/`, `tests/fake_llama.py` |
| Tests of the page in a browser | `scripts/uicheck/` ([testing.md](testing.md)) |
| Rules for the page's look, checked by script; mockups | `scripts/webcheck.mjs`, `scripts/mockups/` ([mockups.md](mockups.md)) |
| Benchmarks | `bench/selfhost/` ([self-hosting-benchmark.md](self-hosting-benchmark.md)), `bench/ladder/` |
| Checks before a push and in CI | `scripts/prepush.sh`, `scripts/ci_guards.py`, `.github/workflows/ci.yml` |
