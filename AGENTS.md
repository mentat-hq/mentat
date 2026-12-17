# mentat — Agent Guidelines

Claude, Antigravity and mentat itself (gemma4:12b) all work on this repo. Read HANDOFF.md first.

- **Check first:** `git status` and `git log --oneline -5` before editing. Don't overwrite or discard
  changes you didn't make; commit them as WIP or ask.
- **Test before handoff:** Always test every new feature or change at least once before handing it back.
  - Python/CLI changes: run `uv run --group dev pytest -q` and exercise the changed command.
  - VS Code extension changes: run `node --check vscode-extension/extension.js`, `python3 scripts/build_vsix.py --bump --install` (bumping the patch version busts VS Code & browser asset caches), `uv run --group dev pytest -q`, restart `code serve-web` (if running), and reload `http://127.0.0.1:8000/?folder=/home/reshdesu/mentat-demo` to verify the extension loads cleanly.
- **Verify before claiming:** only say something works, ran or was fixed if a command output shows it. Say what you didn't check.
- **Small writes:** edit with replace_in_file; write big files in parts (write_file, then append_file). Never copy read_file line numbers into files.
- **Commits:** small, one change each, clear message ending with a `Co-Authored-By:` line. Update HANDOFF.md when state changes.
- **Branches and PRs:** main is protected. Never commit or push to main. Make a branch
  (`<agent>/<topic>`), push it, open a PR; CI job "checks" must pass, then the person merges.
  Ask the person before pushing. Details: HANDOFF.md "Branch and PR flow".
- **main is the release:** the Update button installs from main, so only merge work that passed the checks.
- **Local-only invariant:** `mentat agent` and the Mentat VS Code extension must never make outbound network calls—only `127.0.0.1` / `localhost` / `::1` (Ollama).
- **Privacy & git hygiene:** Never include personal email addresses in external requests; use repo-local git identity; never add firewall rules without asking.
