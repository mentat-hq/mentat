# Qwen4 35B-A3B is dropped, qwen3.8:27b-q3 stays the model for 16 GB cards

Date: 2026-12-24

**Decision:** Qwen4 35B-A3B (ISTA's GSQ-RCO IQ3_XXS, 3 bits) doesn't replace qwen3.8:27b-q3. mentat never had an entry for it, and its plans go.

**Why:** Every step ran on rented RTX 4060 Ti cards, with its rule written first. A run may take 30 minutes. Below: seed, end, minutes.

| step | result | cost |
| --- | --- | --- |
| [speed](https://github.com/mentat-hq/mentat/actions/runs/51630984845) | fits (13.9 GB, 4.8 GB of RAM), 70 tokens a second against 32 for qwen3.8:27b-q3 | $0.05 |
| first start, void | cards were lost. pr204 and pr250 had passed and don't count | about $0.36 |
| [six easy tasks](https://github.com/mentat-hq/mentat/actions/runs/51656675721) | none lost. pr204 pass 8, pr201 pass 2, pr326 pass 11, pr261 pass 7, pr206 fail 11, 43 pass 17, 44 pass 3, pr264 fail 10, 43 pass 13, 44 pass 8 | $0.36 |
| seven tasks no saved qwen3.8:27b-q3 run had solved ([1](https://github.com/mentat-hq/mentat/actions/runs/51663519053), [2](https://github.com/mentat-hq/mentat/actions/runs/51668816806)) | two new. pr250 pass 5, pr342 pass 9, pr332 fail 16, pr143 fail 12, pr146 timeout 30, pr210 fail 10, pr248 fail 18 | $0.45 |
| [repeat](https://github.com/mentat-hq/mentat/actions/runs/51677572064) | pr250 43 fail 12, 44 fail 9. pr342 43 pass 20 | $0.19 |
| [repeat, qwen3.8:27b-q3](https://github.com/mentat-hq/mentat/actions/runs/51683041227) | stopped before its first result | $0.06 |

With two new tasks it had to win both, each with at least 2 of 3 passes and two more than qwen3.8:27b-q3. The second fail lost pr250, so both
runs were stopped by hand. Their logs therefore say "none", and the drop follows from the rule. No seed named means 42. $1.47 in all.

**What it doesn't show:** A score against qwen3.8:27b-q3, or how Qwen4 does without mentat's reply limit. All 9 failed runs had 2 to 4 replies
cut off at 9,600 tokens. That may have caused the fails, but hard tasks may cause both. Our model had none in 16 saved runs.

**What would reopen it:** a new version of the model, or a fix for cut-off tool calls that is on main and passed its
[after-score](../self-hosting-benchmark.md) on qwen3.8:27b-q3. Then with a new plan and rule.

**Links:** the plans are in pull requests 1045, 1054, 1064, 1077, 1081 and 1085.

## What the test taught us

From the saved logs of Qwen4's 20 finished runs, and from the code. Fable reviewed it.

**mentat**
- A reply may have 9,600 tokens. 48 replies in 16 runs hit that, always inside a tool call: 110 of 231 minutes.
- mentat drops a cut call and says "Continue exactly where you stopped", but the model gets nothing back to continue from.
- After three such answers the run ends like a finished one. Seven runs ended as "done" with nothing changed.
- The 4 runs without a cut all passed, 7 of the 16 others did. What the cut calls held isn't logged, so looping, long calls and long thinking
  before a call can't be told apart.
- Smaller things: a plan was accepted with "1" as its only step (2 runs), and the merge guard stopped harmless scripts that only contained
  the text "gh pr merge" (3 times in pr146).

**Our testing**
- One pass makes a poor win: pr250 passed at seed 42 and then failed twice.
- 13 to 23 minutes went by from a card's start to its first task. At least 4 of the 9 cards after the restart ran nothing, two of them because
  the disk was too small, which showed only after setup.
- Setup also downloads qwen3.8:27b-q3 where a test doesn't use it.

**Worth changing, in this order**
1. Later: log what was cut, and end such a run as "not finished". A better note to the model waits, since our model shows no such failure.
2. Rentals: check the disk before setup, and skip downloads a test doesn't use. Goal: the first task within 10 minutes.
