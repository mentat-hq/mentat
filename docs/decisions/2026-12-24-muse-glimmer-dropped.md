# Muse Glimmer 1.5 30B is dropped, qwen3.8:27b-q3 stays the model for 16 GB cards

Date: 2026-12-24

**Decision:** Muse Glimmer 1.5 30B (Unsloth's UD-Q3_K_XL, 3 bits) doesn't replace qwen3.8:27b-q3. mentat never had an entry for it, and its
coding plans are deleted. Its speed plan stays until the next speed probe is made from it.

**Why:** Three steps on rented RTX 4060 Ti cards, each with its rule written first. A run may take 30 minutes.

| step | result |
| --- | --- |
| speed | fits (13.1 GB), 18.4 tokens a second against Qwen's 39.0 |
| coding, seed 42 | pr204, pr143 and pr210 solved, pr146 not. No saved Qwen run had solved pr143 or pr210 |
| repeat, seeds 43 to 45 | pr143 solved once in three runs, pr210 not in two. Two lost wins end the test |

In three of the five repeats it stopped within 2 minutes. In two of them it had answered the runner's short status question as if that were
the end of the job.

**What it doesn't show:** Whether it solves the easy tasks. That part was stopped with the rest. Whether another prompt would keep it working
wasn't tried.

**What would reopen it:** a new version of the model, or a harness change that keeps a model working after a status question.

**Links:** runs [1](https://github.com/mentat-hq/mentat/actions/runs/51582278963), [2](https://github.com/mentat-hq/mentat/actions/runs/51596168766)
and [3](https://github.com/mentat-hq/mentat/actions/runs/51612527084). The plans are in pull requests 1009, 1022 and 1034. All of it cost about $0.86.
