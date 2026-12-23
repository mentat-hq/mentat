# Worker view as a thread, and mentat full screen (Dec 23 2026, claude)

The person approved both designs on Dec 23 ("Build both", then "once done, push it through"). Mockups:
`scripts/mockups/proposals/worker-thread.json` and `full-screen.json`.

Landed in six PRs on Dec 23: 814, 818, 822 (worker view #301, #755, finished line #570), 824 and 836 (one status
icon #293), then full screen (#762).

Learned:
- A cloud container can run the real VS Code check: unpack the `code` .deb from packages.microsoft.com and set
  `MENTAT_VSCODE` to `usr/share/code/code`. `--my-profile` still needs odin.
- mentat can shorten the worker's answer in the report, so the two are matched by their words, not by their text.

## Full screen (issue 762)
- `body.fs-*` rules at the end of panel.css (1200px and wider), `fsSync` / `fsToggle` / `fsChats` in panel.js, `mentat.open` / `fullScreen` / `toggle*` commands in extension.js.
- The left side's state is in globalState (`mentat.leftHidden`). The right side is only put away; opening something brings it back.
- Shortcuts use the context key `mentat.chatFocused`, set by the panel: VS Code's `focusedView` is empty while the webview has the keyboard.
- The editor bar icon fills the window only when mentat sits in the secondary side bar (VS Code 1.102 or later). In the primary side bar it just opens mentat.
- A chat's date is its last change (the session file's mtime), so opening an old chat and leaving it keeps its place.
