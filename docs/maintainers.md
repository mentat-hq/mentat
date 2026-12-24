# Work on mentat: set up your machine

Start here to change mentat, on a new machine or as a new maintainer. You need Linux (WSL counts; macOS is untested) and
git. You don't need a GPU: the tests use a stand-in for the model.

## 1. Get the code

```bash
git clone https://github.com/mentat-hq/mentat.git && cd mentat
```

No write access? Fork it on GitHub and clone your fork instead.

## 2. Check your tools

```bash
python3 scripts/maintainer_check.py
```

It installs nothing and changes no setting. For each missing tool it prints the command that fixes it. Fix what is under
**Every push**, then run it again until it says "Ready to push". The other groups can wait until you need them.

It can't run at all? Install Python first: `sudo apt install python3`.

## 3. Prove it works

```bash
bash scripts/prepush.sh
```

This is the check that runs before every push. It ends with `prepush: ok`, after about 2 minutes and a few downloads the
first time. A failure on fresh code is ours, not yours: please open an issue with the last lines.

## 4. Send a change

1. Start a branch: `git switch -c yourname/topic origin/main`.
2. Commit. The first commit downloads gitleaks, which looks for secrets. Then `git push -u origin HEAD` runs step 3's check
   by itself. Never skip the hooks with `--no-verify`.
3. Open a pull request that is ready, not a draft, and says `Closes #N`, or `Refs #N` with a `Left on #N: ...` line.
4. With write access, arm auto-merge at once: `gh pr merge N --auto --squash`. A robot closes a pull request after 15
   minutes if it is a draft, not armed, in conflict or failing. The label `needs-review` prevents that.

Aim for under 400 changed lines and 15 files. [CONTRIBUTING.md](../CONTRIBUTING.md) says why.

## When you need more

| You want to | Read | Extra setup |
|---|---|---|
| Change the panel | [testing.md](testing.md), [real-vscode-testing.md](real-vscode-testing.md), [mockups.md](mockups.md) | the check's **UI changes** group |
| Work with AI agents | [AGENTS.md](../AGENTS.md), [HANDOFF.md](../HANDOFF.md), [CLAUDE.md](../CLAUDE.md) | Claude Code reads these and `.claude/agents/` by itself |
| Run mentat with a real model | [install.md](install.md) | a GPU with 12 GB or more is best |
| Measure mentat on a rented GPU | [rental-evals.md](rental-evals.md#without-odin) | write access; the owner approves each run, so you need no Vast or storage keys |
| Know the rules for issues | [issue-triage.md](issue-triage.md#filing) | `gh auth login` |

"odin" in these pages is the first maintainer's own PC. Nothing in steps 1 to 4 needs it.

## Running your own fork

Steps 1 to 3 work as they are. To run the whole project under your name you also need:

- **GitHub settings:** the required checks and merge queue in [merge-queue.md](merge-queue.md), and the `evals` environment in
  [rental-evals.md](rental-evals.md#without-odin).
- **Your own accounts** for rented GPUs and result storage. No key is shared between forks.
- **Names written in the code:** `OWNER` in `scripts/pr_size.py`, `OWNER` and `REPO` in `bench/remote/evals.py`, `REPO_URL` in
  `bench/remote/vast.py`, `REPO` in `scripts/dev/triage.py` and `src/mentat/devchannel.py`, and the install links in `install.sh`,
  `install.ps1`, `src/mentat/cli.py`, `src/mentat/demo.py` and `src/mentat/windows.py`.

The check in step 2 doesn't look at any of these yet.
