# One settings file for the terminal, VS Code and the web view

Branch `claude/project-thread-81m1ke`. No PR until the agent-core place is free.

- Done: `src/mentat/settings.py` owns `~/.config/mentat/settings.json`, `mentat config`, `/config`. The terminal reads it.
- VS Code still passes its own settings with each start (`--json` reads no saved ones). So until the next slice, a change on one
  side after the first read does not reach the other.
- Next slice: the extension copies changes both ways, `machine` scope for the mirrored keys, and `--json` reads the file.
- After that: tests that both sides offer the same, one engine per open chat, the web view.
