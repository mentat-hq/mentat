# Can Qwen use GitHub's command line tool (gh)?

Written Dec 24 2026, before any run. Rule by Fable, go-ahead by the coordinator. End date: Dec 25 2026.

- **Setup:** newest main, the panel's default mode (conductor + worker), the default model of a 16 GB card, seed 42.
- **Tasks:** 5 read-only questions about mentat-hq/mentat with fixed answers (tasks.json). Graded by pattern.
- **Limit:** 6 minutes per question. Over it is a fail.
- **Arm 1, bare:** no help. **Arm 2, note:** the same with note.md as .mentat/rules.md.

## What each result means
- Bare passes 4 or 5: build nothing. The run stops at the fourth pass and arm 2 doesn't run.
- Otherwise arm 2 runs:
  - note arm passes 2 or fewer: park service work and drop MCP for workers.
  - note arm passes at least 2 more than bare: build notes that load when a task names the service.
  - anything else: no note loader; gh is used as it is.
- A run that breaks for a reason outside the model (GPU, network, sandbox) doesn't count and is repeated once.

## Why it can't write to GitHub
mentat runs in a bubblewrap box with no network, no home folder and no GitHub login. The only ways out are two
sockets: one to the local model, one to broker.py. The broker runs the real gh outside the box, and only for listed read
commands on mentat-hq/mentat. Checked by test_broker.py, which must pass before the first run.
