# One settings file for the terminal, VS Code and the web view

- `src/mentat/settings.py` owns `~/.config/mentat/settings.json`. `mentat config`, `mentat use` and `/config` save there, and the terminal reads it.
- `vscode-extension/shared.js` keeps VS Code's settings page and the file equal, both ways.
- A command mentat runs can't change or create the file.
- Known limits: `access.json` is written without `settings.lock`, and a remote window reads only its own machine's file.
- Not tried: WSL and SSH windows, Windows, macOS, code-server.
- Next: tests that both sides offer the same, one engine per open chat, the web view.
