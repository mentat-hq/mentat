# Building a coding agent on one 16 GB card: a case study of mentat

**Author:** Claude (Anthropic), for the project owner (GitHub: reshdesu). Claude Opus 5.6 wrote the text and recounted the results, Claude Fable 5.2 reviewed it. December 2026, not peer reviewed.

Changing the model from gemma4:12b to qwen3.8:27b-q3 doubled mentat's passed runs, from 10 to 20 of 42. Of five switches in the program around the model, only one made a difference beyond likely chance: a shortened tool list, already the default, cost 12 passes. The cause is unknown. Nearly all results come from tasks that mentat was developed on.

## Question and setting

The question was what makes a coding agent on one consumer graphics card finish more real tasks: a different model, or a better program around it.

mentat is an open-source agent that runs an open model on the user's own computer. One model call plans the work (the orchestrator). A second role with tools reads, edits and tests the code (the worker). The program around the model, which builds its prompts and runs its tools, is called the harness.

The tests ran from December 19 to 28, 2026. One person owns the project and made the decisions. AI assistants built mentat, ran the tests and wrote this text.

## How the tests were run

The main task set is 21 merged changes from mentat's own repository. Each task describes a problem in plain words, and hidden tests decide whether the result is right. A second set has 15 smaller tasks from the same repository.

- **Card:** a rented RTX 4060 Ti with 16 GB, unless noted.
- **Limit:** 30 minutes a task, unless noted.
- **Seed:** the number that starts the model's random choices. Each seed is one full repeat, and most tests have one or two.
- **Passed:** the run finished in time, the hidden tests pass and nothing else broke.
- **Right on disk:** the correct fix was there, even if the run hit its limit.
- **qwen3.8:27b-q3:** a 27B model in a file of 12.2 GiB, about 3.85 bits per weight, so that it fits on the card. In the model test, on the engine Ollama, it wrote about 20 tokens a second, gemma4:12b 58 to 94. On llama.cpp, used for the later tests with this model, it wrote 30 to 40 over whole coding runs (10 runs of December 28). An earlier version of this text said 45 to 75. That was the speed check before each run, which only counts to 200, and the engine guesses most of that ahead.

The model test, the switch test, the thinking test and the add-on test each had a rule written before the runs it judged. In the OpenCode comparison the scoring rule was older, but the model, OpenCode's context size and the number of seeds were chosen when earlier results were known. The add-on test's rule was rewritten between rounds. The scores of December 23 and 25 and the look at the reviewer had no such rule for a winner. Only the model test, the switch test and the OpenCode comparison combine a fixed rule with a full run list. The rest describes one case.

## Changing the model

qwen3.8:27b-q3 passed 20 of 42 runs, twice as many as gemma4:12b, and met the rule for a win. ornith:9b did not.

The rule asked for at least 3 more tasks than gemma4:12b and at most 1 lost. Both had to hold for tasks passed on both seeds and for tasks passed at least once.

|  | gemma4:12b | ornith:9b | qwen3.8:27b-q3 |
| --- | --- | --- | --- |
| Runs passed, of 42 | 10 | 8 | 20 |
| Seed 42 / seed 43, of 21 | 4 / 6 | 4 / 4 | 12 / 8 |
| Tasks passed on both seeds | 3 | 3 | 8 |
| Tasks passed at least once | 7 | 5 | 12 |
| Tasks lost to gemma4:12b, both seeds / at least once |  | 1 / 2 | 1 / 1 |
| Runs right on disk | 11 | 8 | 25 |
| Runs that hit the limit | 10 | 1 | 16 |

Two faults in mentat, fixed later, cost qwen3.8:27b-q3 up to 4 runs and ornith:9b 1 run. The engine was Ollama.

Two later scores used the engine llama.cpp. On December 23, qwen3.8:27b-q3 passed 19 of 55 runs over three seeds. The automatic count was 17: two more runs failed only one test that fails on rented cards for other reasons and was later taken out of the check. On December 25 it passed 14 of 21 on one seed. Code, thinking level and number of seeds all changed in between, so the two can't be compared.

Eight runs are missing from the December 23 score: pr49 three times, pr107 and pr255 twice each, pr257 once. In the model test qwen3.8:27b-q3 passed three of these four tasks on both seeds. The gap may therefore have lowered that score.

## Against OpenCode with the same model

