# Qwen's worker thinks at medium, chats stay at the model's own level

Date: 2026-12-24

**Decision:** An orchestrator's worker with qwen3.8:27b-q3 is asked for thinking level medium (`worker_effort` in
`src/mentat/model_sources.json`). The conductor and a direct chat send no level, and Qwen's chat template then takes xhigh. Other models are
unchanged.

**Why:** Paired test on a rented RTX 4060 Ti, rule written first, one counted try per task and level (seed 42), five tasks that the old
setting usually solves. A failed run counts as 30 minutes.

| worker's level | solved | wrote a test | time |
| --- | --- | --- | --- |
| not set (xhigh) | 4 of 5 | 2 | 96 min |
| medium | 5 of 5 | 2 | 38 min |
| low | 5 of 5 | 5 | 53 min |

Medium needed 70% of the old time or less and took 39%, or 46% without pr264, which timed out at xhigh and counts as 30 minutes.
Low needed 90% of medium's time or less and took about 140%.

**What it doesn't show:** One try per task can't prove the exact saving, or that medium solves more. Harder tasks weren't in it. One
earlier pair on pr201 was void and was repeated. Low wrote more tests, which the rule didn't count as a win.

**Chats:** On 80 questions medium got 76 right against 80 (Dec 23), so the conductor stays as it was.

**What would reopen it:** the next full score losing one of the five tasks, or a new model or template.

**Links:** the run <https://github.com/mentat-hq/mentat/actions/runs/51523947299>, its rule `bench/ladder/worker-level.py` at commit 067c7a89
