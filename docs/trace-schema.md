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
| `version` | int | schema version, `1` to `4` |
| `run_id` | str | random id of this run |
| `parent_id` | str | for a worker: the id of the orchestrator request that started it (all workers of one request share it); empty for a direct chat |
| `source` | str | `MENTAT_TRACE_SOURCE`, default `use`; the selfhost bench sets `bench` (filter these out of real-use data, e.g. for QLoRA) |
| `mentat` | str | mentat version that wrote it |
| `model` | str | the model that ran the loop |
| `context` | int | context window (num_ctx) the loop ran with |
| `role` | str | `agent` (direct chat) or `worker` (started by the orchestrator); `review` from version 2 |
| `started` | float | unix time the run started |
| `wall_s` | float | seconds from start to end, reviewer and check time included |
| `end` | str | `done`, `unfinished` (ended with a `NOT finished` or `Plan check` prefix), `max_turns`, `loop_stop`, `search_stop`, `cancelled` or `error` |
| `turns` | int | model calls of the loop, compaction summaries included (see `compactions`); a call whose tool call had broken arguments still counts |
| `prompt_chars` | [int] | characters sent per turn (messages + tools): the prompt size, whatever the cache did |
| `prompt_tokens` | [int] | Ollama `prompt_eval_count` per turn, as Ollama reports it (whether a prefix-cache hit lowers it depends on the Ollama version: compare with `prompt_chars` before reading it as prompt size) |
| `prompt_eval_ms` | [int] | Ollama `prompt_eval_duration` per turn, ms (prefill time) |
| `eval_tokens` | [int] | Ollama `eval_count` per turn (tokens generated) |
| `eval_ms` | [int] | Ollama `eval_duration` per turn, ms |
| `done_reasons` | [str] | Ollama `done_reason` per turn (`stop`, `length` = cut off, ...) |
| `compactions` | [int] | indexes into the per-turn lists of the turns that were compaction summaries, not work |
| `trims` | int | old tool outputs masked to save space ("old output removed") |
| `tool_calls` | int | tool calls the model made, `guarded_calls` included |
| `tools` | {str: int} | tool calls that really ran, by tool name |
| `guarded_calls` | int | tool calls a guard answered without running them (the guard is in `guards`) |
| `repeated_searches` | int | searches that ran (search, find_symbol, shell grep/rg/find) asking the same thing as an earlier one in the run |
| `edits` | int | edit tool calls that were saved |
| `edit_failures` | int | edit tool calls that ran and failed, or were undone by the edit check (`REVERTED`) |
| `edits_declined` | int | edits the person rejected |
| `files_edited` | int | distinct files with a saved edit |
| `guards` | {str: int} | how often each harness guard spoke (names below) |
| `switches` | {str: bool} | harness switches in force for the run: `switches.NAMES`, `WORKING_MEMORY`, `CODE_MAP`, `SLIM_TOOLS` (on by default, workers only; records before Dec 22 lack it), and the `guards.py` guards (`NAME` = acts, `NAME_SHADOW` = only records) |

The per-turn lists have one entry per turn, in order: tokens per turn is `eval_tokens[i]`, and leaving out the
indexes in `compactions` gives the work turns only.

