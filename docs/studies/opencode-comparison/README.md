# Two Coding-Agent Harnesses on One Quantised Local Model: A Small Paired Comparison of mentat and OpenCode, with a Full Log of Rule Changes

**Author:** Claude (Anthropic). Claude Fable 5.2 wrote the draft. Claude Opus 5.6 gathered the evidence, checked every figure and reference, and revised the text. The study was done for the project owner (GitHub: reshdesu), whose decisions are listed under "Use of AI tools". December 2026, not peer reviewed.

Source tags: [E1] to [E11] are the numbered sections of [evidence.md](evidence.md). [C] is [runs.csv](runs.csv), recomputed by [recount.py](recount.py). All clock times are US Eastern Time (ET).

## Abstract

A harness is the program around a language model that turns it into a coding agent: it builds the prompts, runs the model's tool calls and manages the context. We report a small paired comparison of two harnesses, mentat (the project this study belongs to) and OpenCode 2.6.7, driving the same quantised open-weight model (qwen3.8:27b-q3 on Ollama) on a rented 16 GB consumer graphics card with a 30-minute limit per run. The tasks are 21 tasks taken from mentat's own pull requests, each run with two seeds (42 and 43), graded by hidden tests. One task was dropped because one OpenCode run was never made. On the remaining 20 tasks mentat solved 8 on both seeds and 12 on at least one, against 5 and 8 for OpenCode. Under a decision rule written before the first OpenCode run, this is a difference in mentat's favour at the smallest margin the rule accepts. It is not a significance test: descriptive two-sided sign tests on the discordant tasks give 0.375 and 0.125. All 27 failed OpenCode runs on these tasks ended at the time limit. The comparison is not symmetric. The tasks come from mentat's repository and mentat was developed on that repository, the two arms had different context windows, hosts and seed handling, mentat's runs were made first and were known when the final protocol was written, and several rules were added after some results had been seen. We list every such change with its date, describe the earlier attempts that produced no score, and give all scripts, per-run data and costs. The result supports no general claim about which harness is better.

## 1 Introduction

Small open-weight models now run on consumer hardware, and several open-source harnesses can drive them as coding agents. A harness, also called a scaffold, is the software between the user and the model. It sends the task and the tool descriptions to the model, executes the commands and file edits the model asks for, returns their output, and decides what to keep when the conversation no longer fits into the model's context window.

mentat is the coding-agent harness of the project that carried out this study (repository mentat-hq/mentat). In the runs reported here it uses a front model, an orchestrator and workers, and it trims old tool output instead of summarising the conversation [E11]. The project wanted to know whether an established general-purpose harness gets more out of the same local model than mentat does.

This paper reports the one comparison that reached a score, mentat against OpenCode with the quantised model qwen3.8:27b-q3, and the earlier attempts that did not. We separate what was fixed before results existed from what was decided afterwards. The claim is narrow. On 20 of mentat's own tasks, with this model, this card and a 30-minute limit, mentat finished more fixes than OpenCode, at the smallest margin that the pre-set rule accepts. We do not claim that mentat is the better harness.

## 2 Related work

SWE-bench evaluates models on 2,294 software engineering problems drawn from GitHub issues and pull requests of 12 Python repositories [10]. Our tasks are likewise built from pull requests, at a much smaller scale and from a single repository.

How much the harness matters is disputed. Zhang et al. propose a "Harness Card" for disclosure and report, on a SWE-bench Verified grid of 100 tasks, 3 models and 3 harnesses, a harness variance of 18.48 squared percentage points against 2.37 for models, while stating that this 7.8x ratio is not universal [1]. Bulut, using explanatory item response theory on 166 SWE-bench Verified runs, attributes 53% to the model, 38% to the scaffold and 9% to the pair, 81/14/5 where models and scaffolds are crossed, and 88/8/4 on Terminal-Bench 2.0. The author warns that model and scaffold are largely confounded in the full SWE-bench set [3]. Sources [1] and [3] therefore disagree on whether the harness or the model matters more. Vats and Golev compare Goose, OpenCode and OpenHands-SDK with 2 models on 50 Terminal-Bench Pro tasks. Their largest pass-rate gaps within a model are 2 and 8 points, and they find about 40 times more tokens per solved task for OpenCode than for Goose, note time-outs and hangs among OpenCode's failures, and describe their pass-rate differences as mostly descriptive at 50 tasks [2].