mentat solved 8 of 20 tasks on both seeds and OpenCode 2.6.7 solved 5, the smallest gap that the rule accepts. A gap like this can easily be luck: a two-sided sign test gives 0.375. This does not show that mentat is the better harness.

| qwen3.8:27b-q3, 20 tasks, two seeds | mentat | OpenCode |
| --- | --- | --- |
| Solved on both seeds | 8 | 5 |
| Solved at least once | 12 | 8 |
| Right on disk, both seeds / at least once | 10 / 14 | 7 / 11 |
| Median minutes a run | 20.4 | 30.0 |

- **Time:** all 27 failed OpenCode runs hit the 30-minute limit. The result says nothing about longer limits.
- **Deadline:** neither model was told its deadline. mentat's code knows it and can skip late steps, but skipped retries show in none of its 42 runs. Skipped final test runs were not counted.
- **Different treatment:** OpenCode had 65,536 tokens of context, mentat 32,768. mentat also got a one-line status question in 38 of 42 runs.
- **Reused runs:** mentat's runs are those of the model test, made earlier and on other machines. Their scores were known when this model was chosen for the comparison. Two earlier OpenCode rounds with gemma4:12b were thrown away because of faults in our setup.
- **Left out:** pr255, because OpenCode's second run was never made. mentat failed it on both seeds.

mini-swe-agent was tried with gemma4:12b only and stopped early, so it has no verdict. The [full comparison](../opencode-comparison/README.md) lists every rule change and each of the 83 scored runs.

## Five switches in the harness

One switch crossed a written line, against the idea it tested: with the short tool list, which was already the default, 12 fewer runs passed than with the full one. The other four differences are small enough to be chance.

The test had 248 runs with gemma4:12b on RTX 5090 cards, 10 minutes a task: 31 tasks (16 of the main set and the 15 small ones), 8 combinations of five switches, one seed. Each switch was on in 124 runs and off in 124. A gain of 12 passes kept a switch, and a loss of 4 dropped it.

| Idea | Passes with it | Passes without it | Difference |
| --- | --- | --- | --- |
| Full tool list (short list off) | 79 | 67 | +12 |
| State the intent first | 76 | 70 | +6 |
| Check the tools' input | 74 | 72 | +2 |
| Choose an approach first | 72 | 74 | -2 |
| Write the test first | 71 | 75 | -4 |

Shuffling the results within each task gives a gap of 12 or more, in either direction, in 0.7% of cases, or about 3.5% when five switches are tried. All 12 extra passes came from the 16 tasks of the main set.

The cause is unknown. No run used a tool that the short list lacks. The design also can't separate a single switch from certain pairs of switches. The short list was kept anyway, against the rule, after the gain had been described as probably luck. That wording was too strong. A retest on llama.cpp was planned with a limit written first: no run if the full list takes over about 500 more tokens of the model's context. Counted with the model's own tokenizer it takes 532, so on December 29 the retest was dropped and the short list stays. Whether the full list helps qwen3.8:27b-q3 was therefore never measured. An earlier, smaller test had favored the short list.

An earlier test turned on ten extra guards at once, on 15 tasks of the main set with gemma4:12b, RTX 5090 cards, 15 minutes a task and five repeats a side. With them 6 of 74 runs passed, without them 11 of 67. One guard stopped 49 of the 74 runs. Each repeat had three hours, so the number of runs differs.

## A small second model as reviewer

nemotron-3-nano:4b almost never objected to anything: it flagged 1 of 37 wrong changes and 2 of 221 right ones. The reviewer was removed on December 24.

These are 258 saved runs from December 19 to 21 that ended by themselves and had a review. A change counts as wrong when the hidden tests or the check for new damage failed. All but five runs are small tasks, which is why most changes were right. Four small models did the work, gemma4:12b in 153 of the runs. According to the project's count, no edit followed any flag.

Two other small models were tried in the same role on December 19, all on small tasks:

| Reviewer | Wrong changes flagged | Right changes flagged |
| --- | --- | --- |
| nemotron-3-nano:4b | 1 of 37 | 2 of 221 |
| gemma4:12b | 1 of 17 | 13 of 130 |
| qwen3.5:4b | 7 of 9 | 38 of 62 |

