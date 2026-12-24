# Work on mentat: set up your machine

Start here to change mentat, on a new machine or as a new maintainer. You need Linux; WSL counts, macOS is untested.
The commands are for Ubuntu and Debian. You don't need a GPU: the tests use a stand-in for the model.

## 1. Get the code

```bash
sudo apt update && sudo apt install git python3 curl
git clone https://github.com/mentat-hq/mentat.git && cd mentat
```

No write access? Fork it on GitHub and clone your fork instead.

## 2. Check your tools

```bash
python3 scripts/maintainer_check.py
```

It installs nothing and changes no setting. For each missing tool it prints the command that fixes it. Fix what is under
**Every push**, then run it again until it says "Ready to push". The other groups can wait until you need them.

## 3. Prove it works

```bash
bash scripts/prepush.sh
```

This is the check that runs before every push. It ends with `prepush: ok`, after 1 to 3 minutes and a few downloads the
first time. If tests fail, run the command in its last line: the output names the reason, such as a missing library to
install. If it names nothing you can fix, the fault is ours: please open an issue with that output.

## 4. Send a change

For this you also need the check's **Pull requests** group.

1. Start a branch: `git switch -c yourname/topic origin/main`.
2. Commit. The first commit downloads gitleaks, which looks for secrets; GitHub also refuses a push with a known kind of key. Then `git push -u origin HEAD` runs step 3's check
   by itself. Never skip the hooks with `--no-verify`.
3. Open a pull request that is ready, not a draft, and says `Closes #N`, or `Refs #N` with a `Left on #N: ...` line.
4. With write access, arm auto-merge at once: `gh pr merge N --auto --squash`. A robot closes a pull request after 15
   minutes if it is a draft, not armed, in conflict or failing. The label `needs-review` prevents that.
5. Without write access you can do neither. Say on the issue that your pull request is coming, so a maintainer adds the label
   or arms it. If the robot was faster, nothing is lost: a maintainer can reopen it.

Aim for under 400 changed lines and 15 files. [CONTRIBUTING.md](../CONTRIBUTING.md) says why.

## When you need more

| You want to | Read | Extra setup |
|---|---|---|
| Change the panel | [testing.md](testing.md), [real-vscode-testing.md](real-vscode-testing.md), [mockups.md](mockups.md) | the check's **UI changes** group |
| Work with AI agents | [AGENTS.md](../AGENTS.md), [HANDOFF.md](../HANDOFF.md), [CLAUDE.md](../CLAUDE.md) | Claude Code reads these and `.claude/agents/` by itself |
| Run mentat with a real model | [install.md](install.md) | a GPU with 12 GB or more is best |
| Measure mentat on a rented GPU | [rental-evals.md](rental-evals.md#without-odin) | write access; the owner approves each run, so starting one needs no Vast or storage keys. Reading the full result needs the owner's key |
| Know the rules for issues | [issue-triage.md](issue-triage.md#filing) | `gh auth login` |

"odin" in these pages is the first maintainer's own PC. Nothing in steps 1 to 4 needs it.

## Running your own fork

Steps 1 to 3 work as they are. To run the whole project under your name you also need:

- **GitHub settings:** secret scanning with push protection, the required checks and merge queue in
  [merge-queue.md](merge-queue.md), and the `evals` environment in
  [rental-evals.md](rental-evals.md#without-odin).
- **Your own accounts** for rented GPUs and result storage. No key is shared between forks.
- **Names written in the code:** `OWNER` in `scripts/pr_size.py`, `OWNER` and `REPO` in `bench/remote/evals.py`, `REPO_URL` and
  `post_spend` in `bench/remote/vast.py` (else your rentals are posted on our issue), `REPO` in `scripts/dev/triage.py` and `src/mentat/devchannel.py`, and the install links in `install.sh`,
  `install.ps1`, `src/mentat/cli.py`, `src/mentat/demo.py` and `src/mentat/windows.py`. Find the rest with
  `git grep -n -i -e mentat-hq -e reshdesu`.

The check in step 2 doesn't look at any of these yet.
