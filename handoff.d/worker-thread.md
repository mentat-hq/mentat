# Worker view as a thread, and mentat full screen (Dec 23 2026, claude)

The person approved both designs on Dec 23 ("Build both", then "once done, push it through"). Mockups:
`scripts/mockups/proposals/worker-thread.json` and `full-screen.json`.

Pieces, one PR each, all on `claude/project-thread-89zsn2`:

1. Worker view (#301, #755): one header line, steps card, one quiet line per group of calls, live line, slim input, model
   label with its context ring. On top of #752.
2. Finished worker's line in the chat (#570): what it did, failures included, a click reopens the worker.
3. One status icon, Overview in the worker's column (#293).
4. Full screen at 1200 px and wider: left side, three hide and show buttons with shortcuts, state remembered.
5. A files button in full screen. The mentat icon in VS Code's editor bar is the way back.

Learned:
- A cloud container can run the real VS Code check: unpack the `code` .deb from packages.microsoft.com and set
  `MENTAT_VSCODE` to `usr/share/code/code`. `--my-profile` still needs odin.
- mentat can shorten the worker's answer in the report, so the two are matched by their words, not by their text.
