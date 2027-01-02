# Security: what mentat may do, and the code that decides it

For anyone who wants to check mentat's protection instead of believing it. It describes the code on `main`,
which can be ahead of the release you installed.

The checks are ordinary code, not a model, so text that the model reads can't talk them out of anything. They are a safety net,
not a guarantee. For data that must never leave, use a computer without internet.

Tests are named `file::test`, all under `tests/`. Run one with `uv run --group dev pytest -rs tests/FILE.py -k TEST`. A test
that says `skipped` proved nothing: the sandbox tests need a working `bwrap`.

## Where to start reading

A command that the model wants to run takes this way, in `run_command` in `workspace.py`:

1. **Does a secret or private data go out?** `secretscan.py` stops a commit or push, and in Hands-off `private.py` stops a search, an address or
   a post.
2. **Does it ask?** `runs_unasked` in `approvals.py` answers, from the mode, the allowed commands and the rules below.
3. **Where does it run?** Without a yes it runs in the sandbox, where there is one: `sandbox_argv` in `approvals.py` says what it may write,
   `view` in `sietch.py` what it can see. A plain `git push` or `gh` command to a trusted repository runs beside it (`signin.py`).
4. **After it:** `settle` in `sietch.py` turns off hooks and settings of git repositories that the command made or changed.

A command you approve on a card runs outside the sandbox, with your rights, that one time. One you chose "always allow" for runs in the
sandbox each later time. `docker`, `podman`, `kubectl`, `ssh` and other AI agents run outside it too, once you allowed them.

## The four modes

`modes.py` switches, `approvals.py` decides.

| Mode | Runs without asking | Tests |
|---|---|---|
| Ask | reading; it changes nothing | `test_agent::test_plan_mode_hides_and_blocks_write_tools` |
| Edit (the default) | the built-in list inside your project (`default_allow` in `agent.py`), and what you chose "always allow" for | `test_access::test_allowed_commands_ask_when_they_reach_outside`, `test_command_rules::test_a_rule_keeps_the_words_that_say_what_the_command_does` |
| Auto | the same, and edits of project files. The preset Aggressive runs most commands inside the project (`presets.py`) | `test_auto_presets::test_aggressive_keeps_its_guardrails`, `::test_aggressive_asks_before_another_ai_agent` |
| Hands-off | commands and edits inside the folders you pick | `test_hands_off::test_commands_inside_the_folders_run`, `::test_anything_reaching_outside_still_asks` |

- `npm test`, `pytest` and the like run whatever your project defines for them.
- Hands-off never takes your home folder or a whole system folder: `hands_off_folder_refusal` in `access.py`,
  `test_hands_off::test_home_and_system_folders_refused`.
- In Hands-off a card that nobody answers within 15 seconds is skipped and listed at the end: `skipped.py`,
  `test_skipped::test_every_card_waits_15_seconds`.
- In Hands-off another AI agent, such as `claude`, is rejected unless you allow that agent: `other_agents.py`,
  `test_skipped::test_another_ai_agent_is_rejected_at_once`, `::test_each_agent_has_its_own_choice`. One you
  allow runs outside the sandbox, sends what it reads to its own service and can start others itself.
- A calculation with `awk`, `bc` or a few lines of Python runs without asking in a stricter sandbox. It can read only your project and
  the system's programs, writes nothing and has no network: `is_calculation` and `_read_only_argv` in `approvals.py`,
  `test_hands_off::test_a_calculation_reaches_nothing_else`.
- A Python script that a `.mentat` file names runs in the same sandbox, with the files and tables it lists, mentat's set of packages and a folder that is thrown away.
  It needs your yes for each text of it, in a terminal or by a click on the page, which counts only for the text that it showed. A command that mentat runs can't give that yes: `src/mentat/erg/script.py`,
  `test_erg_script::test_it_is_closed_in_and_says_why_it_stopped`, `::test_the_terminal_asks_once_for_each_text`, `test_analysispage::test_a_script_runs_after_a_yes_to_the_text_that_was_shown`.

## What asks every time

No mode and no "always allow" skips these where mentat can see them in the command.

