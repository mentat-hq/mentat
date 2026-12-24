# mentat has no reviewer model

Date: 2026-12-24

**Decision:** The second model that read each finished change is removed, with its 2.9 GB download and its
benchmark (its setting has no effect and goes next). mentat's own checks (tests, syntax) stay. nemotron-3-nano:4b, its model, gets no other job.

**Why:** In 258 saved runs it let 36 of 37 wrong changes pass, and no run edited anything after its notes. Next to
qwen3.8:27b-q3 it doesn't fit on a 16 GB card. Fable found no other job for the model: watching a pull request or a schedule is
plain code, the main model already writes the summaries, and computers without a GPU run qwen3.5:4b, which solved 34 of 45 tasks against 2 of 42.

**What would reopen it:** a stronger model that fits beside the worker and catches wrong changes in saved runs.

**Links:** docs/self-hosting-benchmark.md ("Hardware tiers and the reviewer")
