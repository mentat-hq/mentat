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
| Measure mentat on a rented GPU | [rental-evals.md](rental-evals.md#from-github) | write access; the owner approves each run, so starting one needs no Vast or storage keys. Reading the full result needs the owner's key |
| Know the rules for issues | [issue-triage.md](issue-triage.md#filing) | `gh auth login` |

Nothing in steps 1 to 4 needs a graphics card.

## If this machine is lost

The code, the issues and the releases are on GitHub. Everything below is only on the machine.

### Copy now, while it works

| What | Where | How |
|---|---|---|
| Settings, approved commands, your rules, SSH host rules and trusted host keys | `~/.config/mentat` | the command below. Keys are in it too, so the copy is encrypted |
| Chats and run records | `~/.local/share/mentat` | the command below. It skips the models and the model server, which setup downloads again |
| VS Code's settings, and the names of your SSH hosts | `~/.config/Code/User/settings.json`, `~/.ssh/config` | the command below. It leaves out your SSH keys, and pinned or hidden starters |
| Branches not on GitHub | your clone | `git log --branches --not --remotes=origin --simplify-by-decoration --format='%h %D'` lists them. Push them, or `git bundle create unpushed.bundle --branches --not --remotes=origin`. Merged branches can show up too |
| Work not committed | every worktree | `git worktree list`, then `git status` in each, and `git stash list`. No command here copies these: commit them first |
| Benchmark results | `~/.cache/mentat-bench` | `scripts/bench_backup.sh --to PLACE` ([how](self-hosting-benchmark.md)). Results of rented GPUs are already in the bucket. Anything else under `~/.cache/mentat` is not copied: keep files you need somewhere else |
| Claude Code's notes about the project | `~/.claude/projects` | copy the folder if you use it |

```bash
tar -C ~ --ignore-failed-read --exclude=.local/share/mentat/{models,engine,dev} -cz .config/mentat .local/share/mentat .config/Code/User/settings.json .ssh/config | gpg -c -o mentat-copy.tar.gz.gpg
```

It asks for a new password. Keep the file on another machine or disk, and the password in a password manager.

**Two keys can't be made again.** Without them the encrypted results stay locked, so put both in a password manager today:
`~/.config/mentat/bench-backup.key` (the copy of the benchmark results) and `~/.config/mentat/bench-store.key` (results of rented GPUs).

### Set up the new one

1. **mentat:** [install it](../README.md#try-it). Then close VS Code, unpack your copy with
   `gpg -d mentat-copy.tar.gz.gpg | tar -C ~ -xz`, and run `mentat doctor`. This replaces VS Code's settings and `~/.ssh/config` on the new machine.
   A chat belongs to its project's folder, so put your projects at the same paths.
2. **Working on mentat:** steps 1 to 3 at the top of this page, then `git config mentat.realCheck true` if pushes should run the real VS Code check. For your branches: `git fetch unpushed.bundle 'refs/heads/*:refs/heads/saved/*'`.
   They come back with `saved/` in front of their names.
3. **The phone page:** [phone.md](phone.md). The address changes if the machine's name does.
4. **Taking turns on the GPU**, if several tools share it: `scripts/gpu-wait.sh --install` ([gpu-queue.md](gpu-queue.md)).
5. **Benchmark results:** the two keys come back with step 1, or from your password manager. Then `restic -r PLACE -p ~/.config/mentat/bench-backup.key restore latest --target DIR` and
   move the results to `~/.cache/mentat-bench`. For a rented run: `scripts/bench_store.sh list`, then `get NAME`.
6. **Optional timers, after steps 4 and 5:** `scripts/dev/install-triage-timer.sh` ([issue-triage.md](issue-triage.md)) and `scripts/bench_backup.sh --daily`.

### Sign in again, or make a new key

| For | What to do |
|---|---|
| GitHub | `gh auth login` |
| Claude Code, or another agent you use | start it and sign in |
| Tailscale, for the phone page | sign in with the same account as the phone |
| SSH hosts | a new key with `ssh-keygen`, added on each host |
| Rented GPUs from your own machine | a new Vast key with `vastai set api-key`. The SSH key for the rented cards is made by itself |
| The storage buckets | new access keys from the provider, in `bench-store.env` and `bench-backup.env` under `~/.config/mentat` |

The secrets of GitHub's own workflows stay on GitHub. If the machine was stolen, not broken, also remove it from Tailscale and
revoke its old keys and sign-ins at each service.

## Running your own fork

Steps 1 to 3 work as they are. To run the whole project under your name you also need:

- **GitHub settings:** secret scanning with push protection, the required checks and merge queue in
  [merge-queue.md](merge-queue.md), and the `evals` environment in
  [rental-evals.md](rental-evals.md#from-github).
- **Your own accounts** for rented GPUs and result storage. No key is shared between forks.
- **Names written in the code:** `OWNER` in `scripts/pr_size.py`, `OWNER` and `REPO` in `bench/remote/evals.py`, `REPO_URL` and
  `post_spend` in `bench/remote/vast.py` (else your rentals are posted on our issue), `REPO` in `scripts/dev/triage.py` and `src/mentat/devchannel.py`, and the install links in `install.sh`,
  `install.ps1`, `src/mentat/cli.py`, `src/mentat/demo.py` and `src/mentat/windows.py`. Find the rest with
  `git grep -n -i -e mentat-hq -e reshdesu`.

The check in step 2 doesn't look at any of these yet.