| Rule | Code | Test |
|---|---|---|
| A force push, and deleting a branch, repository or release on GitHub | `_PUSH_OVERWRITES`, `_GITHUB_DELETES` in `approvals.py`; inside the sandbox `guard/git` and `guard/gh` | `test_hands_off::test_a_push_that_overwrites_the_remote_always_asks`, `::test_a_hidden_force_push_asks` |
| A command that prints a saved password, such as `gh auth token` or `pass show` | `_SHOWS_PASSWORD` in `approvals.py` | `test_scope::test_printing_a_saved_password_asks_every_time` |
| A command or file tool that names a credentials file, such as an SSH key | `access.py`, `_opens_key` in `approvals.py` | `test_access::test_credentials_ask_every_time_even_after_yes`, `test_hands_off::test_credentials_ask_however_a_command_names_them`, `test_paths_held::test_a_wildcard_that_finds_a_key_asks` |
| Changing mentat's own settings or trusted sites | `_OWN_SETTINGS` in `approvals.py` | `test_settings::test_mentat_may_not_change_its_own_settings_unasked`, `test_sites::test_only_the_person_allows_it` |

Even after a yes, a command that mentat runs can't change those settings: `may_change` in `settings.py`,
`test_websettings::test_a_command_that_mentat_runs_changes_nothing`.

Outside Hands-off, more commands ask every time, such as `rm -r`, `git rebase` and `git reset --hard` (`_ALWAYS_ASK`). In Hands-off these run
without asking inside your folders.

Only Hands-off asks for the next two, and it offers no "always allow" for them.

| Rule | Code | Test |
|---|---|---|
| Deleting data in a database: `DROP`, `TRUNCATE`, a `DELETE` or `UPDATE` without `WHERE`, also in a SQL file or a pipe. Reading, adding and changing some rows doesn't ask, nor do sqlite and duckdb files | `databases.py` | `test_databases::test_it_asks`, `::test_reading_and_changing_rows_does_not` |
| `curl`, `wget` and similar tools that send data, except a plain `curl` to a trusted site. Such a site can be sent your project's files, but `.env` and key files still ask | `uploads.py`, `plaincurl.py` | `test_sites::test_a_command_may_send_to_a_trusted_site`, `::test_a_trusted_site_gets_the_projects_files_but_no_passwords` |

A script that connects to a database, sends data or reads a password by itself isn't seen by these rules. The sandbox limits what a script can
read and write, not where it sends.

## The sandbox

It uses `bwrap` from the `bubblewrap` package. Setup and update install it (`boxsetup.py`). `mentat sietch` says whether it is on.
Setup also runs a real command in it and stops where it doesn't hold: `gap` in `sietch.py`,
`test_boxsetup::test_setup_stops_where_sietch_does_not_protect`. `mentat doctor` repeats the test. The view that a command gets is
built in `sietch.py`; most of its tests are in `test_sietch.py`. `sietch-attack.yml` signs real tools in with made-up keys and lists
what a command gets hold of, each night, on changes to the sandbox and before each release. Its log has counts only, the names are in an encrypted artifact.

| A command nobody approved | Test in `test_sietch` |
|---|---|
| writes only in your project, the folders you picked, the project's own `~/.cache` and `~/.npm` (kept in `~/.cache/mentat/box`, gone 30 days after the last command; models, browsers and Poetry's environments that you have are read from yours), its own environment of Poetry's and mentat's own scratch folders | `test_a_write_outside_fails_as_before`, `test_downloads_stay_in_the_project`, `test_models_that_are_there_are_read_and_new_ones_stay_in_the_project`, `test_poetrys_environments_are_there_and_the_projects_own_can_change`, `test_sietch_inventory::test_nothing_unexpected_in_reach` |
| can't see your other projects and ordinary folders in your home folder, unless the command itself names one. Of its hidden files and folders it gets known tools and settings from a list (`_OPEN`) | `test_other_folders_and_private_files_are_not_there`, `test_only_known_tools_and_settings_are_there`, `test_words_open_only_what_they_name` |
| finds the home folders of other people on this computer empty | `test_paths_held::test_other_peoples_home_folders_open_empty` |
| in a made-up home folder signed in to many tools, reads none of the keys, also under names that no list knows | `test_sietch_inventory::test_nothing_unexpected_in_reach` |
| is kept away from the common browsers, mail and chat apps (`_PRIVATE` in `sietch.py`), mentat's own chats and settings, and Docker | `test_other_folders_and_private_files_are_not_there`, `test_docker_and_other_programs_are_out_of_reach`, `test_mentats_own_tools_can_be_read_not_changed` |
| can't see your other programs in its list of programs, or stop them. It can still connect to ones that listen on a port | `test_docker_and_other_programs_are_out_of_reach` |
| doesn't get the sign-ins of git, `gh` and SSH where these tools usually keep them | `test_no_sign_in_for_git_gh_and_ssh` |
| doesn't get those of the cloud tools, package registries and databases that mentat knows (`_ACCOUNTS`). Settings that say where packages come from stay, with the passwords and tokens that mentat finds in them taken out. When such a tool misses its sign-in, a card can offer to run that command with it | `test_no_sign_in_for_cloud_tools_registries_and_databases`, `test_where_packages_come_from_stays_without_the_sign_in`, `test_a_cloud_tool_gets_its_sign_in_after_a_yes` |
| gets no variable whose name or value looks like it holds a key, except the ones your project's `.envrc` sets | `test_no_variable_brings_a_sign_in`, `test_paths_held::test_a_key_is_known_by_its_value` |
| can't change git's hooks and settings, which could start a program outside later | `test_commands_cannot_change_what_git_starts`, `test_a_repository_that_a_command_makes_starts_nothing` |
| is noticed when it changes your `.envrc` or a script in your project that the `.envrc` names: direnv then asks you to allow it again. mentat looks after each command, and about five times a second while a program runs on. The limits are below | `test_a_changed_script_needs_a_new_yes`, `test_ways_to_write_it`, `test_the_old_text_comes_back`, `test_a_program_left_running` in `test_envrc.py` |
| has no rights over the sandbox itself, also when mentat runs as root | `test_a_command_has_no_rights_over_its_sandbox`, `test_sietch_inventory::test_nothing_unexpected_in_reach` |

