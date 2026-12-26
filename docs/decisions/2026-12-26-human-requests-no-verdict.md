# Bugs in a person's own words are harder for mentat, but the test ended without a verdict

Date: 2026-12-26

**Decision:** Nothing in mentat changes for vague requests, and the two test plans are deleted. The five cases stay
(`bench/selfhost/human_tasks.json`, `human.py` and the checks in `human/`).

**Why:** Five bugs from an open source project that people had reported to an agent in their own words, each also described precisely (the
place, and what should happen). qwen3.8:27b-q3, mentat 32ed16e2, rented 16 GB cards, 30 minutes a run, rule written first.

| case | described precisely | in the person's own words |
| --- | --- | --- |
| hq-70c88c | fixed in 3.5 min | fixed in 5.5 min |
| hq-726de6 | 10 min | 26 min |
| hq-b3d2dd | 2.9 min | 30 min |
| hq-cd4662 | 22 and 16 min (both void) | out of time three times (two void) |
| hq-33e050 | 2.4 and 2.6 min (second void) | out of time twice (one void), once done after 17 min with a wrong fix |

A run is void when the card's speed changed by more than 15% inside a pair. The three cards that the rule allowed were used up: one went
offline, one stopped on uneven speed, and the last one on a fault in the plan (after a void run it asked for a seed that was done).

The logs of the six runs without a fix were read by hand. The time went into thinking and reading the same parts again, not into tools or
tests. For hq-cd4662 the model named the right place within about 75 seconds, then dropped it, because comments and tests there call the
behaviour intended. For hq-33e050 it settled on another slowness that is real.

**What was considered:** A push after minutes of reading without an edit. The push to a first edit (`src/mentat/editpush.py`, merged the same
day) covers most of that. An earlier edit wouldn't have helped hq-33e050, where the model believed in the wrong cause.

**What it doesn't show:** How often mentat fixes such bugs: these fixes are public, so only the gap between the two columns says something. Whether the push to a first edit helps here: these runs were made without it.
Folder names in the test held the word "bench", and three runs spent thinking on what a benchmark would want.

**What would reopen it:** a change that is meant to help with vague requests. It has to fix hq-cd4662 or hq-33e050 in the person's own words.

**Links:** runs [1](https://github.com/mentat-hq/mentat/actions/runs/51845895930), [2](https://github.com/mentat-hq/mentat/actions/runs/51877146298)
and [3](https://github.com/mentat-hq/mentat/actions/runs/51895068998), proof of the checks
[here](https://github.com/mentat-hq/mentat/actions/runs/51668649046). The plan as the last card ran it is `bench/ladder/human-requests.py` in commit 253a6ef9. All of it cost $0.76.