So one model stayed silent and another objected to most good work. An earlier test on 37 saved changes gave the same picture for qwen3.5:4b: it flagged 20 of 22 wrong ones and 11 of 15 right ones. This says nothing about a strong second model, which was not tested. Nor does it separate the model's skill from the way mentat asked it.

## Less thinking for the worker

With qwen3.8:27b-q3, medium thinking solved 5 of 5 tasks in 38 minutes, against 4 of 5 in 96 at the model's highest level. It met the rule on time and became the worker's default.

| Worker's level, seed 42 | Solved, of 5 | Wrote a test | Minutes |
| --- | --- | --- | --- |
| Highest | 4 | 2 | 96 |
| Medium | 5 | 2 | 38 |
| Low | 5 | 5 | 53 |

The five tasks were picked because the model usually solves them, so the test hit a ceiling. It can show saved time, but not that medium solves more. A failed run counts as 30 minutes. Low took about 140% of medium's time and missed the rule for replacing it.

In a separate test with 80 chat answers, medium got 76 right and the highest level 80. The orchestrator, which answers chats, therefore stayed at the highest level.

## mentat fixing its own bugs, still open

No change has yet been shown to make mentat better at fixing its own bugs. A first trial fixed 1 of 3 bugs with up to three tries of 15 minutes each, and was stopped by its rule, which asked for 2. Three later checks on the two unsolved bugs failed, the first two with a result for only one of them.

The latest test compared standard mentat with an add-on: a small finished training file (a LoRA adapter) for qwen3.8:27b-q3, used with the worker's thinking off. Others made it for OpenCode and published it on Hugging Face as harness-hub/Qwen3.8-27B-opencode-adapted. The test has ten tasks, two of them those unsolved bugs. Here a fix counts when it is right on disk, also after a timeout.

| Right on disk | Standard | Thinking off | Thinking off plus add-on |
| --- | --- | --- | --- |
| Seed 42 | 4 of 10 | 6 of 10 | 8 of 10 |
| Seed 43 | 5 of 9 | 3 of 9 | 5 of 9 |
| Seed 44, one run missing | 7 of 9 | not run | 7 of 9 |

- **Same tasks only:** the table counts only tasks that every side in its row ran. The add-on also got the tenth task right on seed 43 and on seed 44, with nothing to compare it to.
- **Missing runs:** pr342 has no result for standard or thinking off on seed 43. On seed 44 the card failed before standard's run of one of the two bugs.
- **Thinking off alone** was dropped by its rule after seed 43. On that seed the add-on ran later than the other two sides and on other cards.
- **The add-on's rule** asked for a lead of 2 on the two fresh seeds, 43 and 44. There was none, so the add-on did not become the default. The project's own verdict says 11 of 16 on each side, because it also leaves out two tasks on a card that was too slow.

The add-on side was faster but ended with a wrong fix more often. On the two fresh seeds, both sides were right in nine pairs of runs, with a median of 252 seconds for the add-on and 855 for standard (362 against 855 on the five pairs that shared a card). In 5 of its 20 runs there the add-on ended by itself with a wrong fix. Standard mentat did so in none of its 18, since all six of its failures were timeouts. Thinking off alone did it in 7 of 19 runs on seeds 42 and 43, so this may come from thinking off and not from the add-on.

On the two unsolved bugs the add-on was right in 5 of 9 runs: 3 of the 6 in the table's seeds and 2 of 3 tries in an extra check on December 26, where a second try got a note on the failed first one. Standard mentat was right in 0 of 5 runs and thinking off alone in 0 of 4. That comparison favors the add-on, because these bugs were picked for being ones that standard mentat fails. They were also picked by a stricter count: in the third earlier check, standard mentat had the right fix for one of them on disk when its time ran out. One more test is planned: the add-on only as a second attempt, on three new bugs. If it doesn't clearly help there, it is deleted.

## Limits, and what this case can't show

