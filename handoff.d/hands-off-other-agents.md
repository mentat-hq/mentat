# Hands-off: 15 second cards and other AI agents

- Every Hands-off card waits 15 s (`skipped.py`, `WAIT_S`), counted again while the person moves the mouse or types in the panel.
- A command that starts another AI agent (`other_agents.py`) is rejected at once and listed at the end. Remembered rules don't change that.
- `otherAgents` holds a choice per agent: reject (default, also for one mentat learns later), ask (a 15 s card) or allow. Terminal: `mentat config otherAgents claude=ask`, for one chat `--other-agents claude=ask,codex=allow`. A command with several agents goes by the strictest. The single value saved before Dec 27 2026 counts as none. An allowed agent can start a rejected one itself, which mentat can't see. The page reads it from the person's own settings only.
- Allow runs the agent outside the write sandbox, since it keeps its sign-in in the home folder, but only when the rest of the command could run in Hands-off by itself. What it started is named at the end.
- Not seen on purpose: a name hidden in a variable or script, and commands on another host.
- Auto's Aggressive preset always asks before it starts another AI agent (`preset_runs`), whatever the switch says. An agent that the person named in an own preset's `allow`, or remembered with "always" on a card, runs: a remembered `codex exec` covers every option after it. `allow: ["npx"]` names no agent. Edit mode is unchanged.
