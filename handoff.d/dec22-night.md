# Dec 22 night, 10 PM ET (2026-12-22, claude)
The Claude usage limit is close. Goals: dec22-evening.md. Check facts with `gh` first. One thing at a time.

Done tonight: progress steps (#698), slim input (#705), Up recalls prompts (#703), llama.cpp up to setup and memory cap
(#707 to #728), grading faults fixed (#700, #713, #714, #716), faster UI checks (#720, #724). Baseline: 27 of 75.
Open and armed: #727 (live progress line), #729 (bench on llama.cpp, own note bench-llamacpp.md).

Leave alone: odin stays on, no restart, until the rentals are collected. Ollama stays until screenshots work on llama.cpp.

Next, in order:
1. Rentals, started from odin: model test (due 3:30 AM ET), harness comparison (due 8 AM ET), fix696 ($3 cap, the score
   for #696, whose fix waits on branch claude/project-thread-ukyf8a). Collect, then check with
   `python3 bench/remote/vast.py list` that no box is left.
2. llama.cpp, details in the last comment on #706: land the panel's model menu and Unload, then images (a small drawing
   works, screenshots are refused as too long), then the other callers and the default. Remove Ollama last.
   Way back on odin: `mentat engine use ollama`, `mentat engine stop`, reload the window.
3. Finished branches, one at a time under the PR limit: the logo (#679), the switch clean-up (five PRs), the README
   (#717), the UI check patches (ui-checks-speed.md).
4. New-chat screen (#721), then chat history (#722).

Waits for the person: the llama.cpp baseline on rentals (about $19), once #729 is merged. Also whether to build a
one-line "what I think you mean" before a job starts.
