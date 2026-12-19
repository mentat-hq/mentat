# Issue triage bot (dev tooling, not a mentat feature)

Every open issue needs a Type, Priority, Effort and Agent (native GitHub issue fields, see HANDOFF.md).
`.github/workflows/issue-triage.yml` flags issues missing one with `needs-triage`. `scripts/dev/triage.py` fills the
gaps on odin with the local Ollama model, so nobody has to.

- **What it does:** for each open issue missing a field it asks the model (`nemotron-3-nano:4b` by default, `TRIAGE_MODEL` or
  `--model` to change) for the four values plus a one-line reason, sets only the missing ones, comments with the
  reason and removes `needs-triage`. It never overwrites a field a person set.
- **Through mentat's own CLI:** by default each question goes through the headless `mentat --json` (PLAN mode, an
  empty temp folder, `--incognito`, reviewer and checks off), so every triage run also tests the CLI. The answer is
  read from the last `done` event and checked against the allowed values (one retry if it is malformed). A CLI
  failure is logged in `runs.jsonl`: file it as a bug. `--via ollama` asks Ollama directly with a JSON schema.
  Known CLI gaps: issues 375 (piped `--once` output mixes thinking into the answer) and 376 (no temperature
  option, so answers vary between runs).
- **Large issues:** for Effort L it also comments a one-line suggested split (steps in order).
- **Why it is not a user feature:** it talks to GitHub through odin's `gh` login. As a user feature it would be an
  explicit `mentat triage` command, off in offline mode, like Try PR. Decide that after measuring accuracy.
- **Timer:** `scripts/dev/install-triage-timer.sh` installs `mentat-triage.timer` (every 30 min). Each tick first runs
  `triage.py --check` (no model, one `gh` call) and only joins the GPU queue (`gpu-run.sh`, so it waits for an idle
  Ollama and 6 GB free RAM, and is stopped by the RAM watcher) when there is work. `flock -n` stops ticks piling up.
- **Reinstall after odin dies:** `scripts/gpu-wait.sh --install && scripts/dev/install-triage-timer.sh`
  (needs `gh auth login` with the `user` scope for issue fields). `--remove` uninstalls.
- **Run by hand:** `scripts/dev/triage.py --dry-run` (prints, sets nothing), `--check`, `--eval` (asks the model about
  issues that are already fully set and prints its accuracy per field), `--limit N`, `--dry-run --all --out FILE` (picks for every open issue, as JSON lines, for spot checks).
- **Logs** in `~/.local/share/mentat/triage/`: `runs.jsonl` (what it set and why), `overrides.jsonl` (a person later
  changed a value it set: accuracy = 1 - overrides / values set), `service.log`, `state.json`.
- **Other agents:** you can rely on it, but set all four fields yourself when you file an issue; the bot is the
  fallback. Change a wrong value in the issue sidebar and it is logged as an override.

## Model choice
Only `nemotron-3-nano:4b` for now. A first `--eval` of `gemma4:12b` against the 41 issues the person had triaged by hand
matched Type 33, Priority 12, Effort 22 and Agent 27 (of 41): Priority is a judgement call, so expect overrides.
Comparing models properly is a rental eval that needs its own approved plan (issue 334).