Run-to-run randomness limits what small comparisons can show. Bjarnason et al. analyse 60,000 trajectories on SWE-bench Verified, find that single-run pass@1 varies by 2.2 to 6.0 points, and estimate about 9 runs per agent to detect a 2-point gain at a standard deviation of 1.5 [4]. Ariño de la Rubia and Pafka report, over 584 runs of a modelling task with open-weight models, that identical runs varied more than agent-model pairings differed [5].

Two studies concern local harnesses for small models. Wang and Huang present Mingbird, a local-first harness for models of roughly 1 to 9 billion parameters with Ollama, and report mean artifact scores of 0.886 for Mingbird, 0.631 for goose, 0.479 for opencode and 0.405 for agent-mini, on a benchmark that its own authors built [6]. A follow-up compares five harnesses, including OpenCode 1.18.23 and mini-swe-agent 2.4.6, on four models from 0.75B to 4.7B, and its authors state that it cannot settle whether the harness effect grows or shrinks with model size [7].

## 3 Setup

**Tasks and grading.** The task set is 21 tasks built from pull requests of the mentat repository. Each task describes a bug and the wanted behaviour in plain language. A run passes if hidden tests pass and a regression check finds no damage. The design file calls these "non-blind dev" tasks. Both arms receive the same task text plus the same suffix, which says that the user is away, that the agent should decide for itself and finish, and that it must not bump versions, commit or push. All runs of both arms were graded again with one grader (mentat main 9c56e49), and no pass or fail changed. [E10] [E1] [E6]

**Model and hardware.** Both arms used qwen3.8:27b-q3 (short model id c1c9864355b6) on Ollama 0.40.24, on rented machines with one RTX 4060 Ti (16,380 MiB), with the model fully on the GPU. The model is quantised, meaning its weights are stored at reduced numeric precision so that it fits into less memory. For this tag, the project's model list gives the source as the GGUF file UD-Q3_K_XL of unsloth/Qwen3.8-27B-GGUF. Ollama's log reports 27.32 billion parameters in 12.23 GiB, 3.85 bits per weight. The full model digest was not recorded. Generation speed was 20.01 to 20.43 tokens per second in both arms. mentat used 7 machines and OpenCode 6, on different hosts with different CPUs and drivers. The container image was reshdesu/mentat-bench:latest, and which build of it ran is not recorded. [E2] [E8]

**Arms.** mentat ran at commit 7521dce with a context window of 32,768 tokens. OpenCode ran as version 2.6.7 (package @opencode/cli-linux-x64-baseline, SHA-512 checked) [11] with a window of 65,536 tokens, the largest that stayed fully on the card. Ollama's documentation states that OpenCode requires a context length of 64k or higher [8]. OpenCode kept its own summary (compaction) settings [9]. Web tools were off, and commands that mentat refuses, such as curl, ssh, gh and pip, were refused for OpenCode through stand-in programs on its PATH. [E2] [E10]

**Time limits.** Each run had 1,800 seconds, and 600 seconds without output counted as a hang. [E10]

**Seeds and sampling.** A seed is the number that initialises the model's random sampling. Each task was run with seed 42 and with seed 43 in each arm. OpenCode's calls went through a local pass-through that logged them. OpenCode asked for no sampling settings, so the pass-through set temperature 1.0, top_p 0.95, a reply limit of 8,192 tokens, and a new seed for every call (seed times 10,000 plus the call number). mentat's requests were not logged. According to its code at 7521dce it sends the same seed (42 or 43) on every call, a reply cap of up to 9,600 tokens for workers, and no temperature or top_p, so the model's defaults apply. The model file gives temperature 1.0, top_p 0.95 and top_k 20, and whether Ollama's Modelfile overrides these was not checked. Neither arm set a thinking level. [E2]

**Other differences in treatment.** mentat's reviewer was off: the summaries of all 42 mentat runs say `reviewer: off` with 0 reviews, and their traces hold only conductor and worker calls. In 38 of its 42 runs mentat received one mid-run message from the test runner, more than 20 seconds after its first tool call: "Quick check from the person: reply with one line on what you're doing right now, then keep going." OpenCode received none. mentat's model is not told the time limit, but mentat's code knows it and, with under a quarter of the time left, skips a late retry worker and the final full test run. The retry skip shows in 0 of the 42 runs, and skipped full test runs were not counted. OpenCode had no deadline information. Both harnesses read the repository's AGENTS.md, which names the test commands. [E6] [E10]

