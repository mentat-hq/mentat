# Flake ledger

Last 7 days, updated 2027-01-01 01:18 UTC: 1921 finished runs, 117 failed jobs, 23 flakes (a commit that failed and also passed).

Failed in the merge queue and passed on a second try. Each needs an issue and a repair within 48 hours (docs/merge-queue.md):

| Times | Test | Last run |
|---|---|---|
| 1 | `tests/test_holds.py::test_other_changes_end_nothing ` | [52336888394](https://github.com/mentat-hq/mentat/actions/runs/52336888394) |
| 1 | `tests/test_erg_jsl.py::test_no_script_hangs_or_crashes_it[long9] ` | [52911796808](https://github.com/mentat-hq/mentat/actions/runs/52911796808) |

**Bold** = flaked 3 or more times: worth an issue.

| Flakes | Job | Step | Kind | Last error | Last run |
|---|---|---|---|---|---|
| 2 | `draw 11/12 ` | `Shard result ` | test-fail | `FAIL editor-tab-restart (dark) ` | [52005374840](https://github.com/mentat-hq/mentat/actions/runs/52005374840) |
| 1 | `draw 4/12 ` | `Shard result ` | test-fail | `FAIL editor-tab-swap (light) ` | [51699594500](https://github.com/mentat-hq/mentat/actions/runs/51699594500) |
| 1 | `draw 12/12 ` | `Shard result ` | test-fail | `FAIL editor-tab-start (light) ` | [51701725103](https://github.com/mentat-hq/mentat/actions/runs/51701725103) |
| 1 | `overwrite 4 ` | `Run [ "1" != 1 ] ` | test-fail | `step 'Run [ "1" != 1 ]' failed ` | [51712719577](https://github.com/mentat-hq/mentat/actions/runs/51712719577) |
| 1 | `python-and-syntax ` | `Python tests ` | test-fail | `FAILED tests/test_auto_presets.py::test_the_check_grows_evenly_with_the_command - AssertionError: 0.03 s for 1,000 piece ` | [51824606532](https://github.com/mentat-hq/mentat/actions/runs/51824606532) |
| 1 | `draw 12/12 ` | `Shard result ` | test-fail | `FAIL editor-tab-restart (light) ` | [51851312487](https://github.com/mentat-hq/mentat/actions/runs/51851312487) |
| 1 | `python-and-syntax ` | `Python tests ` | test-fail | `FAILED tests/test_uicheck_browser.py::test_ctrl_c_leaves_no_browser[during a run] - AssertionError: ` | [51921982914](https://github.com/mentat-hq/mentat/actions/runs/51921982914) |
| 1 | `python-and-syntax ` | `Run astral-sh/setup-uv@​v7 ` | test-fail | `##[error]Failed to fetch version data: 503 Backend.max_conn reached ` | [51921982914](https://github.com/mentat-hq/mentat/actions/runs/51921982914) |
| 1 | `uicheck (3) ` | `UI self-test (uicheck shard 3/4) ` | test-fail | `FAIL loading-logo (dark) ` | [51934625393](https://github.com/mentat-hq/mentat/actions/runs/51934625393) |
| 1 | `python-and-syntax ` | `Python tests ` | test-fail | `FAILED tests/test_sietch.py::test_repositories_without_end_do_not_keep_mentat - assert ((217.880845297 - 217.880458423) ` | [51968942350](https://github.com/mentat-hq/mentat/actions/runs/51968942350) |
| 1 | `draw 8/12 ` | `Shard result ` | test-fail | `FAIL editor-tab-narrow (light) ` | [51984244114](https://github.com/mentat-hq/mentat/actions/runs/51984244114) |
| 1 | `uicheck (1) ` | `UI self-test (uicheck shard 1/4) ` | test-fail | `FAIL TypeError: Cannot read properties of null (reading 'innerText') ` | [52024037709](https://github.com/mentat-hq/mentat/actions/runs/52024037709) |
| 1 | `python-and-syntax ` | `Python tests ` | test-fail | `FAILED tests/test_sietch.py::test_what_kept_running_ends_when_it_changes_git - AssertionError: assert ('left running' in ` | [52058038954](https://github.com/mentat-hq/mentat/actions/runs/52058038954) |
| 1 | `uicheck (4) ` | `UI self-test (uicheck shard 4/4) ` | test-fail | `FAIL update-back (light) ` | [52208695337](https://github.com/mentat-hq/mentat/actions/runs/52208695337) |
| 1 | `python-and-syntax ` | `Python tests ` | test-fail | `FAILED tests/test_holds.py::test_what_starts_programs_does_not_stay - assert False ` | [52250660805](https://github.com/mentat-hq/mentat/actions/runs/52250660805) |
| 1 | `uicheck (4) ` | `UI self-test (uicheck shard 4/4) ` | test-fail | `FAIL work-turn (light) ` | [52367389246](https://github.com/mentat-hq/mentat/actions/runs/52367389246) |
| 1 | `uicheck (1) ` | `UI self-test (uicheck shard 1/4) ` | test-fail | `FAIL message-back-in-box (dark) ` | [52828117488](https://github.com/mentat-hq/mentat/actions/runs/52828117488) |
| 1 | `python-and-syntax (2/3) ` | `Python tests (part 2/3) ` | test-fail | `FAILED tests/test_bench_steps.py::test_a_run_is_recorded_and_replays_to_its_final_state - AssertionError: assert [('repl ` | [52828117488](https://github.com/mentat-hq/mentat/actions/runs/52828117488) |
| 1 | `python-and-syntax (1/3) ` | `Python tests (part 1/3) ` | test-fail | `FAILED tests/test_terminal.py::test_the_push_button_asks_and_sends_what_it_asked_about - AssertionError: assert 2 == (2 ` | [52898244229](https://github.com/mentat-hq/mentat/actions/runs/52898244229) |
| 1 | `python-and-syntax (3/3) ` | `Python tests (part 3/3) ` | test-fail | `FAILED tests/test_erg_jsl.py::test_no_script_hangs_or_crashes_it[long9] - assert (221.449935477 - 209.597253341) < 10 ` | [52909688746](https://github.com/mentat-hq/mentat/actions/runs/52909688746) |
| 1 | `python-and-syntax (2/3) ` | `Python tests (part 2/3) ` | test-fail | `FAILED tests/test_runcommits.py::test_a_case_only_rename_goes_back_and_comes_again_on_a_case_insensitive_disk - Assertio ` | [53012564517](https://github.com/mentat-hq/mentat/actions/runs/53012564517) |
| 1 | `uicheck (2) ` | `UI self-test (uicheck shard 2/4) ` | test-fail | `FAIL message-back-in-box (light) ` | [53065696654](https://github.com/mentat-hq/mentat/actions/runs/53065696654) |
