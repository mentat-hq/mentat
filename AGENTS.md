# mentat — Agent Guidelines

Claude, Antigravity (agy) and mentat itself (gemma4:12b) work on this repo. Read HANDOFF.md first. Keep this
file under 3000 characters: mentat only reads the first 3000 (`project_context`).

- **Check first:** `git status`, `git log --oneline -5`. Never overwrite or discard changes you didn't make.
- **Branches:** main is protected and PR-only (mentat refuses commit/merge/push on main). One branch per
  task, `<agent>/<topic>` from latest origin/main. `git add` only the files you changed. Push, open a PR,
  then `gh pr merge <n> --auto --squash`: it merges when CI "checks" is green. Never leave a PR open.
- **Test before saying done:** `uv run --group dev pytest -q`, `node --check vscode-extension/extension.js`,
  `node scripts/webcheck.mjs vscode-extension/extension.js` (what CI runs). Extension changes: also
  `python3 scripts/build_vsix.py --bump` (CI fails on a stale .vsix) and
  `node scripts/uicheck/run.mjs scripts/uicheck/recipes/<name>.json` (headless, dark and light).
- **Minimal, themed UI:** icons over text, tooltips of 6 words max, mentat colours, no native
  checkboxes or stock buttons (webcheck flags them). Same rule in .mentat/rules.md.
- **UI changes in real VS Code:** `node scripts/vscode-real-check.mjs <recipe.json>` runs it in a sandboxed,
  headless VS Code at 1x and prints PASS/FAIL, measurements and screenshot paths. See
  docs/real-vscode-testing.md (also `open`/`eval`/`shot`/`stop` to explore a bug step by step). A UI PR
  is done only after a final run with `--my-profile` (the person's own settings, theme, extensions and
  scaling, copied read-only) passes; quote its second output line. `--show` opens a visible window.
- **Spare the PC:** at most 2 real VS Code checks run at once (it waits for a slot and 4 GB free RAM).
  Always `stop` an `open` sandbox; never loop launches.
- **Verify before claiming:** say something ran, merged, pushed or was fixed only if a command output in
  this task shows it. Say what you didn't check.
- **Small writes:** replace_in_file for edits; big files in parts. Never copy read_file line numbers.
- **Commits:** one change each, ending with `Co-Authored-By: <agent> (<model>) <...>` (mentat adds its own).
- **Your own logs (to analyse a session, read these, not the code):**
  `~/.local/share/mentat/sessions/<id>.json` is the chat; `<id>.workers/<YYYYMMDD-HHMMSS>.json` is one
  worker run: brief, summary, cancelled, actions, timeline (seconds since start per tool), messages. The
  newest-modified `<id>.json` is the current chat. Times are local.
- **Issues:** one problem per issue, quote the log line or command output that shows it, label `agy`.
- **Local-only:** agent and extension talk only to 127.0.0.1 / localhost / ::1 (Ollama).
- **Naming:** lowercase `mentat`, `orchestrator`, `worker` (the run card's `fedaykin` is the exception).
- **Privacy:** no personal emails in external requests; repo-local git identity; no firewall changes.
- **GPU (odin):** `mentat gpu` shows the running job and the queue. Run GPU work only as
  `~/.cache/mentat/gpu-run.sh <name> <cmd>`. Never kill a job or the lock.
