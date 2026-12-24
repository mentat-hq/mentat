# Plan: a chat that talks while mentat works

**Next issue:** #681, slice 1: trouble notes in the chat.

**Goal (the person, Dec 22 2026):** "I want chat to feel more like a conversation", not one line and then nothing for an hour.
Approved picture: `scripts/mockups/proposals/conversation.json`.

## Rules for when mentat speaks
- A chat message only for news: what it found, trouble, a question, the finish. Never "still working", never per tool.
- Findings and questions go out at once. Trouble notes written by code: at most one per 5 minutes, and the same trouble
  updates its note in place ("failed 4 times").
- With no news, the live line says so in place (time since the last progress, from about 3 minutes).
- One question at a time, two options at most, with what happens if nobody answers.
- No praise, dashboards or clock-time estimates.

## Slices, one at a time
| # | Change | Where | Terminal |
|---|---|---|---|
| 1 | S/M. The watchdog's notes (retry, restart, stop) reach the chat. Today they are `info` lines in the worker's transcript only (`Orchestrator._watchdog`). They need an event of their own, since `info` also carries routine lines | event, panel | prints the line |
| 2 | Done (#727): the live line is the last thing in the chat | panel | status line |
| 3 | M. The input answers an open question. A default when nobody answers | session, panel | numbered options |
| 4 | S. One plan sentence instead of "On it." | prompt | same text |
| 5 | M. A one-sentence `found` on the checklist tool, posted to the chat | agent core | prints the line |
| 6 | M. Answers during a run know the findings and changed files, not only the current step | agent core | needs typing during a run |

- **Slice 1 shows the model nothing new,** so it needs no benchmark. Its proof: the requests to the model are the same before and after.
- **Slices 4 to 6 change what the model gets.** Each needs a before and after score.
- **Before 5:** count how often qwen3.8:27b-q3 uses the checklist tool in saved runs. Under half of the runs: drop slice 5.
- **Before 6:** a plain question typed during a run can be passed on as a steer. Try about 20 saved messages on the conductor alone.
