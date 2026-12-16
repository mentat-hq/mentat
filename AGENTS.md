# mentat — Agent Guidelines

- **Test before handoff:** Always test every new feature or change at least once before handing it back.
  - Python/CLI changes: run `uv run --group dev pytest -q` and exercise the changed command.
  - VS Code extension changes: run `node --check vscode-extension/extension.js`, `python3 scripts/build_vsix.py --bump --install` (bumping the patch version busts VS Code & browser asset caches), `uv run --group dev pytest -q`, restart `code serve-web` (if running), and reload `http://127.0.0.1:8000/?folder=/home/reshdesu/mentat-demo` to verify the extension loads cleanly.
- **Local-only invariant:** `mentat agent` and the Mentat VS Code extension must never make outbound network calls—only `127.0.0.1` / `localhost` / `::1` (Ollama).
- **Privacy & git hygiene:** Never include personal email addresses in external requests; use repo-local git identity; commit messages end with a `Co-Authored-By:` line; never add firewall rules without asking.
