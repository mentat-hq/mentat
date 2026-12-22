# Secret scan and git hooks

- gitleaks scans every PR (CI job `gitleaks`) and, locally, every commit via `.githooks/pre-commit`.
- Claude Code enables it via `.claude/settings.json` SessionStart, but not when the repo is attached/cloned after the session started (cloud threads): run the command yourself. Other clones: `git config core.hooksPath .githooks` (needs `gitleaks` on PATH, see scripts/secret-scan.sh).
- `.githooks/pre-push` runs `scripts/prepush.sh`: CI's "checks" locally, prints the suite time against this machine's own baseline (first run, kept 7 days, `MENTAT_PREPUSH_RESET=1` on a clean main; warn +20%, fail +50% or near CI's 15-min timeout), and on odin the real VS Code check for UI pushes (`MENTAT_PREPUSH_REAL=1|0` forces it). Docs-only pushes run `ci_guards.py` and the fast docs governance tests (`<1s`).
- Done means merged: before saying a thread is done, run `mentat loops done <thread-or-PR>` (exit 0 only if its PRs are merged and its loops closed). Record PRs on a loop with `open_loop(..., prs=[n])`.
- Allowlist entries live in `.gitleaks.toml` and need a written reason. Never --no-verify.
