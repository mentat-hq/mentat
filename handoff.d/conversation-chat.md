# Chat that feels like a conversation (Dec 22 2026, claude)

Status: mockup waiting for the person's approval. No code, no PR. Their words: "vs one sided things like on it and stay
there 1 hour". Mockup: `scripts/mockups/proposals/conversation.json`. Fable reviewed it once.

## Rules for when mentat speaks
- A chat message only for news: what it found, trouble, a question, the finish. Never "still working", never per tool.
- Findings and questions go out at once. Trouble notes written by code: at most one per 5 minutes, and the same trouble
  updates its note in place ("failed 4 times").
- With no news, the pinned bar says so in place (time since the last progress, from about 3 minutes).
- One question at a time, two options at most, with what happens if nobody answers.
- No praise, dashboards or clock-time estimates.

## Slices, in build order (one at a time)
| # | Change | Where | CLI |
|---|---|---|---|
| 1 | Watchdog and retry notes shown in the chat (today: worker transcript only) | event + UI; the model sees nothing new | print the line |
| 2 | Pinned bar is the only live line: task, steps, now, time. The #570 card shows only at the finish, collapsed | UI | status line |
| 3 | The input answers an open question; options are buttons; bar says "Needs you"; a default when unanswered | UI + harness | numbered options |
| 4 | One plan sentence instead of "On it." | agent core (prompt) | same text |
| 5 | Optional one-sentence `found` on the checklist tool, posted to the chat and kept by the harness | agent core | print the line |
| 6 | Mid-run answers know the findings and changed files, not just the current step | agent core | needs typing during a run, which the terminal can't do yet |

4 to 6 wait for the Dec 22 eval readout and each need a before/after benchmark. 1 and 3 touch `src/mentat`, so they
also merge after the readout. gemma often skips the checklist tool: measure `found` use first.
Not drawn yet: the finish state, and the bar while it is working.
