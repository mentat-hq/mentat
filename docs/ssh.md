# SSH hosts

mentat works on other machines through the hosts in `~/.ssh/config`. It never adds hosts, never changes
`~/.ssh`, and refuses to ssh into the machine it runs on.

## Tools

| Tool | What it does |
|---|---|
| `remote_read(host, path, start, end)` | reads lines of a file |
| `remote_exec(host, command, timeout)` | runs a command over a persistent ControlMaster connection (10 min) |
| `remote_write(host, path, content)` | writes a file (not in Ask mode) |
| `remote_job_start(host, command)` | starts a long command in tmux on the host (nohup if tmux is missing); returns a job id |
| `remote_job_status(host, job, lines)` | running / done + exit code / gone, and the last output lines |

A plain `ssh <configured host> <command>` through `run_command` is sent back to `remote_exec`, so the
host's rules can't be skipped. The host counts by its alias, else by its HostName. If several aliases share a
HostName, those with the port in the command count, and of these the one with the strictest rules (read-only, then
ask, then normal).

## Rules

Each host has a rule, set in the Hosts view (server icon beside the usage ring) and kept in
`~/.config/mentat/hosts.json`:

| Rule | Icon | Meaning |
|---|---|---|
| normal (default) | `>_` | commands that only look (status, logs, `ls`, `cat`, `df`, `docker ps`...) run at once; anything else gets a card with Once / Session / Always (Always = this host only) |
| read-only | eye | looks run; writes and other commands are refused without a card |
| ask | ? | every read, write and command gets a card, and nothing is remembered |

On every host, whatever the rule or saved approvals, these always get a card and are never remembered:
credentials (`~/.ssh`, keys, `/etc/shadow`, `.env`, `authorized_keys`...), sudo, deleting files, reboot
and power off, stopping or restarting services and containers, killing processes, firewall, disks and
pools, accounts, and package removal. Remote writes always ask. For a shell, an interpreter or a wrapper
(`bash deploy.sh`, `python3 x.py`), Always remembers the exact command only. A host can add its own always-ask
commands in `hosts.json`:

```json
{"hosts": {"nas": {"mode": "read-only"},
           "web1": {"mode": "normal", "allow": ["docker restart"], "ask": ["systemctl reload"]}}}
```

If that file is damaged, or has a mode or key that mentat doesn't know, mentat asks before every read, write and command
on every host, and the card names the file. Looking after a job that mentat started asks nothing.

## Prompts

ssh's own questions become cards in the panel instead of failures:

- **New host key:** the card shows the strongest fingerprint (others on hover) with Trust / Decline. A
  trusted key goes to `~/.config/mentat/known_hosts`, which is checked along with the host's own known-hosts
  files; `~/.ssh` is never edited. A *changed* key is refused with no Trust button.
- **Password login:** a masked input. The password reaches ssh once through a one-shot askpass file
  (never argv or the environment), opens a ControlMaster session that later commands reuse for 10
  minutes, and is not kept anywhere: not in the chat, the session file or a log.
- **sudo password:** asked when sudo needs one (after the always-ask card for sudo). It is sent as the
  first line of stdin and fed to each `sudo -S` by a shell function, so it is never in a command line.
  It is asked again each time.

## Long jobs

`remote_job_start` runs the command in a tmux session (`mentat-<id>`) with output in
`~/.cache/mentat-jobs/<id>.log` on the host and the exit code in `<id>.exit`. The job keeps running when
the connection drops; `remote_job_status` reconnects and reads it. sudo inside a job must not need a
password.

## Hosts view: terminal, live activity, Stop

- The terminal button on a host row opens `ssh <alias>` in a VS Code terminal in the editor area: beside the
  open file if there is one, else filling the editor area (like the worker pop-out). It reuses mentat's
  ControlMaster connection and trusted keys (`SSHManager.terminal_argv`), and a second click focuses the
  same terminal. Where the host has tmux the shell runs in its tmux session `mentat-term`, so closing the tab or
  losing the connection only detaches it: the button brings the same shell back, scrollback and running
  commands included (`exit` ends it; no tmux means a plain login shell). VS Code doesn't tell an extension the window size, so there is no separate full-screen
  mode: double-click the tab to maximise it, or drag it out.
- While mentat runs a command or a tmux job on a host, the SSH icon breathes in spice and its tip says where.
  The host row shows `$ <command>` and a Stop button instead of Disconnect. `ssh.ACTIVITY` holds the list;
  every change has a higher `seq`, so the panel drops a list that arrives after a newer one.
- Stop kills the command's remote process group (its pid is kept in `~/.cache/mentat-jobs/run-<id>.pid`) or
  the job's tmux session. The model gets "STOPPED by the person", not a failure.
- When a tmux job ends while the panel is hidden, VS Code shows a short notice (finished, failed, stopped).

## Testing without real machines

`scripts/ssh-test-hosts.sh up` starts three throwaway Docker sshd hosts on a private network with a fresh
test key and writes `/tmp/mentat-ssh-hosts/ssh_config`: `test-plain` (key login, sudo without password),
`test-pw` (password login, sudo asks; host key not trusted yet) and `test-ro` (read-only rule). Then:

```bash
MENTAT_SSH_HOSTS=/tmp/mentat-ssh-hosts uv run --group dev pytest -q tests/test_ssh_live.py
scripts/ssh-test-hosts.sh down
```

The live tests cover ControlMaster reuse, read-only refusals, the host-key / password / sudo prompts
(right and wrong passwords, a changed key), and a tmux job that finishes after every connection to the
host was cut. CI job `ssh-hosts` runs the same. Unit tests (`tests/test_ssh_rules.py`,
`tests/test_ssh_prompts.py`) use a fake ssh.

`MENTAT_SSH_DIR=/tmp/mentat-ssh-hosts` makes mentat use that folder's `ssh_config`, `hosts.json` and
`mentat_known_hosts` instead of `~/.ssh/config` and `~/.config/mentat`, so a run with a real model only sees
the test hosts. `scripts/uicheck/real/ssh-terminal.json` and `ssh-activity.json` check the terminal button and Stop in real
VS Code with the fake model; `scripts/real-vscode-ci.sh` starts the Docker hosts for them. In the real VS
Code check, a recipe with `"real": true, "sshHosts": "/tmp/mentat-ssh-hosts"`
does this (see `scripts/uicheck/real/gemma-ssh-*.json`).
