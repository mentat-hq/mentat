# dev tooling simplification (Dec 19, claude)
Done (merged): pre-push timing advisory (#420, PR 423); conflict poller conflict-poll.yml (PR 424; the old scan crashed
on a missing default_branch); handoff.d + docs/decisions (PR 426). Oracle box dropped, triage gym frozen.
In flight, auto-merge armed: 428 PR size check (#421), 434 fixes red main (412 + 425 broke the parity test; UI side #433).
Branches pushed, NO PR yet (open one at a time, cap 3, each needs its own PR text with Refs #N):
- claude/pr-status-table (#419): hourly PR status issue. When it runs, tell the coordinator to delete the Claude
  stall trigger trig_01NqAZVdXmmA5EJt9QVF2Pof.
- claude/flake-ledger (#416): ledger branch + weekly summary + bug per repeat flake. First run creates `flake-ledger`.
- claude/merge-group-support (#417): merge_group trigger + docs/merge-queue.md. Merge queue needs the repo moved to a
  free GitHub org (owner only); not started.
- claude/inspect-ai-spike (#418): verdict in docs/inspect-ai-spike.md: do not adopt now. Docs only; open it last.
Next: after 434 merges, merge main into 428 if it is red; then open the branches above in that order.
Not done: max 3 open Claude PRs / 48 h age / slice plan checks (#421), `mentat` slice proposal feature (#422),
auto-update of claude/* branches (Fable advises against; needs a GitHub App token if wanted).
Branch name `claude/*` is what the size check treats as a Claude PR.