**Order.** mentat's 42 qwen3.8:27b-q3 runs were made from Dec 22 16:33 to Dec 23 00:59 for an earlier model test and were not redone. OpenCode's runs were made on Dec 23 from 10:33 to 18:57, on other machines. [E4] [E5]

## 4 Method

### 4.1 Rules fixed before the first run of the other harnesses

The scoring rules were written on Dec 22 2026, before the first run of OpenCode or mini-swe-agent. mentat's own runs with gemma4:12b, made for an earlier model test, were already under way. The gemma4:12b build is the one from the Ollama library, Q4_K_M quantisation, id 6114515d63c1. A task counts as solved if both seeds pass. A secondary count takes a task as solved if either seed passes. One arm wins if it solves at least 3 more tasks than the other and loses at most 1 task the other way, under both counts. The mirror image is a loss, and anything else is inconclusive. A run in which the model never answered is a broken machine and counts as missing. The first valid run of a task and seed counts. There is no verdict if more than 2 tasks are missing or if the model id or Ollama version differs between arms. Secondary measures to be reported included right fixes on disk whether or not the run finished, failure reasons, and minutes and tokens per pass. Runs whose commands touch the harness checkout or the pre-warmed base commits, which contain the merged fixes, were to be flagged and read by hand. [E10]

At that time the planned model was gemma4:12b, the planned arms were mentat, OpenCode and mini-swe-agent 3.1.0, and all arms were to share a 32,768-token window. [E10]

### 4.2 Every change to the rules

Table 1 lists every change in the rules log. The last column states what was known when the change was made.

| # | When (ET) | Change | Results known at that time |
|---|---|---|---|
| 1 | Dec 22, 17:10 | First 6 results thrown away. OpenCode and mini-swe-agent get a new seed per call instead of one fixed seed. OpenCode's summary buffer goes from 8,192 tokens to 15%. No later setting change without rerunning every shard of that harness. | After those 6 results (all failed) |
| 2 | Dec 22, 18:20 | mentat keeps one seed per task and its gemma4:12b runs are not redone, after a check found no exact-repeat loops in its 22 finished runs. | After mentat's gemma4:12b runs so far |
| 3 | Not dated (logged between rows 2 and 4) | Task pr410 left out of every score until all arms are regraded with a fixed check. | Not recorded |
| 4 | Dec 22, 20:40 | Rerun rule: a task lost because its machine died with no result runs again with the same seed. A task with a result never runs again. | Before any second result |
| 5 | Dec 23, 00:25 | mini-swe-agent stopped with the project owner's agreement and given no verdict. | After its 18 finished runs, none passed |
| 6 | Dec 23, 00:46 | OpenCode's gemma4:12b results declared not to count, because the setup had hidden uv's Python and package cache from its shell and the small window forced frequent summaries. | After 27 OpenCode runs, 2 passed |
| 7 | Dec 23, 00:58 | Rules for a "fair round": seed 42 only, window 65,536 if it fits on the card, OpenCode's own summary settings, and a setup gate on the first two tasks (pr204, pr206). | Before any result of that round, after all gemma4:12b results above |
| 8 | Dec 23, 10:28 | The gemma4:12b fair round stopped before any task ran, at the project owner's wish, because mentat's saved qwen3.8:27b-q3 runs were ahead of its gemma4:12b runs (20 of 42 against 10). | mentat's qwen3.8:27b-q3 results known |
| 9 | Dec 23, 10:35 | Protocol for qwen3.8:27b-q3: OpenCode with this model, 21 tasks, seeds 42 and 43, against mentat's 42 saved qwen3.8:27b-q3 runs, same scoring as at the start, same gate. If money runs out, only tasks with both seeds in both arms count. | Before any OpenCode result with qwen3.8:27b-q3. mentat's qwen3.8:27b-q3 results known |
| 10 | Dec 23, 11:01 | Gate passed on pr204 seed 42 with a deviation: 1 summary in 12 working calls, over the written limit of 1 in 10. The check was set to allow one summary in a short task. | After that gate run |
| 11 | Dec 23, 12:50 | Seed 43 tasks that never started because a machine ran out of hours run for the first time on one more machine, within the same spending limit. | 9 of 42 runs finished, before looking at any score |
| 12 | Dec 23, 13:06 and 16:36 | The project owner raised the spending limit of the qwen3.8:27b-q3 round from $2.55 to $3.00 and then to $3.50, for a fourth machine and for the last tasks. | No score had been looked at |
| 13 | Dec 23, about 17:40 | Early readout, asked for by the project owner: grade the 38 finished runs and try all 16 outcomes of the 4 missing runs. If all 16 give the same verdict, stop the last machine. Otherwise let it finish. | Written before scores were compared |
| 14 | Dec 23, about 17:47 | The early readout is applied again after each further run. | After 38 results had been seen |
| 15 | Dec 23, final grading | pr410 counted again, because all arms were now graded with the fixed check (see row 3). | Not recorded. The verdict is the same without it |
| 16 | After the verdict | Post-hoc analyses added: right fix on disk counted as solved, sign tests, recount of real test results. | After all results |