Not in version 1: the orchestrator's own front-model calls and reviewer calls are not turns of any record
(their time is inside a worker's `wall_s`). A conductor record would be a new `role` value and needs version 2.

## Version 2 (Dec 19): reviews

Version 2 adds one field and one `role` value. Every version 1 field is unchanged.

| field | type | meaning |
|---|---|---|
| `reviews` | [obj] | one entry per reviewer call in the run (#296): `model`, `outcome` (`pass`, `flag` = problems sent back, `unparsed` = empty, cut off at `num_predict` or not the asked JSON, `error` = the call failed or was skipped), `problems` (count), `raw` (the reply, first 2000 characters), `error`, `done_reason`, `prompt_tokens`, `eval_tokens`, `load_ms` (model load time), `total_ms` |

`role` may also be `review`: the orchestrator's one review of a whole step-by-step run is its own record, with
`parent_id` set to the request, `model` = the reviewer, no turns, `wall_s` about 0, and the review in `reviews`. A `raw` reply is model text about the diff,
so version 2 records can hold file names and code words; they are still never written in incognito chats.

## Version 3 (Dec 20): task link, outcome, error class, approvals, conductor (#509)

Version 3 adds four fields and one `role` value (`conductor`). Every version 1 and 2 field is unchanged.

| field | type | meaning |
|---|---|---|
| `task_id` | str | task or issue id from `MENTAT_TASK_ID` (empty in normal interactive use) |
| `outcome` | str | `pass`, `fail`, or empty (stamped by bench or self-fix runner after hidden checks finish) |
| `error_class` | str | short fixed class (`ollama_http`, `bad_tool_call`, `tool_crash`, `timeout`, `context_overflow`, `cancelled`, `unknown`, or empty); never exception message text |
| `approvals` | [obj] | one row per approval prompt: `kind` (`edit`, `command`, `outside_folder`, `ssh`, `mcp`) and `decision` (`once`, `always`, `deny`); no paths or command text |

`role` may also be `conductor`: one record per orchestrator request (`parent_id` matches its workers) recording front-model calls in the standard per-turn arrays. Bench runs also append stamped records to `~/.cache/mentat-bench/traces/YYYY-MM-DD.jsonl` (`MENTAT_BENCH_TRACES`), keeping incognito interactive chats off disk.

## Version 4 (Dec 22): messages dropped from the main chat (#685)

Version 4 adds two fields. Every earlier field keeps its meaning, except a conductor's `prompt_chars` (below).

| field | type | meaning |
|---|---|---|
| `removed_messages` | [int] | `conductor` only, one entry per turn: old messages left out of that call because the chat no longer fit. The stored chat stays whole, so the same message counts again on the next call: use the largest entry, not the sum. Empty for every other role |
| `shortened_messages` | [int] | the same, for old messages and tool outputs that were cut short instead of removed |

From version 4, a conductor's `prompt_chars` is what was really sent, tool descriptions included. Before, it was the
whole stored chat without the tools. The size of the first prompt is entry 0 of `prompt_chars` or `prompt_tokens`.

### Querying locally (#510)

- **How often chats condense:** `python3 scripts/trace_report.py --condensing` reads every trace and prints summaries,
  hidden outputs, dropped messages and the first prompt's size by role, model and window (add `--bench` for bench runs).
- **Zero-dep CLI:** `python3 scripts/trace_report.py` summarizes recent JSONL traces (use `--bench` for bench traces or pass paths directly).
- **DuckDB views:** `duckdb -init bench/analysis/views.sql` exposes `runs`, `turns`, `reviews`, and `bench_tasks` over the JSONL/JSON files (no database shipped with mentat).

## Guard names

| name | when it trips |
|---|---|
| `bad_call` | the model's tool call had broken arguments; asked again |
| `repeat_limit` | Ollama stopped on its token-repeat limit; asked again |
| `silent_retry` | a warm model sent nothing for 60 s with an idle GPU; aborted and asked once more (#429) |
| `steer_continue` | a mid-run message got a short answer; the run went on (#121) |
| `cut_continue` | the reply was cut off at the length limit; asked to continue |
| `announce_nudge` | the reply said what it would do but did not do it |
| `unfinished_edit` | it stopped after a failed edit it never redid |
| `plan_untouched` | it stopped with files from its plan unchanged |
| `whitespace_diff` | it stopped with a whitespace-only diff |
| `checks_failed` | checks failed after its edits; asked to fix them |
| `test_first` | TEST_FIRST: its named check still fails |
| `test_first_ask` | TEST_FIRST: the task message asked for a check that fails now (once per run) |
| `test_first_not_set` | TEST_FIRST: the named check passed already or didn't run |
| `test_first_set` | TEST_FIRST: the worker named a check that fails now |
| `test_first_waived` | TEST_FIRST: the worker said the task can't be tested |
| `poka_yoke` | POKA_YOKE: an edit that would break the file's syntax was refused |
| `poka_yoke_path` | POKA_YOKE: a failed command on a missing path got the closest real path (counted even if a long output is cut before it) |
| `approach_ask` | APPROACH: a command was held back until the worker states its approach |
| `approach_set` | APPROACH: the worker stated an approach (asked or not) and it was accepted |
| `approach_reject` | APPROACH: the stated approach did not match the request's method or version |
| `intent` | INTENT: the run's brief was in the goal / done-when / limits form (once per run) |
| `means` | MEANS: the run's brief carried the conductor's one-line reading of the request (once per run) |
| `slim_tools` | SLIM_TOOLS: the run got the trimmed tool list (once per run) |
| `before_done` | CHECKLISTS: the before-done checklist |
| `before_edit` | CHECKLISTS: the before-first-edit checklist |
| `review` | the reviewer found problems |
| `review_fixup_undone` | checks failed after the edits made for the reviewer's points; they were undone (#296) |
| `read_ledger` | READ_LEDGER: a re-read got a pointer back |
| `same_read` | the same read twice in a row with no change |
| `reread` | lines already read twice got a note instead (#160) |
| `read_paging` | open-ended paging through a big file got a note |
| `search_repeat` | the same search again got its earlier result (#159) |
| `search_nudge` | too many searches since the last edit; asked to act |
| `search_stop` | the search budget ran out; the run stopped |
| `loop_nudge` | the same call kept giving the same result; asked to try something else |
| `loop_stop` | the loop guard stopped the run |
| `empty_done` | EMPTY_DONE on: the reply claimed a change but nothing changed in the task; asked to make it (#382) |
| `empty_done_shadow` | EMPTY_DONE shadow: the same, only recorded |
| `trimmed_reread` | TRIMMED_REREAD on: a read of lines whose output was removed got the saved note (#382) |
| `trimmed_reread_shadow` | TRIMMED_REREAD shadow: the same, only recorded (the read went on as usual) |
| `position_fix` | POSITION_FIX: the every-8-steps position note |
| `tripwire_note` | TRIPWIRES: the #296 watchdog's first trip, a note asking for a plan |
| `tripwire_stop` | TRIPWIRES: the watchdog tripped again and stopped the run |
| `tripwire_diff` | TRIPWIRES: code checks of the final diff flagged something; a one-time note before done |
| `focused_pass` | FOCUSED_DONE: the changed files' tests pass; told it can finish (#430) |
| `focused_failed` | FOCUSED_DONE: the changed files' tests fail (apart from pre-existing ones) |
| `pre_existing_skipped` | FOCUSED_DONE: the done-gate's pytest passed once pre-existing failures were deselected |
| `auto_notes` | AUTO_NOTES: after a compaction, the code-written facts were added to the task message (#382) |
| `fat_target` | `run_command` disk-image allocation targeting a FAT (`vfat`/`msdos`/`exfat`) directory was blocked (#632) |
| `build_repeat` | the same `run_command` failed with the same last error line twice in a task; appended a prebuilt/ask note once (#633) |

## Changing the schema

Add a field or change one only together with `VERSION` in `trace.py` and a new section on this page that says
what changed. Readers check `version` and skip records they don't know. New guard names don't need a new
version: list them in the table above (the test checks every `trip("...")` in `agent.py` is listed).