**What a `.envrc` loads.** mentat goes by the names of files in its text, and in the shell scripts that those are, not by how they are
started (`envrc.py`). It doesn't see:

- a change that a running program takes back before mentat looks again
- what is loaded without a file's name, such as `use nix`, `make` or `npm run`, or under a name that is put together while it runs
- what a script in another language loads, or one of the system's own under `/usr` or `/etc`
- data such as `.json`, unless the line loads it, and the value of a variable that none of these scripts uses, unless mentat knows that
  shells or tools run it (`_USED`, such as `BASH_ENV`)
- a file without its folder in front in a script outside your project, unless `source` or a shell stands before it
- a `*` on a line that loads nothing, or with more than two folders of that kind
- anything past the first 500 files, or the first 200 KB or 5,000 names of one, and a change in a file over 5 MB that leaves its times

**Git beside the sandbox.** mentat itself runs a plain `git push`, `git fetch` or a `gh` command from a fixed list (`_GH`, which has
`pr merge` too) when every remote is a repository you trust. A script can't call this, and push hooks still run in the sandbox: `signin.py`,
`test_signin::test_only_to_remotes_that_the_person_trusts`, `::test_the_push_hook_runs_in_the_sandbox_and_can_stop_the_push`.

**A push typed in the page's terminal** opens the same question as the push button. The page server looks up commit, branch and address itself,
and asks once for each Enter that you type, never for a job in the background: `terminal.py` (`_typed_push`), `test_typedgit::test_only_a_push_that_was_just_typed_asks`.

**Git typed in the page's terminal.** For `git fetch` and `git pull` mentat downloads what is new with your sign-in, into an empty
repository of its own: only from a trusted site, and from the address that the open project's remote had before the shell started. No
setting, hook, submodule or filter of the project counts there. Taking the commits over and merging them happens in the sandbox. Any
program in the sandbox can ask for such a download, but choose nothing else: `typedgit.py`, `test_typedgit::test_nothing_that_is_planted_in_the_project_runs_outside`,
`::test_who_asks_chooses_only_from_what_there_is`.

**gh typed in the page's terminal.** mentat runs what only reads (`pr list`, `pr checks`, `run view` and their like) with your sign-in, for
the repository that the open project's remote had before the shell started, when it is a trusted site. gh runs in an empty folder of its own
with a `git` that only fails, so nothing in the project counts. **Any program in the terminal can ask for this too:** it can read this one
repository's pull requests, issues and logs, and send them on where the network is open. Another repository, also inside a search or a run's
number, and the sign-in itself are refused: `typedgh.py`, `test_typedgh::test_what_does_not`,
`::test_a_search_that_could_lead_out`, `::test_it_runs_outside_in_an_empty_folder`.

**What changes GitHub asks each time**, with a card: create, comment, merge, close, reopen, ready and edit, for pull requests and issues.
mentat takes the command apart and refuses an option that it can't show, a text that looks like it holds a key, and one that is too long to
look through. It then builds gh's command from what the card shows, and a merge names the commit that you saw. Signs that can't be seen are
shown as marks. One card for each Enter that you type, never for a job in the background. A script that you start yourself can raise one,
so read it: `ghcard.py`, `terminal.py` (`_typed_yes`), `test_ghcard::test_the_sentence_and_what_goes_out`, `::test_no_card_for_what_it_cannot_show`,
`::test_nothing_hides_in_a_text`, `::test_one_card_for_each_enter_and_only_for_the_one_who_typed`.