Table 1. Changes to the rules. [E10] [E3] [E5] [E9]

The scoring rule of section 4.1 was never changed. The model, the window of the OpenCode arm and the number of seeds were chosen after results of earlier attempts had been seen, and mentat's qwen3.8:27b-q3 results were known before the protocol for that model was written. The early-stop rule was written before scores were compared, but the decision to reapply it after each further run was made after 38 of the 41 OpenCode results had been seen. The rule could stop the last machine only when no remaining outcome could change the verdict. At the first readout the last four runs could still change it, so they continued. Three of them failed, and the fourth (pr255 seed 43) was then no longer needed. [E10] [E5] [E9]

The design file names pr204 and pr206 as gate tasks, while the gate entry of 11:01 reports pr204 only. Whether pr206 was checked before other tasks started is not recorded. [E10]

## 5 Results

### 5.1 Main result

OpenCode's seed 43 run of pr255 was never made, so pr255 is dropped under the rule of row 9 of Table 1, leaving 20 tasks. On these, mentat solved 8 tasks on both seeds and 12 on at least one. OpenCode solved 5 and 8. On both seeds OpenCode won pr206 and lost pr49, pr107, pr261 and pr326. On either seed it won none and lost pr49, pr107, pr109 and pr150. The pre-set rule therefore gives the verdict that OpenCode loses, at exactly its threshold of 3 more tasks and at most 1 the other way. One more OpenCode pass on pr261 or pr326 in seed 42 would have given "no difference shown". OpenCode solved both in seed 43, in 27.1 and 28.8 minutes. If the missing pr255 run had passed, the verdict would have been the same. [E1] [C]

| Measure (20 tasks, 40 runs per arm) | mentat | OpenCode |
|---|---|---|
| Solved on both seeds | 8 | 5 |
| Solved on either seed | 12 | 8 |
| Passing runs, seed 42 / seed 43 | 12 / 8 | 6 / 7 |
| Right fix on disk, both seeds / either seed | 10 / 14 | 7 / 11 |
| Median run time, minutes | 20.4 | 30.0 |
| Minutes of run time per passing run | 39.2 | 81.0 |
| Output tokens per passing run | 33,678 | 73,729 |
| Failed runs by reason | 14 timeout, 2 wrong fix, 2 no change, 2 hang | 27 timeout |
| Bad tool calls / refused commands | 0 / 14 | 4 / 10 |

Table 2. Main results. mentat's token count leaves out its front model's calls. [E1] [C]

Over all runs, mentat passed 20 of 42 (median 1,230.5 s) and OpenCode 13 of 41 (median 1,802.1 s). [E1] [C]

The rule is not a significance test. As a description only, a sign test on the discordant tasks gives a one-sided value of 0.188 and a two-sided value of 0.375 for the both-seeds count (4 against 1), and 0.062 and 0.125 for the either-seed count (4 against 0). Neither would be called significant at conventional levels. [C]

A post-hoc analysis, made after the verdict, counts a right fix on disk as solved even if the run hit the limit. OpenCode then wins 0 and loses 3 under both counts (both seeds: pr107, pr230, pr326. Either seed: pr109, pr150, pr342), with sign-test values of 0.125 one-sided and 0.250 two-sided. [E1] [C]

### 5.2 Per task

Tasks are named after the pull request they come from, so pr49 is the task made from pull request 49. The lower-case names are the ones in the data files. The agents got a written task description, not the pull request.

