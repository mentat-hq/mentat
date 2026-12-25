# Context page

**Context** is a tab beside the Overview (the inbox icon above the message box, or in mentat's tab the section "mentat" of VS Code's Explorer): what
mentat gets with every message in this folder, and what it has saved. Every chat in the folder shares it.

| Section | What it is | Sent to the model |
|---|---|---|
| Instructions | `.mentat/rules.md` and your rules (`~/.config/mentat/rules.md`, else the built-in list) | already in the system prompt; the page shows and opens them |
| Pinned | files, line ranges and folders (+ offers the active file, the selection, or a picker) | small files whole, big files as an outline (names and lines), folders as a file list |
| Notes | one-line facts, from you (+) or from mentat's `note` tool (teal icon) | every note, newest first |
| Saved | reports, plans, diffs (mentat's `save_item` tool) and screenshots | names only; mentat opens one with `read_saved` |

The meter in the header is the page's cost against the context window. The pins, notes and saved names are
capped at 3000 tokens (`context.BUDGET`, about 10% of a 32k window), newest notes first. A pin that
doesn't fit is named, not inlined.

## Store

One store per folder, next to the chat sessions, read by the panel and the CLI alike (no other setting):

```
~/.local/share/mentat/context/<sha256(folder)[:16]>/context.json   pins, notes, saved index
~/.local/share/mentat/context/<sha256(folder)[:16]>/saved/         saved files
```

`XDG_DATA_HOME` moves it (the UI checks use this to keep it in their sandbox). Code: `src/mentat/context.py`,
`context_reply` in `src/mentat/agent.py`, `_contextMsg` in `vscode-extension/extension.js`. Ghost chats can
read the store but mentat's `note` and `save_item` are off there.

Tests: `tests/test_context.py`, `scripts/uicheck/real/context-pane.json`.
