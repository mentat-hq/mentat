# mentat — Agent Guidelines

Claude, agy and mentat (gemma4:12b) work here. Read HANDOFF.md first. Keep this
file under 3000 characters: mentat only reads the first 3000 (`project_context`).

- **MUST gauge before dispatch:** read Effort, pick the tier. S: fast tier. M/L: strong tier.
  Strongest only after strong failed twice. MUST split L into ordered steps first. Tier unclear: ask the person.
- **Check first:** `git status`, `git log --oneline -5`. Never discard changes you didn't make.
- **Branches:** main is protected and PR-only (mentat refuses commit/merge/push on main). One branch per
  task, `<agent>/<topic>` from latest origin/main. `git add` only the files you changed. Push, open a PR,
  then `gh pr merge <n> --auto --squash`: merges when "checks" and "real-vscode"
  pass. Never leave a PR open.
- **Test before saying done:** `uv run --group dev pytest -q`, `node --check vscode-extension/extension.js`,
  `node scripts/webcheck.mjs vscode-extension/extension.js` (what CI runs). Extension changes: also
  `node scripts/uicheck/run.mjs scripts/uicheck/recipes/<name>.json` (headless, dark and light).
- **No version bumps, no .vsix:** both are made at build time (commit count), never committed.
- **Minimal, themed UI:** icons over text, tips of 6 words max, no native controls/title= (webcheck).
  Colours: palette.css tokens only; accents var(--mode-accent) (tested).
- **UI changes in real VS Code:** `node scripts/vscode-real-check.mjs <recipe.json>` runs it in a sandboxed,
  headless VS Code at 1x and prints PASS/FAIL, measurements, screenshots. See
  docs/real-vscode-testing.md. A UI PR
  is done only after a final run with `--my-profile` passes; quote its second output line. CI real-vscode also scores each state vs its approved mockup, gate 90 (docs/mockups.md).
- **Spare the PC:** max 2 real VS Code checks at once; `stop` every `open` sandbox; kill no other job.
- **Verify before claiming:** say something ran, merged, pushed or was fixed only if command output in
  this task shows it. Say what you didn't check.
- **Small writes:** replace_in_file; big files in parts.
- **Commits:** one change each, ending with `Co-Authored-By: <agent> (<model>) <...>` .
- **Your logs:** `~/.local/share/mentat/sessions/<id>.json` (chat), `<id>.workers/` (worker runs).
- **Self-fix PRs** (label `needs-review`): never auto-merge; review first.
- **Issues:** one problem each, quote the log line. Set Type, Priority, Effort, Agent (sidebar).
- **User-facing text:** 1-2 plain sentences, then short bullets; no `;` lists.
- **Local-only:** agent and extension talk only to 127.0.0.1 / localhost / ::1 (Ollama).
- **Naming:** lowercase `mentat`, `orchestrator`, `worker`.
- **Privacy:** no personal emails in requests; repo-local git identity; no firewall changes.
- **GPU:** odin: `mentat gpu` = queue, run as `~/.cache/mentat/gpu-run.sh <name> <cmd>`. Rentals: `vast.py plan --auto`
  if <= $2 and in the $10/week (`vast.py week`); else post the plan, await a yes. Evals: docs/rental-evals.md.
