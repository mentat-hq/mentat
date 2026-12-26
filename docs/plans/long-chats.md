# Plan: long chats that condense less often and more quietly

**Next issue:** slice 2 (keep approvals and undo, #686). Slice 1 (count) is built: `python3 scripts/trace_report.py
--condensing`. Its first real numbers still have to be read on the maintainer's PC. Slices 3 to 5 change how mentat condenses, so they wait for the Dec 22 eval results and need a before and after
score.

Moved here from #678.

The person likes how the Claude app condenses a long chat without interrupting them ("i like your way seems smoother", Dec 22 2026) and wants mentat's long chats to feel the same. Most of the machinery exists. The gap is in the main chat: it forgets old messages without a summary, and does not say so.

Their reason: "it is also beacause compaction happens often on the smaller models". So this plan covers two things: condensing **less often**, and condensing **more smoothly**.

## What happens today (main at 4e2b0bc)

**The worker** is in good shape:

- At 75% of the context window it hides old tool output, down to about 45%, and keeps the last 5 results (`ctxguard.py`).
- If that is not enough, it writes a summary and carries on by itself. The task stays word for word (`Agent.compact`).
- The panel shows "Compacting: summarizing the chat to free context" while that happens.

**The main chat (conductor)** never writes a summary. When its messages no longer fit, `ctxguard.fit` shortens old messages, then removes the oldest. Only the first request and the newest message are protected.

A test ran `ctxguard.prepare` with the conductor's settings on a made-up chat of 246 messages at 32k. It removed 106 messages, including "DECISION: use SQLite, never Postgres". The model gets the line "(106 earlier messages were removed to fit the context window)". The person sees nothing.

**Other gaps**

- Condensing clears the "allow in this chat" approvals and the undo checkpoints, because `compact()` calls `reset()`. Confirmed by calling `compact(quiet=True)` with a stub model reply: both lists were empty afterwards. mentat can then ask again for something already allowed, which is exactly the kind of interruption the person does not want.
- From reading the code: the panel's "Compact now" button condenses the saved chat, not the conductor's own memory. It then posts the summary as if it were a reply.
- From reading the code: after a window reload the conductor gets only the last 20 messages, 2,000 characters each.
- From reading the code: the usage popover marks auto-compaction at 85%. With the default settings, output is hidden at 75%, and the summary comes only when the window is nearly full.

## Why it happens so often: what fills the window at the start

A small window is partly spent before any work is done. Measured on main in this repo, for a worker with the default 32k window:

| Part | Characters |
|---|---|
| System prompt, no project files | 6,669 |
| Extra system prompt in this repo, mostly AGENTS.md and mentat's lessons file | 9,414 |
| Descriptions of 17 tools | 7,956 |
| **Total** | **24,039, about 6,300 to 8,100 tokens** |

The token range is an estimate (3.8 to 3.0 characters per token), not a model's count. An earlier note said about 7,300 tokens, which fits. The request, located code and any repo map come on top. The conductor starts much smaller: about 7,800 characters here.

| Window | Usable after room for the reply | Left after a 6,300 to 8,100 token start |
|---|---|---|
| 32k | 27,033 | about 19,000 to 20,700 |
| 16k | 11,468 | about 3,400 to 5,200 |
| 8k | 5,734 | nothing (see #517) |

How often it happens today is not known. The last count is from Dec 18, before hiding old output at 75% became the default: 2 of 10 benchmark tasks had a summary at the 85% setting.

## What the person should see

- The chat stays on screen, whole and scrollable. Condensing changes what mentat remembers, not what the person can read.
- No question, no pause to confirm, nothing to press. They can keep typing, and a message sent meanwhile is queued and answered.
- One quiet line in the chat where it happened, such as "Earlier messages condensed". Opening it shows the summary, so they can check what was kept.
- No summary posted as a reply.

## What must survive

1. The current task, word for word.
2. The person's decisions and standing rules from anywhere in the chat, in their own words where possible.
3. What is done, what is left, and what failed and why.
4. Approvals given for this chat, and undo.
5. The newest messages, untouched.

## Approach to test

A small model's summary can drop or invent facts, and it takes time to write. So let code keep what it can (the person's own messages, the task, the facts from tool results), and use the model's summary only for the rest. Condense between turns while the GPU is idle, before the window is full, so nobody waits for it.

To condense less often, start smaller and add less: shorten the fixed prompt and tool descriptions, load project rules only as far as the task needs, and keep long tool output out of the chat in the first place. Each cut can also remove something the model needs, so each is tested on its own.

## Slices

1. Done (#685). Count first, no behaviour change. Worker traces already record `compactions` (summaries) and `trims` (hidden outputs) per run, so report both per run, by model and window size, from the traces on the maintainer's PC. The conductor's removed messages are not recorded: add that count, and the size of the first prompt.
2. Fix: condensing keeps this chat's approvals and undo. No change to what the model sees.
3. Condense less often: a smaller start, one cut at a time, each behind a switch that ships off.
4. Main chat: condense instead of removing old messages, behind a switch that ships off. A reload restores the condensed memory instead of the last 20 messages.
5. Panel: the quiet line, "Compact now" acting on the conductor, and the right mark in the usage popover. Needs a mockup the person approves.

## CLI

- The same behaviour: no prompt, one dim line when it happens, approvals and undo kept.
- `/compact` exists and stays. It should also show the summary on request, as the panel's line does.

## Done when

- Summaries and hidden outputs per run are reported before and after, and both go down on the same tasks.
- A long-chat test plants several decisions early, fills the window, then asks about them. It reports how many survive before and after. The self-hosting benchmark tasks are too short to show this on their own.
- No solid task breaks with the switch on: the guard step of the fail-fast ladder (docs/self-hosting-benchmark.md).
- The time the person waits because of condensing is measured before and after.
- One `review-high` pass before commit, and a real VS Code check on the maintainer's PC, then `--my-profile`, for slice 5.

Related: #517 (an 8k window can't start a worker), #309 (closed, showing compaction in the conductor), PR #268 (the overflow guard), PR #593 (hiding old tool output).
