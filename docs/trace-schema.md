# Trace schema (#384)

Every run of the agent loop (a direct chat turn, or one orchestrator worker) leaves one **trace record**:
numbers that say *why* a run passed or failed, not just whether. The DOE rounds (#366), the QLoRA data work and
the model scout all read these records, so the shape below is frozen. Code: `src/mentat/trace.py`.
`tests/test_trace.py` fails if this page and the code drift apart.

A version 1 record holds no prompts, file contents, paths or command text: counts, token numbers, timings and
names. From version 2, `reviews[].raw` and `reviews[].error` hold the reviewer's own reply text (see below).

## Where records go

- A `{"type": "trace", "trace": {...}}` event on the JSON channel. `bench/selfhost/run.py` keeps every one in
  `summary.json` under each task's `traces` list (the orchestrator's workers each add one).
- One line per run in `~/.local/share/mentat/traces/YYYY-MM-DD.jsonl`. Not written in incognito chats (the
  bench runs incognito, so bench records live only in `summary.json`), or with `MENTAT_TRACE=0`.

## Version 1 fields

| field | type | meaning |
|---|---|---|
| `schema` | str | always `mentat.trace` |
| `version` | int | schema version, `1` to `5` |
| `run_id` | str | random id of this run |
| `parent_id` | str | for a worker: the id of the orchestrator request that started it (all workers of one request share it); empty for a direct chat |
| `source` | str | `MENTAT_TRACE_SOURCE`, default `use`; the selfhost bench sets `bench` (filter these out of real-use data, e.g. for QLoRA) |
| `mentat` | str | mentat version that wrote it |
| `model` | str | the model that ran the loop |
| `context` | int | context window (num_ctx) the loop ran with |
| `role` | str | `agent` (direct chat) or `worker` (started by the orchestrator); `review` from version 2 |
| `started` | float | unix time the run started |
| `wall_s` | float | seconds from start to end, reviewer and check time included |
| `end` | str | `done`, `unfinished` (ended with a `NOT finished` or `Plan check` prefix), `max_turns`, `loop_stop`, `search_stop`, `still_stop`, `cancelled` or `error` |
| `turns` | int | model calls of the loop, compaction summaries included (see `compactions`); a call whose tool call had broken arguments still counts |
| `prompt_chars` | [int] | characters sent per turn (messages + tools): the prompt size, whatever the cache did |
| `prompt_tokens` | [int] | the server's `prompt_eval_count` per turn, the whole prompt, cached part included (runs before Dec 23 2026 used Ollama, where a cache hit could lower it) |
| `prompt_eval_ms` | [int] | the server's `prompt_eval_duration` per turn, ms (prefill time) |
| `eval_tokens` | [int] | the server's `eval_count` per turn (tokens generated) |
| `eval_ms` | [int] | the server's `eval_duration` per turn, ms |
| `done_reasons` | [str] | the server's `done_reason` per turn (`stop`, `length` = cut off, ...) |
| `compactions` | [int] | indexes into the per-turn lists of the turns that were compaction summaries, not work |
| `trims` | int | old tool outputs masked to save space ("old output removed") |
| `tool_calls` | int | tool calls the model made, `guarded_calls` included |
| `tools` | {str: int} | tool calls that really ran, by tool name |
| `guarded_calls` | int | tool calls a guard answered without running them (the guard is in `guards`) |
| `repeated_searches` | int | searches that ran (search, shell grep/rg/find) asking the same thing as an earlier one in the run |
| `edits` | int | edit tool calls that were saved |
| `edit_failures` | int | edit tool calls that ran and failed, or were undone by the edit check (`REVERTED`) |
| `edits_declined` | int | edits the person rejected |
| `files_edited` | int | distinct files with a saved edit |
| `guards` | {str: int} | how often each harness guard spoke (names below) |
| `switches` | {str: bool} | harness switches in force for the run: `switches.NAMES`, and `SLIM_TOOLS` (on by default, workers only; records before Dec 22 lack it) |

