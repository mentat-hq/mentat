# Plan: reactions the person can rely on

**Next issue:** none filed. Slice 1 (#518) is built; slice 3 is next and starts with counting the reactions in saved chats.

**Goal:** the person had never seen a reaction in normal use (Dec 19 2026) and left the design to us: the same as Claude's here. The model
picks under a firm rule, and code covers what it already knows.

**Today:** code sets 👍 when a worker starts or gets a message, and ✅ on the request when its worker finishes cleanly; otherwise the 👍 goes. The prompt rule is
soft, so the model rarely calls `react`. ✋ comes only when the model calls `stop_worker`. A typed "stop" and the Stop button set none. The
terminal shows none.

**Wanted:** 👀 seen, 👍 working on it, ✅ done. ✋ goes: a stop is answered in words.

## Slices
1. Done (#518): code sets the reactions it knows to be true, on the message they belong to, and catches a typed "stop".
   A run that didn't finish loses its 👍. No mark moves the text under it.
2. S, terminal: shows the same reactions. It belongs to the terminal client that shares the panel's session, so it waits for that.
3. S, prompt and tool: every message gets a reply or a reaction, and ✋ leaves the tool, the prompt, the panel and the tests.
   Count the reactions in saved chats first, those the model chose and those from code. It needs a before and after score and may not
   break a solid task, else it is dropped and slice 1 stays.
4. The react button of the message bar (moved here from #674): the person reacts to mentat's message. Picture first.
