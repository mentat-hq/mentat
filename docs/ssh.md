# SSH hosts

mentat works on other machines through the hosts in `~/.ssh/config`. It never adds hosts, never changes
`~/.ssh`, and refuses to ssh into the machine it runs on.

## Tools

| Tool | What it does |
|---|---|
| `remote_read(host, path, start, end)` | reads lines of a file |
| `remote_exec(host, command, timeout)` | runs a command over a persistent ControlMaster connection (10 min) |
| `remote_write(host, path, content)` | writes a file (not in Ask mode) |

A plain `ssh <configured host> <command>` through `run_command` is sent back to `remote_exec`, so the
host's rules can't be skipped.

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
pools, accounts, and package removal. Remote writes always ask. A host can add its own always-ask
commands in `hosts.json`:

```json
{"hosts": {"nas": {"mode": "read-only"},
           "web1": {"mode": "normal", "allow": ["docker restart"], "ask": ["systemctl reload"]}}}
```

## Testing without real machines

`scripts/ssh-test-hosts.sh up` starts three throwaway Docker sshd hosts on a private network with a fresh
test key and writes `/tmp/mentat-ssh-hosts/ssh_config`: `test-plain` (key login, sudo without password),
`test-pw` (password login, sudo asks; host key not trusted yet) and `test-ro` (read-only rule). Then:

```bash
MENTAT_SSH_HOSTS=/tmp/mentat-ssh-hosts uv run --group dev pytest -q tests/test_ssh_live.py
scripts/ssh-test-hosts.sh down
```

CI job `ssh-hosts` runs the same. Unit tests (`tests/test_ssh_rules.py`) use a fake ssh.