The per-turn lists have one entry per turn, in order: tokens per turn is `eval_tokens[i]`, and leaving out the
indexes in `compactions` gives the work turns only.

Not in version 1: the orchestrator's own front-model calls and reviewer calls are not turns of any record
(their time is inside a worker's `wall_s`). A conductor record would be a new `role` value and needs version 2.

## Version 2 (Dec 19): reviews

Version 2 adds one field and one `role` value. Every version 1 field is unchanged.

| field | type | meaning |
|---|---|---|
| `reviews` | [obj] | always empty since Dec 24 2026, when mentat's reviewer was removed. Before: one entry per reviewer call in the run (#296): `model`, `outcome` (`pass`, `flag` = problems sent back, `unparsed` = empty, cut off at `num_predict` or not the asked JSON, `error` = the call failed or was skipped), `problems` (count), `raw` (the reply, first 2000 characters), `error`, `done_reason`, `prompt_tokens`, `eval_tokens`, `load_ms` (model load time), `total_ms` |

`role` may also be `review` (until Dec 24 2026): the orchestrator's one review of a whole step-by-step run is its own record, with
`parent_id` set to the request, `model` = the reviewer, no turns, `wall_s` about 0, and the review in `reviews`. A `raw` reply is model text about the diff,
so version 2 records can hold file names and code words; they are still never written in incognito chats.

## Version 3 (Dec 20): task link, outcome, error class, approvals, conductor (#509)

Version 3 adds four fields and one `role` value (`conductor`). Every version 1 and 2 field is unchanged.

| field | type | meaning |
|---|---|---|
| `task_id` | str | task or issue id from `MENTAT_TASK_ID` (empty in normal interactive use) |
| `outcome` | str | `pass`, `fail`, or empty (stamped by the bench runner after hidden checks finish) |
| `error_class` | str | short fixed class (`ollama_http`, `bad_tool_call`, `tool_crash`, `timeout`, `context_overflow`, `cancelled`, `unknown`, or empty); never exception message text |
| `approvals` | [obj] | one row per approval prompt the person answered (since Dec 24 2026; empty before): `kind` (`edit`, `command`, `outside_folder`, `ssh`; `mcp` only in runs up to Dec 25 2026) and `decision` (`once`, `always`, `deny`); no paths or command text. `always` = remembered for the chat or the project. `ssh` covers host keys and remote commands, not passwords. `outside_folder` covers every question about reading a file, also `.env` and credentials. What runs without asking, or a prompt cut off by Stop, has no row |

`role` may also be `conductor`: one record per orchestrator request (`parent_id` matches its workers) recording front-model calls in the standard per-turn arrays. Bench runs also append stamped records to `~/.cache/mentat-bench/traces/YYYY-MM-DD.jsonl` (`MENTAT_BENCH_TRACES`), keeping incognito interactive chats off disk.

## Version 4 (Dec 22): messages dropped from the main chat (#685)

Version 4 adds two fields. Every earlier field keeps its meaning, except a conductor's `prompt_chars` (below).

| field | type | meaning |
|---|---|---|
| `removed_messages` | [int] | `conductor` only, one entry per turn: old messages left out of that call because the chat no longer fit. The stored chat stays whole, so the same message counts again on the next call: use the largest entry, not the sum. Empty for every other role |
| `shortened_messages` | [int] | the same, for old messages and tool outputs that were cut short instead of removed |

From version 4, a conductor's `prompt_chars` is what was really sent, tool descriptions included. Before, it was the
whole stored chat without the tools. The size of the first prompt is entry 0 of `prompt_chars` or `prompt_tokens`.

## Version 5 (Dec 28): how the run started (#1203)

Version 5 adds five fields, so that a failed chat can be run again the way it started. A conductor's record has only `via`:
its workers, with the same `parent_id`, have the rest.

| field | type | meaning |
|---|---|---|
| `via` | str | `page` (mentat's own page), `terminal`, or `json` (`mentat --json` started by something else, such as the bench) |
| `chat` | str | the id of the chat, as in its saved file |
| `mode` | str | `ask`, `edit`, `auto` or `hands-off`, when the run started |
| `commit` | str | the commit of the project, or of the worker's worktree, when the run started. Empty without git, and in a chat over several projects |
| `changed` | bool | there were uncommitted changes to files that git knows |

### Querying locally (#510)

- **How often chats condense:** `python3 scripts/trace_report.py --condensing` reads every trace and prints summaries,
  hidden outputs, dropped messages and the first prompt's size by role, model and window (add `--bench` for bench runs).
- **Zero-dep CLI:** `python3 scripts/trace_report.py` summarizes recent JSONL traces (use `--bench` for bench traces or pass paths directly).
- **DuckDB views:** `duckdb -init bench/analysis/views.sql` exposes `runs`, `turns`, `reviews`, and `bench_tasks` over the JSONL/JSON files (no database shipped with mentat).

## Guard names

| name | when it trips |
|---|---|
| `bad_call` | the engine couldn't read the model's tool call; asked again |
| `open_thought_call` | one of those: the call began inside an unfinished thought, so it didn't run |
| `empty_summary` | a summary of the chat came back empty or cut off, so it was asked for again without thinking |
| `edit_push` | a worker had thought for 40,000 characters without an edit and was asked for its first one |
| `edit_push_edited`, `edit_push_ignored`, `edit_push_answered` | how that push ended: at the first edit, after 5 replies without one, or at an answer in text (the run goes on) |
| `repeat_limit` | the server stopped on its token-repeat limit; asked again |
| `silent_retry` | a warm model sent nothing for 60 s with an idle GPU; aborted and asked once more (#429) |
| `steer_continue` | a mid-run message got a short answer; the run went on (#121) |
| `cut_continue` | the reply was cut off at the length limit; asked to continue |
| `announce_nudge` | the reply said what it would do but did not do it |
| `unfinished_edit` | it stopped after a failed edit it never redid |
| `plan_untouched` | it stopped with files from its plan unchanged |
| `whitespace_diff` | it stopped with a whitespace-only diff |
| `checks_failed` | checks failed after its edits; asked to fix them |
| `checks_unfinished` | the run of all tests ran out of time after the change's own tests passed; reported, not sent back (#311) |
| `slim_tools` | SLIM_TOOLS: the run got the trimmed tool list (once per run) |
| `review` | the reviewer found problems (until Dec 24 2026) |
| `review_fixup_undone` | checks failed after the edits made for the reviewer's points; they were undone (#296, until Dec 24 2026) |
| `same_read` | the same read twice in a row with no change |
| `reread` | lines already read twice got a note instead (#160) |
| `read_paging` | open-ended paging through a big file got a note |
| `search_repeat` | the same search again got its earlier result (#159) |
| `search_nudge` | too many searches since the last edit; asked to act |
| `search_stop` | the search budget ran out; the run stopped |
| `still_nudge` | tests red and none of the task's files changed in 25 replies; asked to fix one or report |
| `still_stop` | the same after 40 replies; the run stopped |
| `loop_nudge` | the same call kept giving the same result; asked to try something else |
| `loop_stop` | the loop guard stopped the run |
| `pre_existing_skipped` | the done-gate's pytest passed once pre-existing failures were deselected |
| `crowded_skipped` | a test failed in the run of all tests and passed when run again after the change's own tests: left alone, and named in the reply |
| `fat_target` | `run_command` disk-image allocation targeting a FAT (`vfat`/`msdos`/`exfat`) directory was blocked (#632) |
| `build_repeat` | the same `run_command` failed with the same last error line twice in a task; appended a prebuilt/ask note once (#633) |

## Changing the schema

Add a field or change one only together with `VERSION` in `trace.py` and a new section on this page that says
what changed. Readers check `version` and skip records they don't know. New guard names don't need a new
version: list them in the table above (the test checks every `trip("...")` in `agent.py` is listed).
