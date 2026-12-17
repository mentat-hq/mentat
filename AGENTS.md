# mentat — Agent Guidelines

Claude, Antigravity and mentat itself (gemma4:12b) all work on this repo. Read HANDOFF.md first; ARCHITECTURE.md has the diagram of how the parts fit.

- **Check first:** `git status` and `git log --oneline -5` before editing. Don't overwrite or discard
  changes you didn't make; commit them as WIP or ask.
- **Test before handoff:** Always test every new feature or change at least once before handing it back.
  - Every change: `uv run --group dev pytest -q`, `node --check vscode-extension/extension.js`, `node scripts/webcheck.mjs vscode-extension/extension.js` (what CI runs).
  - Python/CLI changes: also exercise the changed command.
  - VS Code extension changes: run `node --check vscode-extension/extension.js`, `python3 scripts/build_vsix.py --bump --install` (bumping the patch version busts VS Code & browser asset caches; the bundled .vsix must be rebuilt or CI fails), `node scripts/uicheck/run.mjs scripts/uicheck/recipes/*.json` (headless), and on odin optionally restart `code serve-web` (if running), and reload `http://127.0.0.1:8000/?folder=/home/reshdesu/mentat-demo` to verify the extension loads cleanly.
- **Verify before claiming:** only say something works, ran or was fixed if a command output shows it. Say what you didn't check.
- **Small writes:** edit with replace_in_file; write big files in parts (write_file, then append_file). Never copy read_file line numbers into files.
- **Commits:** small, one change each, clear message ending with a `Co-Authored-By:` line naming the agent and model, e.g. `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`, `Co-Authored-By: Antigravity (<model>) <agy@local>`, `Co-Authored-By: mentat (gemma4:12b) <mentat@local>` (mentat adds its own automatically). PR descriptions end with a matching line, e.g. `Generated with mentat · gemma4:12b · offline`. Update HANDOFF.md when state changes.
- **Branches and PRs:** main is protected. Never commit or push to main. One branch per task
  (`<agent>/<topic>`), created from the latest `origin/main`; push it, open a PR; CI job "checks" must
  pass. Auto-merge is on: when the PR is ready, run `gh pr merge <n> --auto --squash` and it merges
  itself once "checks" is green. Details: HANDOFF.md "Branch and PR flow". No git worktrees unless the
  person asks. Warnings are never ignored: fix them or report them.
- **Continuous handoff** (any agent may stop mid-task when its usage runs out; full steps in HANDOFF.md):
  - Take work from GitHub issues (labels claude, agy, mentat; good-for-mentat = small). One branch per issue.
  - Push your own branch after each meaningful step; no need to ask. Open a draft PR after the first push.
  - Keep a Done / Next / Tried and failed block at the top of the PR description, updated each push.
  - Taking over: continue the existing branch and PR, don't start a new one. Leave main clean.
- **main is the release:** the Update button installs from main. PRs merge only through auto-merge after CI "checks" pass (or by the person). Never leave a PR open: finish it, or close it with an issue for what's left.
- **Local-only invariant:** `mentat agent` and the Mentat VS Code extension must never make outbound network calls—only `127.0.0.1` / `localhost` / `::1` (Ollama).
- **Naming:** stylize `mentat`, `orchestrator`, and `worker` in lowercase across UI, docs, and code (the worker run card's `fedaykin` label is the one Dune exception).
- **Privacy & git hygiene:** Never include personal email addresses in external requests; use repo-local git identity; never add firewall rules without asking.
