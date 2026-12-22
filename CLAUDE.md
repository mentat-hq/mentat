# Claude Code in mentat

Read @AGENTS.md first, then HANDOFF.md. This file adds only what is specific to Claude Code.

## Model routing (the person's choice, Dec 22 2026)

Gauge every task by effort and risk before starting, and give it to the cheapest tier that does it reliably.
The tiers are the subagents in `.claude/agents/`, each with its model and effort pinned:

| Subagent | Model, effort | Use for |
|---|---|---|
| `recon` | Haiku, low | Read-only exploring, CI log and JSONL digests, status audits |
| `small` | Haiku, medium | Mechanical S edits with a clear spec: 16-120 lines in 1-2 files |
| `plumber` | Sonnet, medium | Scoped pass/fail work: CI flakes, scripts, stateful tests, plumbing |
| `builder` | Opus, high | Core M/L: harness, agent core, UI, races, unclear bugs |
| `rescuer` | Fable, high | Only after `builder` failed twice on the same task |
| `review-low` | Fable, low | Review of docs, scripts and mechanical diffs |
| `review-high` | Fable, high | Every review the person asks for; agent core, steering, CI, diffs over 150 lines |

- A session works at its own tier and hands lower-tier work down. An Opus session does builder work itself.
- Fable reviews and specs. It writes code only as `rescuer`, or for edits of 15 lines or fewer.
- Two failed tries move a task up one step: `small` to `plumber` to `builder` to `rescuer`. An Opus session's own two
  failures count as `builder`'s. State each failure cause before moving up. A Haiku or Sonnet session hands M/L up.
- Edits of 15 lines or fewer in files already open (handoff notes, issue fields, small fixes) stay in the main session.
- The issue's Effort field is the first signal (S = `small` if mechanical and stateless, else `plumber`; M/L = `builder`). Unclear: ask the person.
- A model the person names wins. Brief a subagent like a stranger: goal, files, limits, done-check, test command.
- Check a subagent's claims (git diff, test output) before reporting them.
- Never run two writing subagents on overlapping files in one worktree.

## PRs

`scripts/pr_watch.py` closes a draft PR after 15 minutes. Open PRs ready and arm auto-merge in the same step.
