# Plan: reactions the person can rely on

**Next issue:** #518, slice 1: code sets the reactions it knows to be true, and catches a typed "stop".

**Goal:** the person had never seen a reaction in normal use (Dec 19 2026) and left the design to us: the same as Claude's here. The model
picks under a firm rule, and code covers what it already knows.

**Today:** the prompt rule is soft, so the model rarely calls `react`. Code sets 👍 only when it passes a message to a running worker, and ✋
when the model calls `stop_worker`. The Stop button sets none. The terminal shows none.

**Wanted:** 👀 seen, 👍 working on it, ✅ done. ✋ goes: a stop is answered in words.

## Slices
1. S, agent core, no change to the prompt or the tools:
   - When the model set nothing: 👍 when a worker starts, ✅ on the request's own message when its worker finishes cleanly. The `reaction` event has
     no message id today and the panel marks the last message, so it needs one.
   - A typed "stop" during a run is caught in code, like "try again" (`RETRY_WORDS`), and gives the Stop button's line. No emoji.
   - Done when a real VS Code check shows 👍 on a started task and ✅ on the finished one, also after a reload and after a second message.
2. S, terminal: shows the same reactions. It belongs to the terminal client that shares the panel's session, so it waits for that.
3. S, prompt and tool: every message gets a reply or a reaction, and ✋ leaves the tool, the prompt, the panel and the tests.
   Count the reactions in saved chats first, those the model chose and those from code. It needs a before and after score and may not
   break a solid task, else it is dropped and slice 1 stays.
4. The react button of the message bar (moved here from #674): the person reacts to mentat's message. Picture first.