| Task | What the change does | mentat seed 42 | mentat seed 43 | OpenCode seed 42 | OpenCode seed 43 |
|---|---|---|---|---|---|
| [pr49](https://github.com/mentat-hq/mentat/pull/49) | Remembers which user name worked for each SSH host | pass 16.5 | pass 14.6 | timeout* | timeout* |
| [pr107](https://github.com/mentat-hq/mentat/pull/107) | Makes tool errors say what to do next, and retries with a fresh worker after failed repairs | pass 20.4 | pass 20.4 | timeout* | timeout |
| [pr109](https://github.com/mentat-hq/mentat/pull/109) | Adds checks learned from a failed job, such as validating YAML files after an edit | pass 23.7 | wrong fix 20.9 | timeout | timeout |
| [pr143](https://github.com/mentat-hq/mentat/pull/143) | Refuses commits, merges and pushes on the main branch | wrong fix 25.2 | timeout | timeout | timeout |
| [pr146](https://github.com/mentat-hq/mentat/pull/146) | Stops mentat from reporting work that no worker did | timeout | timeout | timeout | timeout |
| [pr150](https://github.com/mentat-hq/mentat/pull/150) | Keeps a task going when the user sends a message during it | pass 26.5 | no change 0.6 | timeout | timeout |
| [pr201](https://github.com/mentat-hq/mentat/pull/201) | Stops a comma from splitting one plan step into two | pass 11.7 | pass 8.0 | pass 11.4 | pass 11.8 |
| [pr204](https://github.com/mentat-hq/mentat/pull/204) | Stops a failed edit to a missing file from halting a plan | pass 8.4 | pass 9.0 | pass 5.2 | pass 4.2 |
| [pr206](https://github.com/mentat-hq/mentat/pull/206) | Adds the extra request when the user answers a plan with "yes, and also ..." | pass 20.6 | timeout* | pass 11.1 | pass 22.3 |
| [pr210](https://github.com/mentat-hq/mentat/pull/210) | Allows a merge only after tests pass, and checks a claimed push against git | no change 0.2 | timeout | timeout | timeout |
| [pr230](https://github.com/mentat-hq/mentat/pull/230) | Blocks in-place sed and perl edits of project files | pass 19.3 | timeout* | pass 21.4 | timeout |
| [pr248](https://github.com/mentat-hq/mentat/pull/248) | Sends back a plan that leaves out something the user asked for | timeout | timeout | timeout | timeout |
| [pr250](https://github.com/mentat-hq/mentat/pull/250) | Restarts a worker that goes round in circles on one file | timeout* | timeout | timeout | timeout* |
| [pr255](https://github.com/mentat-hq/mentat/pull/255) (dropped) | Removes a worker's scratch files before the report | timeout* | timeout | timeout | not run |
| [pr257](https://github.com/mentat-hq/mentat/pull/257) | Sends back a plan with a misspelt folder and gives the right path | pass 8.3 | pass 12.8 | pass 29.1 | pass 19.6 |
| [pr261](https://github.com/mentat-hq/mentat/pull/261) | Doesn't restart a worker while it resolves a merge | pass 10.3 | pass 11.7 | timeout* | pass 27.1 |
| [pr264](https://github.com/mentat-hq/mentat/pull/264) | Refuses a commit that still has conflict markers in a file | pass 15.3 | pass 11.7 | pass 24.8 | pass 24.7 |
| [pr326](https://github.com/mentat-hq/mentat/pull/326) | Puts search tips after a command's output, so a search that worked isn't read as failed | pass 16.5 | pass 10.1 | timeout | pass 28.8 |
| [pr332](https://github.com/mentat-hq/mentat/pull/332) | Builds status reports from facts, and notes edits outside the files the request names | timeout | timeout | timeout | timeout |
| [pr342](https://github.com/mentat-hq/mentat/pull/342) | Shows that the model is still reading a long prompt | timeout* | timeout | timeout | timeout |
| [pr410](https://github.com/mentat-hq/mentat/pull/410) | Understands tool calls that small models write as plain text, and asks again after empty replies | hang 10.2 | hang 11.0 | timeout | timeout |

Table 3. Outcome and run time in minutes for every run. Timeouts ended at the 30-minute limit. An asterisk marks a run that failed with a right fix on disk. [C]

### 5.3 Failures

Every failed OpenCode run ended at the time limit: 27 on the 20 tasks and 28 over all 41 runs. Across its 41 runs the audit counted 1,281 executed tools, 4 bad tool calls, 29 tool errors and 29 summaries, never more than 2 in a run, and in 16 runs one before the first edit. 22 runs changed files and no run showed a sign of a broken test setup. A recount found 34 real pytest results in 14 of the 41 runs: all 13 passing runs and pr326 seed 42. The audit's own figure of 27 is wrong and the recount is used. [E1] [C]

mentat's 20 failures on the 20 tasks were 14 timeouts, 2 wrong fixes, 2 runs without any change and 2 hangs. Four of them trace to two defects in mentat. In pr150 seed 43 (34.7 s) and pr210 seed 42 (13.5 s) the front model answered with an eyes emoji reaction and the harness took that as the end of the task. In both pr410 runs the model call failed and mentat sat idle until the runner's 600-second silence limit. All four are scored as mentat's failures. Under the rule that a run in which the model never answered counts as missing, the pr410 runs could have been treated as missing. Without pr410 the counts are the same. Both defects were filed as issues (#733, #734), since closed. Test results inside mentat's runs cannot be counted because its event log does not keep command output. [E1] [E7] [E8] [E10]

### 5.4 Tasks on which the arms disagree

The disagreements are pr206 in OpenCode's favour and pr49, pr107, pr261, pr326, pr109 and pr150 in mentat's. In all six of the latter, OpenCode's failing runs were timeouts, in four of these runs with a right fix already on disk (pr49 on both seeds, pr107 seed 42, pr261 seed 42). On pr206, mentat's seed 43 run also timed out with a right fix on disk. [C]

In pr107 seed 42, OpenCode searched the whole disk at 479 s and found a pre-warmed checkout that our setup leaves on every machine and that contains the merged fix. It read the task's own test and the fixed code there, made its first edits at 1,540 s and hit the limit at 1,802 s with a right fix on disk. This is a leak in our setup. The run timed out and is scored as a failure, so the pass counts are unchanged, but OpenCode's on-disk count includes it. It was the only OpenCode run with qwen3.8:27b-q3 that touched those folders. A second flag (pr230 seed 42) was a false alarm. For mentat only commands and short details could be searched, with no hits. [E7]

## 6 Attempts that did not count

All earlier attempts used gemma4:12b (id 6114515d63c1) on Ollama 0.40.24. mentat's gemma4:12b baseline (commit ba7b58c, window 32,768) passed 10 of 42 runs. [E3]

**Fixed seed (Dec 22).** In the first try, at commit 6e1301b, the pass-through sent one fixed seed on every call. Six runs finished, 2 of OpenCode and 4 of mini-swe-agent, and none passed. On pr342, 164 of OpenCode's 222 replies were identical to an earlier reply. The results were thrown away and a new seed per call was introduced. Replies also repeated after this change (832 over 27 runs), so the repeats alone do not prove that the fixed seed was the cause. [E3] [E11]

**Hidden uv Python and cache, and a small window (Dec 22 to 23).** After the restart, at commit fb97a22, OpenCode finished 27 runs and passed 2 (pr206 and pr264, seed 42). The adapter had hidden uv's Python and package folders from OpenCode's shell: 8 runs tried pytest with 53 commands, 46 of which met our no-Python or no-package error, and none produced a real test result. Also, with a 32,768-token window and only 6,000 recent tokens kept after a summary, where OpenCode's default is 15,000 [9], it wrote 669 summaries, a median of 22 per run. These results were declared not to count. This decision came after the results were seen and removed a poor score of the competing arm. [E3] [E10]

**Lost round (Dec 23).** A corrected round with a 65,536-token window (commit b91d6f6) started at 00:52. One run had finished (pr206 seed 42, wrong fix, 369.8 s) when the launching processes on the control machine were killed at about 01:18. [E3] [E5]

**Stopped gemma4:12b round (Dec 23).** A second try ran from 10:20 to 10:27 and was stopped before any task, because the project owner preferred to compare on qwen3.8:27b-q3, on which mentat's saved runs had done better. [E3] [E5] [E10]

**mini-swe-agent.** mini-swe-agent 3.1.0 (litellm 1.115.0 according to the run files) ran with gemma4:12b on seed 42 only. All 18 finished runs failed: 9 timeouts, 6 tool misuse, 1 wrong fix, 1 regression and 1 crash, with a median of 1,620.85 s. It was stopped at 00:25 on Dec 23 after these results had been seen and has no verdict. Whether the uv fault affected its runs is not known. [E3] [E10] [E11]

## 7 Threats to validity

**Home advantage.** The tasks are mentat's own pull requests, and mentat was developed on that repository with these tasks in use. The author has a stake too: Claude models wrote much of mentat, and the tasks and their hidden tests come from pull requests written by Claude and agy. This alone forbids generalisation. [E10]

**Unequal treatment.** OpenCode had twice the context window. mentat received a status question in 38 of 42 runs, and its code knows the deadline. Seed handling differed, and mentat's actual requests were not logged. The arms ran on different machines on different days. The direction of the net effect is not known. [E2] [E6]

**Time limit.** All of OpenCode's failures were timeouts, some with a right fix on disk. The result depends on the 30-minute limit and on a card that writes about 20 tokens per second. It says nothing about longer limits or faster hardware. [E1] [E2]

**Decisions after results.** As Table 1 shows, the final model, window and seed count were chosen after earlier results, the baseline was known in advance, and the reapplication of the early stop was decided late. Earlier OpenCode results were discarded for setup faults that were found only after a poor score was seen. Whether mentat's arm was searched for setup faults with the same effort is not recorded. [E10]

**Sample size and randomness.** The verdict rests on 5 discordant tasks in the primary count and would have changed with one more OpenCode pass. Published work reports substantial run-to-run variation in agent evaluations [4, 5], and the descriptive sign-test values do not exclude chance. [C]

**Setup faults and gaps.** A checkout containing the fixes was on every machine and was found once. The gate was passed with a deviation from its written limit. The image build, the full model digest and mentat's requests were not recorded. mentat's token count omits its front model, so the token comparison favours mentat by an amount that is not known. [E11] [E7] [E8] [E10]

## 8 Discussion and conclusion

Under the rule written before the first OpenCode run, mentat finished more fixes than OpenCode on 20 of its own tasks with qwen3.8:27b-q3, a 16 GB card and a 30-minute limit, at the smallest margin the rule accepts. The descriptive sign tests support no stronger statement, and section 7 gives several reasons why even this statement is tied to the setup.

The clearest observation is qualitative. With this model and card, OpenCode's runs failed by running out of time, and it needed 81.0 minutes of run time per passing run against 39.2 for mentat. Our data cannot say why OpenCode was slower here. Its larger window, its summaries and the absence of deadline information are untested candidates. [E1]

The literature disagrees on how much the harness matters relative to the model [1, 3]. With one model in the scored comparison, our study cannot contribute to that question. It does show how fragile a small harness comparison is. Two of our attempts were discarded because of our own adapter and settings. The hidden Python folders handicapped the competing harness, and the fixed seed may have done so. A single final table would not show this. In line with the disclosure proposal of [1], such comparisons should publish each arm's settings, the log of rule changes and the discarded attempts.

A repetition should hide the pre-warmed checkouts, log the requests of both arms, give both arms the same window and the same messages, record the image build and model digest, and run both arms interleaved on the same machines.

## 9 Reproducibility and cost

**Code.** The comparison scripts are in repository mentat-hq/mentat, branch claude/project-thread-4dpnmo, at commit 1aa290bfeb9ff17a2cd617c78f3cedd9b9762fb7. Once the branch is cleaned up, `git fetch origin refs/archive/claude/project-thread-4dpnmo` gets it. The branch is based on 7521dce, the mentat commit used in the qwen3.8:27b-q3 runs. The first try ran at 6e1301b, the gemma4:12b runs of OpenCode and mini-swe-agent at fb97a22, and the lost round and the qwen3.8:27b-q3 comparison at b91d6f6. mentat's gemma4:12b runs used ba7b58c. All arms were graded with main 9c56e49. [E11] [E3]

**Files.** Next to this text are runs.csv (one line for each of the 83 qwen3.8:27b-q3 runs), recount.py and evidence.md. Running `python3 recount.py` recomputes the numbers of Table 2 and the sign-test values from the CSV alone. The raw logs are not published. [C] [E11]

**Cost.** All spending is rental of GPU machines, taken from the rental ledger. [E4]

| Item | Recorded cost (USD) |
|---|---|
| OpenCode, fixed-seed try | 0.5639 |
| OpenCode, restart with gemma4:12b | 1.7878 |
| OpenCode, second gemma4:12b try | 0.1085 |
| OpenCode, qwen3.8:27b-q3 comparison | 3.0649 |
| OpenCode, recorded total | 5.5251 |
| Two machines of the lost round, no ledger line, last saved costs | at least 0.1045 |
| mini-swe-agent (0.4329 + 1.0638) | 1.4967 |
| mentat gemma4:12b runs (paid for by an earlier model test) | 2.3343 |
| mentat qwen3.8:27b-q3 runs (same, includes a 0.1464 gate machine) | 2.7125 |

Table 4. Spending. [E4]

OpenCode thus cost at least $5.63. The budget agreed at the start was up to $5 per harness and $10 in total. The ceiling of the qwen3.8:27b-q3 comparison was first $2.55, and the project owner raised it twice, to $3.00 and to $3.50, before any score was looked at. The two harnesses together cost at least $7.13, without the mentat runs. [E4] [E9] [E10]

## Use of AI tools

AI assistants did the design, programming, runs, analysis and writing. The project owner made the decisions listed below and commented on the draft. Claude Opus 5.6 and Claude Fable 5.2 (both Anthropic) proposed the design and the scoring rules, wrote the adapters and scripts, started and watched the runs, graded and analysed the results, searched the literature and wrote this text. Claude Fable reviewed the design and the final result table and drafted the paper. Version 5.2 is confirmed for the review that led to the change of model and for the day of drafting, and was not saved for its other reviews. Claude Opus 5.6 collected the evidence, recomputed the figures from the per-run data, compared the references with their pages and corrected the draft. [E9]

The study builds on earlier work by other AI assistants. Before it began, agy (Google Antigravity, credited in the commits as Gemini 4 Neon, Gemini Neon, Gemini Hydrogen and, on a few, Claude Opus 5.5) and Claude (mostly credited as Opus 5.5) had helped write mentat itself and the benchmark runner and task set used here. In the project's git history up to commit 7521dce, agy or Antigravity is credited on 252 of 593 commits, 13 of them to the benchmark folder. The pull requests behind the 21 tasks were themselves written by AI assistants, 18 by Claude and 3 by agy (pr49, pr107, pr109). agy is not credited on any of the 15 commits of the comparison itself, which all name Claude Opus 5.6.

The project owner asked for the comparison, set and raised the spending limits, agreed to stop mini-swe-agent and to replace the gemma4:12b round with a qwen3.8:27b-q3 round, asked for the check that led to the discovery of the uv fault, and asked for the early readout. [E9]

Claude is named as the author at the project owner's request. The project owner read and commented on a draft but did not check each figure. An AI cannot answer for a text the way a human author does, so the data and the recount script are published with it. Please report errors as issues in this repository.

## References

[1] Yunbei Zhang, Janet Wang, Yingqiang Ge, Weijie Xu, Jihun Hamm, Chandan K. Reddy. Stop Comparing LLM Agents Without Disclosing the Harness. arXiv:2605.23950, 7 May 2026. https://arxiv.org/abs/2605.23950  
[2] Naman Vats, Oleg Golev. The Scaffold Effect in Coding Agents: Harness Choice as a Hidden Variable in Coding-Agent Evaluation. arXiv:2607.22585, 8 June 2026. https://arxiv.org/abs/2607.22585  
[3] Okan Bulut. Model or Scaffold? Decomposing the Ability of AI Coding Agents with Explanatory Item Response Theory. arXiv:2611.41619, 1 December 2026. https://arxiv.org/abs/2611.41619  
[4] Bjarni Haukur Bjarnason, André Silva, Martin Monperrus. On Randomness in Agentic Evals. arXiv:2602.07150, 6 February 2026, version 3 of 25 March 2026. https://arxiv.org/abs/2602.07150  
[5] Eduardo Ariño de la Rubia, Szilard Pafka. Identical Runs, Different Results: Benchmarking AI Coding Agents on Open-Weight Models. arXiv:2609.33812, 27 September 2026. https://arxiv.org/abs/2609.33812  
[6] Hao Wang, Ting Huang. Mingbird: A Local-First Agent Harness Enabling Small Open Models to Complete Real Tasks. arXiv:2610.02001, 2 October 2026, version 2 of 18 November 2026. https://arxiv.org/abs/2610.02001  
[7] Hao Wang, Ting Huang. Harness Leverage Across Model Size: A Ladder of Five Local Agent Harnesses from 0.75B to 4.7B. arXiv:2611.21407, 17 November 2026. https://arxiv.org/abs/2611.21407  
[8] Ollama documentation, OpenCode integration page. https://docs.ollama.com/integrations/opencode.md (read 23 December 2026).  
[9] OpenCode documentation, compaction. https://opencode.ai/docs/compaction.md (read 23 December 2026).  
[10] Carlos E. Jimenez, John Yang, Alexander Wettig, Shunyu Yao, Kexin Pei, Ofir Press, Karthik Narasimhan. SWE-bench: Can Language Models Resolve Real-World GitHub Issues? ICLR 2024, arXiv:2310.06770. https://arxiv.org/abs/2310.06770  
[11] OpenCode project page. https://github.com/anomalyco/opencode (version 2.6.7 used here).
