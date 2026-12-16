# mentat — Agent Guidelines

- **Test before handoff:** Always test every new feature or change at least once before handing it back. Run `uv run --group dev pytest -q` and exercise any new CLI, agent, or VS Code extension behavior (e.g., `python3 scripts/build_vsix.py --install` + live or automated check).
- **Local-only invariant:** `mentat agent` and the Mentat VS Code extension must never make outbound network calls—only `127.0.0.1` / `localhost` / `::1` (Ollama).
- **Privacy & git hygiene:** Never include personal email addresses in external requests; use repo-local git identity; commit messages end with a `Co-Authored-By:` line; never add firewall rules without asking.