**Trusted sites.** Your project's git remotes are taken over once, the first time Hands-off starts there, for git and gh alone. Only you
add others, and only for 10 minutes after you allow it: `sites.py`, `test_sites::test_nothing_is_added_until_the_person_allows_it`, `::test_it_ends_by_itself`.

**Where there is no sandbox**, mentat checks a command's text and asks more often. If it stops working during a chat, commands ask:
`missing` and `stopped_working` in `sietch.py`, `test_sietch::test_without_a_sandbox_it_says_so_once_and_asks_only_when_it_broke`.

## Private data and secrets

| Rule | Code | Test |
|---|---|---|
| Values from a project's `.env` are masked in what the model reads, unless you turned that off for the project | `Access.mask` in `access.py` | `test_access::test_env_read_asks_once_per_project_and_values_are_masked` |
| A commit or push with what looks like a key or a long random password is stopped. The message names file and line, never the value | `secretscan.py` | `test_secretscan::test_the_push_does_not_run_and_the_value_is_not_repeated` |
| In Hands-off, a search, an address or a public post with a number or an email address from data read in this chat doesn't run, unless you trust the place. A gist is never trusted | `private.py` | `test_private::test_a_search_with_a_figure_does_not_run`, `::test_a_public_post_with_a_figure` |

The last rule finds exact figures, not rounded ones, and not what a script sends.

## The model and the page

| Rule | Code | Test |
|---|---|---|
| Model requests go only to this computer | `local_only` in `llm.py` | `test_agent::test_local_only_refuses_non_localhost` |
| The page answers only this computer and the tab that has the key, and refuses other accounts | `web.py` | `test_web::test_another_account_is_refused_with_the_key`, `::test_other_websites_get_403_on_every_route_even_with_the_key` |
| The page can ask mentat only for listed things, each rebuilt from the fields it may have | `_from_page` in `webhost.py` | `test_webhost::test_what_the_page_may_not_ask_never_reaches_the_agent` |
| A command in the sandbox can't use the page | `web.own_ports`, `sietch.py` | `test_webhost::test_a_sandboxed_command_cannot_ask_for_an_address` |
| mentat's edit tools never write a file of git itself. A hook in the project, or a file that git's settings include, asks in every mode | `sietch.py` (`gits_own`, `git_starts`) | `test_paths_held::test_file_tools_leave_git_folders_alone`, `::test_an_edit_of_what_git_runs_asks` |
| The page's editor saves only over an existing file of the project, never in `.git`, `.env`, credentials or mentat's own folders | `filesave.py` | `test_filesave::test_git_and_secrets_are_refused`, `::test_outside_is_refused_also_through_a_link` |
| A file dropped on the page goes only into the open project or a new one in `~/mentat-projects`, never over another file. Only data files and scripts get in, and a JMP script loses its passwords first | `webdrop.py` | `test_webdrop::test_what_does_something_by_itself_or_cannot_be_read_stays_out`, `::test_a_jmp_script_loses_its_password_before_it_is_on_the_disk` |
| mentat starts no MCP server | nothing to read: the code is gone | `test_no_mcp.py` |

SSH hosts have their own rules: [Working on other machines over SSH](ssh.md).

## What it doesn't do yet

- **Limit the network.** A command that runs can reach any site, and programs on this computer that listen on a port. `netgate.py`,
  `roomnet.py` and `outside.py` are the start of such a limit and are off.
- **Work on every Linux computer.** Ubuntu 24.04 outside WSL blocks `bwrap`: setup asks before it adds Ubuntu's own rule that
  allows it. On a kernel before Linux 6.12 setup can stop, and it says what to update. Some other systems don't let
  it start, and it needs Linux or WSL. Where only the package is missing, `mentat sietch on` installs it.
- **Judge what you approve.** A yes on a card runs that command with your rights.

Undo has limits. `/undo` puts back the files that mentat edited, not what a command did. `/rollback` also takes back what
commands changed or deleted in the project, but not outside it, and so does undoing a run
(`/undo run`), for the files you choose. In a folder without git, mentat keeps copies of the files for
that, for 5 days in `~/.local/share/mentat/undo`, which only you can read and Sietch hides. It leaves out `.git`, installed
packages (`node_modules`, `.venv`), files over 10 MB, home folders, very big projects and ghost chats, and says when something
can't be put back. Where reading the files takes too long, such as a big project on a Windows drive in WSL, it keeps no copies
for an hour: then only mentat's own edits go back, and only until you close mentat. What you save yourself while a command runs
counts as the command's. What a test writes that checks one of mentat's edits stays.

Found a way around any of this? [Report it privately](../SECURITY.md), please, not in an issue.