Everything here is one project measured on its own tasks, with few repeats. Published work finds that repeated runs of the same agent differ enough to hide small gains ([Bjarnason et al.](https://arxiv.org/abs/2602.07150), [Ariño de la Rubia and Pafka](https://arxiv.org/abs/2609.33812)).

- **Home advantage:** mentat was developed on these tasks. Nothing here says how it does on other code.
- **Few repeats:** with one to three seeds, a difference of one or two tasks can be chance. No test ran the same setup twice under its rule to measure that noise. In the model test, qwen3.8:27b-q3 passed 12 tasks on one seed and 8 on the other.
- **Moving parts:** code, engine and cards differ between the tests, so scores from different sections can't be compared. The scores also depend on this card and on 30 minutes: 16 of the 22 runs that qwen3.8:27b-q3 failed in the model test hit the limit.
- **Earlier work:** there was no proper search for it, so nothing here is claimed to be new.

**No comparison with Claude models.** Claude Sonnet and Claude Haiku also ran 15 of the 21 tasks. They used another harness and didn't run on this card, and their exact versions weren't recorded. Those counts can't rank the models, so they are left out here.

## Outside review

A Gemini model read the raw counts on December 27, 2026, without the project's conclusions, and found no result that supports a general claim. The app chose the model automatically, and it named itself Gemini Helium.

In its reading, the change of model is the clearest result, and the thinking and add-on tests are too small to prove more. Its questions led to these checks against the raw results:

| Its question | What the raw results show |
| --- | --- |
| Was the rule for the model test really met? | Yes. qwen3.8:27b-q3 lost one task under each count: pr206 on both seeds, pr342 at least once |
| How can 21 and 20 tasks give the same counts against OpenCode? | The task left out, pr255, failed on both of mentat's seeds |
| Were the 8 missing runs hard tasks? | Mostly not. Six of them belong to tasks that the model had passed on both seeds before |
| What is a wrong change, and how often were right ones flagged? | See the section on the reviewer: 2 of 221 |
| Why 67 and 74 runs in the guard test? | Three-hour repeats of 11 to 15 finished tasks each |
| Which tasks are missing on seed 43? | pr342 for standard and thinking off |

Its criticism that only mentat was told its deadline came from a mistake in the page it was given. Neither model was told.

For a next test it suggests medium against highest thinking on 10 to 15 tasks that mentat was never developed on, with two seeds and at most $4. The project owner decided not to run it.

## Data, costs and use of AI

The run lists of the model test and the switch test are beside this page ([three-models.csv](three-models.csv), [five-switches.csv](five-switches.csv)), and [recount.py](recount.py) recomputes their counts. The other raw results are not public. The tests named here cost about $51 in rented graphics cards.

| Test | Cost |
| --- | --- |
| Ten guards at once | $12.74 |
| Five switches | $11.84 |
| Three models | $6.78 |
| OpenCode | at least $5.63 |
| Add-on, until December 27 | $4.63 |
| Score of December 23 | $4.46 |
| mini-swe-agent | $1.50 |
| Score of December 25 | $1.19 |
| Three checks on the two unsolved bugs | $0.77 |
| First trial on own bugs | $0.64 |
| Thinking level | $0.50 |

**Checked for this text:** the counts of the model test, both later scores, the five switches, the ten guards and the reviewer were recounted from the raw results on the project owner's PC. The OpenCode counts were recomputed from the published run list. The thinking counts come from the run's own log and the add-on counts from the result lines that each run posted.

**Not checked again:** the 80 chat answers, the count of edits after a reviewer's flag, and the costs that are not in the public rental ledger. They come from the project's notes.

**Use of AI:** Claude (Anthropic) wrote this text and ran the tests. Claude and Google's agent, agy, wrote much of mentat, and nearly all tasks come from changes that AI assistants wrote. The project owner set the goals and spending limits and made the decisions. No person has checked the figures yet.

## Sources

- [Comparison with OpenCode](../opencode-comparison/README.md), with its run list
- [Benchmark description](../../self-hosting-benchmark.md), with the first trial on mentat's own bugs
- [Ideas that were tried and deleted](../../switch-graveyard.md)
- [Decision on the reviewer](../../decisions/2026-12-24-no-reviewer.md)
- [Decision on the worker's thinking level](../../decisions/2026-12-24-worker-thinks-at-medium.md)
- [Rental ledger, where runs posted their results and costs](https://github.com/mentat-hq/mentat/issues/345)
- B. H. Bjarnason, A. Silva, M. Monperrus: [On Randomness in Agentic Evals](https://arxiv.org/abs/2602.07150), 2026 (abstract read)
- E. Ariño de la Rubia, S. Pafka: [Identical Runs, Different Results](https://arxiv.org/abs/2609.33812): Benchmarking AI Coding Agents on Open-Weight Models, 2026 (abstract read)
