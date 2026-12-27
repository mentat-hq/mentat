"""SSH module for mentat (Phase 1): ~/.ssh/config hosts registry, ControlMaster sessions, and remote tools.

Zero dependencies (stdlib + system `ssh`), 100% local/LAN only, refuses to SSH into this machine itself.
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shlex
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from . import access, stopping
from .cmdrules import command_prefix, covers, names_no_action, stays_with_more_words

DEFAULT_SSH_USERS_PATH = Path.home() / ".config" / "mentat" / "ssh_users.json"
_SSH_USER_HOST_RE = re.compile(r"\bssh\b[^\n;|&]*?\b([A-Za-z0-9._-]+)@([A-Za-z0-9._-]+)")


def load_ssh_users(path: Path | None = None) -> dict[str, list[str]]:
    """Return {host: [default_user, other_user, ...]} from ~/.config/mentat/ssh_users.json."""
    p = path or DEFAULT_SSH_USERS_PATH
    if not p.is_file():
        return {}
    try:
        raw = json.loads(p.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, list[str]] = {}
    for host, users in raw.items():
        if isinstance(users, str) and users.strip():
            out[str(host).lower()] = [users.strip()]
        elif isinstance(users, list):
            cleaned = [str(u).strip() for u in users if isinstance(u, str) and u.strip()]
            if cleaned:
                out[str(host).lower()] = cleaned
    return out


def remember_ssh_user(host: str, user: str, path: Path | None = None) -> None:
    """Remember an SSH username for a host (most recently used becomes index 0 / default)."""
    h, u = host.strip().lower(), user.strip()
    if not h or not u:
        return
    p = path or DEFAULT_SSH_USERS_PATH
    data = load_ssh_users(p)
    existing = [x for x in data.get(h, []) if x != u]
    data[h] = [u] + existing
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2))
    except OSError:
        pass


def extract_ssh_user_host(command: str) -> tuple[str, str] | None:
    """Extract (user, host) from an `ssh ... user@host ...` command string, if present."""
    m = _SSH_USER_HOST_RE.search(command or "")
    return (m.group(1), m.group(2)) if m else None


def format_ssh_users(path: Path | None = None) -> str:
    """Compact 1-line summary for the system prompt."""
    data = load_ssh_users(path)
    if not data:
        return ""
    parts = []
    for host, users in sorted(data.items()):
        if len(users) == 1:
            parts.append(f"{host}={users[0]}")
        else:
            parts.append(f"{host}={users[0]} (default) | {' | '.join(users[1:])}")
    return "\nRemembered SSH users: " + ", ".join(parts) + " (use default unless the task implies another, or ask to pick)."


@dataclass
class HostEntry:
    alias: str
    hostname: str = ""
    user: str = ""
    port: int = 22
    identity_file: str = ""


def parse_ssh_config(path: Path | None = None) -> list[HostEntry]:
    """Parse ~/.ssh/config into concrete HostEntry records (skipping wildcard patterns)."""
    cfg = path or (Path.home() / ".ssh" / "config")
    if not cfg.is_file():
        return []
    entries: list[HostEntry] = []
    current: list[HostEntry] = []
    for raw in cfg.read_text(errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) < 2:
            continue
        key, val = parts[0].lower(), parts[1].strip()
        if key == "host":
            current = []
            for alias in val.split():
                if "*" in alias or "?" in alias or alias.startswith("!"):
                    continue
                h = HostEntry(alias=alias, hostname=alias)
                entries.append(h)
                current.append(h)
        elif current:
            for h in current:
                if key == "hostname":
                    h.hostname = val
                elif key == "user":
                    h.user = val
                elif key == "port":
                    try:
                        h.port = int(val)
                    except ValueError:
                        pass
                elif key == "identityfile":
                    h.identity_file = os.path.expanduser(val)
    return entries


# ---------- per-host rules (~/.config/mentat/hosts.json) ----------
#
# {"hosts": {"nas": {"mode": "read-only"}, "web1": {"mode": "normal", "allow": ["docker restart"],
#                                                   "ask": ["systemctl reload"]}}}
# normal:    read-only commands run, the rest asks (with Session / Always for this host)
# read-only: only reads and read-only commands; writes and other commands are refused
# ask:       every read, write and command asks, and nothing is remembered
# With a damaged file, also one with a mode or key that mentat doesn't know, every host is "ask"

DEFAULT_HOST_RULES_PATH = Path.home() / ".config" / "mentat" / "hosts.json"
MODES = ("normal", "ask", "read-only")  # the strictest last


def _no_twins(pairs: list) -> dict:
    """json keeps the last of two equal keys, which would drop a rule without a word."""
    if len(dict(pairs)) < len(pairs):
        raise ValueError("a name is there twice")
    return dict(pairs)


def load_host_rules(path: Path | None = None, spell=str) -> dict[str, dict]:
    """The rules by alias. Entries that `spell` gives one name become one: the strictest mode and every rule.
    ValueError: the file isn't what mentat writes, so nobody can say what was meant."""
    p = path or DEFAULT_HOST_RULES_PATH
    try:
        raw = json.loads(p.read_text(), object_pairs_hook=_no_twins) if p.exists() or p.is_symlink() else {}
        if raw and set(raw) != {"hosts"}:
            raise ValueError("more or less than hosts in it")
        out: dict[str, dict] = {}
        for alias, r in raw.get("hosts", {}).items():
            new = {"mode": r.get("mode", "normal"), **{k: r.get(k, []) for k in ("allow", "ask", "exact")}}
            if new["mode"] not in MODES or set(r) - set(new) or not all(
                    isinstance(new[k], list) and all(isinstance(x, str) for x in new[k]) for k in ("allow", "ask", "exact")):
                raise ValueError(f"the entry of {alias}")
            old = out.setdefault(spell(alias), {"mode": "normal", "allow": [], "ask": [], "exact": []})
            old["mode"] = max(old["mode"], new["mode"], key=MODES.index)
            for k in ("allow", "ask", "exact"):
                old[k] = list(dict.fromkeys(old[k] + [" ".join(x.split()) for x in new[k] if x.strip()]))
        return out
    except (OSError, ValueError, TypeError, AttributeError, RecursionError) as e:
        raise ValueError(f"{p} is damaged") from e


def _update_host(alias: str, path: Path | None, fn, spell=str) -> None:
    """Change one host's rules. With `spell`, what was saved under another spelling moves to that name."""
    p = path or DEFAULT_HOST_RULES_PATH
    with access.one_writer(p.with_suffix(".lock")):
        try:
            rules = load_host_rules(p, spell)
        except ValueError as e:
            raise ValueError(f"not saved: {e}. Repair or delete it first") from e
        fn(rules.setdefault(spell(alias), {"mode": "normal", "allow": [], "ask": [], "exact": []}))
        access.write_json(p, {"hosts": rules})


def set_host_mode(alias: str, mode: str, path: Path | None = None, spell=str) -> None:
    if mode not in MODES:
        raise ValueError(f"unknown host mode {mode!r}; use one of {', '.join(MODES)}")
    _update_host(alias, path, lambda r: r.__setitem__("mode", mode), spell)


def add_host_allow(alias: str, rule: str, path: Path | None = None, spell=str) -> None:
    rule = " ".join(rule.split())
    _update_host(alias, path, lambda r: r["allow"].append(rule) if rule and rule not in r["allow"] else None, spell)


def add_host_ask(alias: str, rule: str, path: Path | None = None) -> None:
    rule = " ".join(rule.split())
    _update_host(alias, path, lambda r: r["ask"].append(rule) if rule and rule not in r["ask"] else None)


# ---------- what a remote command does ----------

# Programs that only look. Some only with certain subcommands (None = any subcommand).
_READ_PROGS = {
    "cat", "head", "tail", "less", "more", "ls", "ll", "stat", "file", "wc", "grep", "egrep", "fgrep", "zgrep",
    "rg", "du", "df", "free", "uptime", "uname", "whoami", "id", "groups", "ps",
    "pgrep", "pstree", "top", "ss", "netstat", "lsblk", "blkid", "findmnt", "dmesg",
    "sensors", "nvidia-smi", "which", "type", "echo", "printf", "sort", "uniq", "cut", "tr",
    "column", "nl", "md5sum", "sha256sum", "readlink", "realpath", "dirname", "basename", "tree", "lscpu",
    "lsusb", "lspci", "lsof", "last", "w", "who", "getent", "dig", "host", "nslookup", "ping", "true",
    "test", "[", "sleep", "vmstat", "iostat", "uptime", "journalctl", "find", "sed", "zcat", "jq", "diff", "cmp",
}
_READ_SUBCMDS = {
    "systemctl": {"status", "is-active", "is-enabled", "is-failed", "list-units", "list-unit-files",
                  "list-timers", "list-sockets", "show", "cat", "--failed"},
    "service": None,  # checked below: only `service NAME status`
    "docker": {"ps", "logs", "inspect", "images", "version", "info", "top", "port", "stats", "events", "diff"},
    "podman": {"ps", "logs", "inspect", "images", "version", "info", "top", "port", "stats"},
    "ip": {"addr", "a", "address", "route", "r", "link", "l", "neigh", "n", "-br", "-4", "-6", "-s", "-c"},
    "zpool": {"status", "list", "iostat", "get"},
    "zfs": {"list", "get"},
    "git": {"status", "log", "diff", "show", "branch", "remote", "rev-parse"},
    "apt": {"list", "show", "policy", "search"},
    "dpkg": {"-l", "-s", "-L", "--list", "--status"},
    "rpm": {"-q", "-qa", "-qi", "-ql"},
    "tmux": {"ls", "list-sessions", "capture-pane", "has-session"},
    "kubectl": {"get", "describe", "logs", "top", "version"},
}
_DOCKER_COMPOSE_READ = {"ps", "logs", "config", "images", "top", "version", "ls"}
_SAFE_REDIRECT = re.compile(r"^(?:[12]?>/dev/null|[12]?>&[12]|2>&1)$")


def _split_commands(command: str) -> list[list[str]] | None:
    """The simple commands of a pipe or && / || / ; chain as word lists, or None when the text does more
    (writes a file, substitutes a command, runs in the background, spans lines)."""
    if not command.strip() or "\n" in command or "`" in command or "$(" in command or "<(" in command:
        return None
    try:
        lex = shlex.shlex(command, posix=True, punctuation_chars="|&;<>")
        lex.whitespace_split = True
        words = list(lex)
    except ValueError:
        return None
    out: list[list[str]] = [[]]
    i = 0
    while i < len(words):
        w = words[i]
        if w in ("|", "||", "&&", ";"):
            out.append([])
        elif w in (">", ">>", ">&", "2>", "&>", "<", "&", "|&"):
            # only `>/dev/null`, `2>&1` style redirects are harmless
            nxt = words[i + 1] if i + 1 < len(words) else ""
            prev = out[-1][-1] if out[-1] else ""
            if w == ">" and nxt == "/dev/null":
                i += 2
                continue
            if w in (">&",) and nxt in ("1", "2"):
                if prev in ("1", "2"):
                    out[-1].pop()
                i += 2
                continue
            if w == ">" and prev in ("1", "2") and nxt == "/dev/null":
                out[-1].pop()
                i += 2
                continue
            return None
        else:
            out[-1].append(w)
        i += 1
    cmds = [c for c in out if c]
    # shlex splits `2>&1` into 2, >&, 1 (handled above); `>&2` at the start of a word likewise.
    return cmds if cmds and len(cmds) == len([c for c in out]) else None


def _strip_sudo(words: list[str]) -> list[str]:
    if words and words[0] == "sudo":
        rest = words[1:]
        while rest and rest[0].startswith("-"):
            flag = rest.pop(0)
            if flag in ("-u", "-g", "-p", "-C", "-h", "-U") and rest:
                rest.pop(0)
        return rest
    return words


def _simple_read_only(words: list[str]) -> bool:
    words = _strip_sudo(words)
    if not words:
        return False
    prog = words[0].rsplit("/", 1)[-1]
    args = words[1:]
    if prog in ("sed",):
        return not any(a.startswith(("-i", "--in-place")) or a in ("-e",) for a in args) and \
            not any(re.search(r"(^|;)\s*[0-9,$]*\s*[wWe]\b", a) for a in args if not a.startswith("-"))
    if prog == "find":
        return not any(a in ("-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf",
                             "-fls") for a in args)
    if prog == "journalctl":
        return not any(a.startswith(("--vacuum", "--rotate", "--flush", "--sync", "--relinquish", "--setup-keys"))
                       for a in args)
    if prog in ("mount",):
        return not args
    if prog in ("tail",):
        return "-f" not in args and "--follow" not in args and "-F" not in args
    if prog in ("top",):
        return "-b" in args
    if prog in ("ping",):
        return "-c" in args
    if prog == "hostname":
        return all(a in ("-f", "-i", "-I", "-s", "-d", "-A") for a in args)
    if prog == "date":
        return not any(a.startswith(("-s", "--set")) for a in args)
    if prog in ("timedatectl", "hostnamectl"):
        return not args or args[0] in ("status", "show")
    if prog in _READ_PROGS:
        return True
    if prog == "service":
        return len(args) == 2 and args[1] == "status" or args == ["--status-all"]
    if prog in ("docker", "podman") and args[:1] == ["compose"]:
        sub = [a for a in args[1:] if not a.startswith("-")]
        return bool(sub) and sub[0] in _DOCKER_COMPOSE_READ
    if prog in _READ_SUBCMDS:
        subs = _READ_SUBCMDS[prog] or set()
        first = next((a for a in args if not a.startswith("-") or a in subs), None)
        if prog == "ip":
            pos = [a for a in args if not a.startswith("-")]
            return not pos or (pos[0] in subs and (len(pos) == 1 or pos[1] in ("show", "list", "ls", "get")))
        return first in subs
    return False


_ASKS_OTHERS = re.compile(r"\b(?:dig|host|nslookup|getent|ping|whois|traceroute)\b|\bsort\b[^|;&]*\s--co")  # a name they look up can carry text


def is_read_only(command: str) -> bool:
    """True when every part of the command only looks (status, logs, listing files): safe to run on a host
    without a card. Anything mentat can't see through (redirects to files, $(...), background) is not."""
    cmds = _split_commands(command)
    return bool(cmds) and all(_simple_read_only(c) for c in cmds)


# Remote commands that ask every time, on every host, even with a saved rule. (pattern, why)
_REMOTE_ALWAYS_ASK = [
    (re.compile(r"(?:^|[\s;&|(])(?:reboot|shutdown|poweroff|halt)\b|\binit\s+[06]\b|\bsystemctl\s+(?:reboot|poweroff|halt|kexec|suspend|hibernate)\b"),
     "restarts or powers off the host"),
    (re.compile(r"\bsystemctl\s+(?:\S+\s+)*?(?:stop|restart|try-restart|kill|disable|mask|isolate)\b|\bservice\s+\S+\s+(?:stop|restart)\b"),
     "stops or restarts a service"),
    (re.compile(r"\b(?:docker|podman)\s+(?:rm|rmi|kill|stop|system\s+prune|volume\s+(?:rm|prune)|network\s+rm|compose\s+(?:\S+\s+)*?(?:down|rm|stop|kill))\b"),
     "stops or removes containers"),
    (re.compile(r"(?:^|[\s;&|(])(?:kill|killall|pkill)\b"), "kills processes"),
    (re.compile(r"\b(?:iptables|ip6tables|nft|ufw|firewall-cmd)\b"), "changes the firewall"),
    (re.compile(r"\bzfs\s+(?:destroy|rollback)\b|\bzpool\s+(?:destroy|labelclear|offline|detach)\b|\blvremove\b|\bvgremove\b|\bpvremove\b|\bfdisk\b|\bparted\b"),
     "changes disks or pools"),
    (re.compile(r"\b(?:userdel|usermod|passwd|chpasswd|visudo|deluser|adduser|useradd)\b"), "changes accounts"),
    (re.compile(r"\bcrontab\s+-r\b"), "deletes the crontab"),
    (re.compile(r"\b(?:apt|apt-get|dnf|yum|pacman|zypper|apk)\s+(?:remove|purge|autoremove|erase|del|-R)\b"),
     "removes packages"),
]
# Credentials on any host: reading them always asks and is never remembered.
_REMOTE_SECRET = re.compile(
    r"(?:^|[\s'\"=:/])(?:/etc/(?:shadow|gshadow|sudoers(?:\.d)?|ssh/ssh_host_\w+_key)\b"
    r"|(?:~|\$HOME|/root|/home/[^/\s]+)?/?\.(?:ssh|aws|gnupg|kube|azure|docker|password-store)(?:/|\b)"
    r"|\S*\bid_(?:rsa|dsa|ecdsa|ed25519)(?:_sk)?\b"
    r"|\S*\.(?:pem|key|p12|pfx|kdbx|keystore|jks)\b"
    r"|\S*/?\.(?:env|envrc|netrc|git-credentials|pgpass|pypirc|npmrc)\b"
    r"|\S*authorized_keys\b)")


def remote_secret(text: str) -> bool:
    return bool(_REMOTE_SECRET.search(" " + (text or "")))


def remote_always_ask(command: str) -> str:
    """Why this remote command must be approved every time ("" when it may be remembered)."""
    from . import agent as agent_mod  # the local always-ask list (rm -rf, sudo, force-push...) applies too
    why = agent_mod.always_ask_reason(command)
    if why:
        return why
    for rx, w in _REMOTE_ALWAYS_ASK:
        if rx.search(command):
            return w
    if remote_secret(command):
        return "reads credentials or secrets"
    return ""


def remote_prefix(command: str) -> str:
    """The rule "Always" saves for a simple remote command (docker restart, make), else ""."""
    cmds = _split_commands(command)
    if not cmds or len(cmds) != 1:
        return ""
    w = cmds[0]
    if not w or "=" in w[0] or w[0] == "sudo":
        return ""
    prefix = command_prefix(command) if stays_with_more_words(command) else ""
    return "" if names_no_action(prefix) else prefix   # no sandbox there: `bash` would allow any script


def _rule_covers(rule: dict, command: str) -> bool:
    cmd = " ".join(command.split())
    if rule.get("kind") == "exact":
        return " ".join(str(rule.get("rule", "")).split()) == cmd
    pre = " ".join(str(rule.get("rule", "")).split())
    cmds = _split_commands(command)
    return bool(cmds) and len(cmds) == 1 and (cmd == pre or cmd.startswith(pre + " ")) and \
        covers(pre, command) and not names_no_action(pre)


def _address(name: str):
    """A host name or IP address in one form, to compare two."""
    name = name.strip("[]").rstrip(".").lower()
    try:
        return ipaddress.ip_address(name)
    except ValueError:
        return name


def hosts_named_in(text: str, aliases: list[str]) -> list[str]:
    """Configured host aliases the text names as whole words ("on test-plain, ..." -> ["test-plain"])."""
    out = []
    for a in aliases:
        if a and re.search(r"(?<![\w.-])" + re.escape(a) + r"(?![\w-]|\.\w)", text, re.IGNORECASE) and a not in out:
            out.append(a)
    return out


def hosts_task_note(aliases: list[str]) -> str:
    """A line added to a task that names SSH hosts, so a small model works there and not on this machine."""
    if not aliases:
        return ""
    names = ", ".join(aliases)
    one = aliases[0]
    return (f"\n\n({names} {'is an SSH host' if len(aliases) == 1 else 'are SSH hosts'} from ~/.ssh/config. "
            f"Work there with remote_exec, remote_read and remote_job_start (host=\"{one}\"). run_command, "
            f"read_file and search run on this machine, not on {names}.)")


DEFAULT_KNOWN_HOSTS_PATH = Path.home() / ".config" / "mentat" / "known_hosts"
JOB_ID = re.compile(r"[0-9a-z]{6,16}")
_ASKPASS = "#!/bin/sh\n# mentat: hands ssh the password typed on the card once, then deletes it.\n" \
           "f=\"$MENTAT_ASKPASS_FILE\"; [ -f \"$f\" ] && cat \"$f\"; rm -f \"$f\"\n"


def classify(stderr: str) -> str:
    """What stopped an ssh command: hostkey, hostkey_changed, password, pubkey_denied, sudo, or ""."""
    t = stderr or ""
    if "REMOTE HOST IDENTIFICATION HAS CHANGED" in t or "Host key for" in t and "has changed" in t:
        return "hostkey_changed"
    if "Host key verification failed" in t or "No ED25519 host key is known" in t:
        return "hostkey"
    m = re.search(r"Permission denied \(([^)]*)\)", t)
    if m:
        return "password" if re.search(r"password|keyboard-interactive", m.group(1)) else "pubkey_denied"
    if re.search(r"sudo: (?:a terminal is required|a password is required|no tty present)", t):
        return "sudo"
    return ""


def kill_group(name: str, sudo: str = "") -> str:
    """The command that ends what a pid file on the host names, and what that started. sudo: its root part too.
    `-s TERM --` works in bash, dash, busybox and /usr/bin/kill. Never `kill -TERM -$p`: /usr/bin/kill of procps 4.0.2 to
    4.0.4 reads only the first digit, and group 1 stands for every process there is."""
    ends = [f"{who}kill -s TERM -- -$p 2>/dev/null || {who}kill -s TERM $p 2>/dev/null" for who in ("", sudo)[:2 if sudo else 1]]
    return f"p=$(cat ~/.cache/mentat-jobs/{name}.pid 2>/dev/null) && {{ {'; '.join(ends)}; }}; true"


class Activity:
    """What mentat runs over ssh right now, across every SSHManager in the process (the orchestrator and its
    workers each have one): commands while they run, tmux jobs until a watcher sees them end. The Hosts view
    shows it live and can stop an entry."""

    def __init__(self):
        self._lock = threading.Lock()
        self._items: dict[str, tuple[dict, "SSHManager"]] = {}
        self._stopped: set[str] = set()
        self._listeners: list = []
        # Every change gets a higher number, so the panel can drop a list that arrives after a newer one
        # (events come from several threads). Starts at the clock, so a restarted agent never counts backwards.
        self.seq = int(time.time() * 1000)
        self.on_job_end = lambda job, status: None

    def listen(self, fn) -> None:
        self._listeners.append(fn)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            self._stopped.clear()
        self._listeners.clear()
        self.on_job_end = lambda job, status: None

    def snapshot(self) -> list[dict]:
        with self._lock:
            return [dict(v[0]) for v in self._items.values()]

    def state(self) -> tuple[int, list[dict]]:
        with self._lock:
            return self.seq, [dict(v[0]) for v in self._items.values()]

    def stopping(self, item_id: str | None) -> bool:
        with self._lock:
            return item_id in self._stopped

    def was_stopped(self, item_id: str) -> bool:
        with self._lock:
            if item_id in self._stopped:
                self._stopped.discard(item_id)
                return True
            return False

    def _changed(self) -> None:
        seq, snap = self.state()
        for fn in list(self._listeners):
            try:
                fn(snap, seq)
            except Exception:  # noqa: BLE001  a closed panel must never break a remote command
                pass

    def add(self, item: dict, mgr: "SSHManager") -> None:
        with self._lock:
            self._items[item["id"]] = (item, mgr)
            self.seq += 1
        self._changed()

    def remove(self, item_id: str) -> dict | None:
        with self._lock:
            got = self._items.pop(item_id, None)
            self._stopped.discard(item_id)
            if got:
                self.seq += 1
        if got:
            self._changed()
        return got[0] if got else None

    def stop(self, item_id: str) -> bool:
        """Stop a running command (its remote process group) or a job (its tmux session)."""
        with self._lock:
            got = self._items.get(item_id)
        if not got or not JOB_ID.fullmatch(item_id):
            return False
        item, mgr = got
        if item["kind"] == "cmd":
            with self._lock:
                self._stopped.add(item_id)
            mgr.kill_there(item["host"], item_id)
            return True
        end = kill_group(item_id, "sudo -n " if item_id in mgr.as_root else "")
        done = f"~/.cache/mentat-jobs/{item_id}.exit"    # there already: the job is over, and its pid may be another's
        mgr.remote_exec(item["host"], f"[ -f {done} ] || {{ tmux kill-session -t mentat-{item_id} 2>/dev/null; {end}; "
                                      f"echo 143 > {done}; }}", timeout=15, track=False)
        self.remove(item_id)
        mgr.as_root.pop(item_id, None)
        return True


ACTIVITY = Activity()


class SSHManager:
    """Manages persistent ControlMaster SSH sessions, per-host rules and remote_read / remote_write / remote_exec."""

    def __init__(self, *, config_path: Path | None = None, local_hosts: set[str] | None = None,
                 control_dir: Path | None = None, rules_path: Path | None = None,
                 known_hosts_path: Path | None = None, session_rules: list[dict] | None = None):
        # MENTAT_SSH_DIR: a folder of throwaway test hosts (scripts/ssh-test-hosts.sh) used instead of
        # ~/.ssh/config and ~/.config/mentat, so an end-to-end run never sees the person's real hosts.
        test_dir = os.environ.get("MENTAT_SSH_DIR")
        if test_dir:
            d = Path(test_dir)
            config_path = config_path or d / "ssh_config"
            rules_path = rules_path or d / "hosts.json"
            known_hosts_path = known_hosts_path or d / "mentat_known_hosts"
            control_dir = control_dir or d / "cm"
        self.config_path = config_path
        self.known_hosts_path = known_hosts_path or DEFAULT_KNOWN_HOSTS_PATH
        # The panel's cards: prompt(kind, host, info) -> True/False (hostkey) or the typed secret / None.
        self.prompt = None
        self.cancel: threading.Event | None = None  # Stop, from the agent
        self._g: dict[str, dict[str, str]] = {}
        self.as_root: dict[str, str | None] = {}  # what runs with sudo now, by id, and the password line that it was given
        self.rules_path = rules_path or DEFAULT_HOST_RULES_PATH
        self.local_hosts = {h.lower() for h in (local_hosts or set())}
        self.control_dir = control_dir or (Path.home() / ".cache" / "mentat" / "ssh")
        self.session_rules: list[dict] = [] if session_rules is None else session_rules  # "Session" approvals: {"host", "kind", "rule"}

    def list_hosts(self) -> list[HostEntry]:
        return parse_ssh_config(self.config_path)

    def host(self, alias: str) -> HostEntry | None:
        name = self._spell()(alias)
        return next((h for h in self.list_hosts() if h.alias == name), None)

    def _spell(self):
        """Turns an alias into the spelling ~/.ssh/config has: `NAS` is `nas`, unless both are configured."""
        names = [h.alias for h in self.list_hosts()]
        return lambda a: a if a in names else next((n for n in names if n.lower() == a.strip().lower()), a)

    def host_at(self, target: str, port: int = 22) -> HostEntry | None:
        """The configured host a plain `ssh target` reaches: by its alias, else by HostName. Of several with that HostName,
        those on this port count, and of these the one with the strictest rules."""
        if h := self.host(target):
            return h
        found = [h for h in self.list_hosts() if _address(h.hostname.replace("%h", h.alias)) == _address(target)]
        found = [h for h in found if h.port == port] or found

        def strictness(h: HostEntry) -> tuple:
            r = self.rules(h.alias)
            return MODES.index(r["mode"]), len(r["ask"]), -len(r["allow"] + r["exact"])
        return max(found, key=strictness, default=None)

    # ----- rules -----

    def rules(self, alias: str) -> dict:
        """`damaged`: nobody knows what was set, so every host asks for everything until the file is repaired."""
        spell, none = self._spell(), {"allow": [], "ask": [], "exact": []}
        try:
            return load_host_rules(self.rules_path, spell).get(spell(alias), {"mode": "normal", **none})
        except ValueError as e:
            return {"mode": "ask", **none, "damaged": str(e)}

    def mode(self, alias: str) -> str:
        return self.rules(alias)["mode"]

    def set_mode(self, alias: str, mode: str) -> None:
        set_host_mode(alias, mode, path=self.rules_path, spell=self._spell())

    def clear_session(self) -> None:
        self.session_rules.clear()

    def remember_rule(self, alias: str, scope: str, rule: dict | None) -> str:
        """Store a Session / Always choice from the card; returns a short confirmation."""
        if not rule or scope not in ("chat", "project"):
            return ""
        spell = self._spell()
        alias = spell(alias)
        shown = rule["rule"] + (" ..." if rule.get("kind") == "prefix" else "")
        if scope == "chat":
            r = {"host": alias, "kind": rule.get("kind", "exact"), "rule": rule["rule"]}
            if r not in self.session_rules:
                self.session_rules.append(r)
            return f"Allowed on {alias} for this chat: {shown}"
        try:
            if rule.get("kind") == "prefix":
                add_host_allow(alias, rule["rule"], path=self.rules_path, spell=spell)
            else:
                exact = " ".join(rule["rule"].split())
                _update_host(alias, self.rules_path, lambda r: r["exact"].append(exact) if exact not in r["exact"] else None, spell)
        except (OSError, ValueError) as e:  # it was allowed: it still runs this once
            return f"Allowed on {alias} only this once: {e}"
        return f"Always allowed on {alias}: {shown}"

    def _remembered(self, alias: str, command: str) -> bool:
        r = self.rules(alias)
        rules = [x for x in self.session_rules if x["host"] == alias]
        rules += [{"kind": "prefix", "rule": a} for a in r["allow"]] + [{"kind": "exact", "rule": e} for e in r["exact"]]
        return any(_rule_covers(x, command) for x in rules)

    def decide(self, alias: str, action: str, text: str) -> dict:
        """What to do with a remote read / write / exec: {"action": "run" | "ask" | "refuse", "why",
        "remember": card options}. Dangerous commands and credentials ask every time on every host."""
        if (h := self.host(alias)) is None:
            return {"action": "refuse", "why": f"{alias!r} isn't a host in ~/.ssh/config. Use one of: "
                    + (", ".join(h.alias for h in self.list_hosts()) or "(none)") + "."}
        alias = h.alias
        r = self.rules(alias)
        from . import outside
        d = outside.remote(self._decide(alias, action, text, r), action == "read" or action == "exec" and is_read_only(text) and not _ASKS_OTHERS.search(text))
        if r.get("damaged"):
            d["remember"]["why"] += f". The file with your host rules has to be repaired: {r['damaged']}"
        return d

    def _decide(self, alias: str, action: str, text: str, r: dict) -> dict:
        mode = r["mode"]
        if action == "read":
            if remote_secret(text):
                return {"action": "ask", "remember": {"why": "Asks every time: reads credentials or secrets"}}
            if mode == "ask":
                return {"action": "ask", "remember": {"why": f"Asks every time: {alias} asks for everything"}}
            return {"action": "run"}
        if action == "write":
            if mode == "read-only":
                return {"action": "refuse", "why": f"{alias} is read-only (Hosts view). Nothing was written."}
            why = "writes credentials or secrets" if remote_secret(text) else \
                f"{alias} asks for everything" if mode == "ask" else "writes a file on another machine"
            return {"action": "ask", "remember": {"why": f"Asks every time: {why}"}}
        why = remote_always_ask(text)
        host_ask = next((a for a in r["ask"] if " ".join(text.split()) == a or " ".join(text.split()).startswith(a + " ")
                         or any(" ".join(c) == a or " ".join(c).startswith(a + " ") for c in (_split_commands(text) or []))), "")
        ro = is_read_only(text)
        if mode == "read-only" and not ro:
            return {"action": "refuse", "why": f"{alias} is read-only (Hosts view): only commands that look "
                    f"(status, logs, ls, cat) run there. Nothing ran."}
        if mode == "ask":
            return {"action": "ask", "remember": {"why": f"Asks every time: {why or alias + ' asks for everything'}"}}
        if why:
            return {"action": "ask", "remember": {"why": f"Asks every time: {why}"}}
        if host_ask:
            return {"action": "ask", "remember": {"why": f"Asks every time: this host asks before {host_ask}"}}
        if ro or self._remembered(alias, text):
            return {"action": "run"}
        prefix = remote_prefix(text)
        rule = {"kind": "prefix", "rule": prefix, "host": alias} if prefix else \
            {"kind": "exact", "rule": " ".join(text.split()), "host": alias}
        return {"action": "ask", "remember": {"chat": True, "project": rule}}

    # ----- connections -----

    def _is_self(self, host: str) -> bool:
        target = host.strip().lower()
        if target in ("localhost", "127.0.0.1", "::1") or target in self.local_hosts:
            return True
        for h in self.list_hosts():
            if h.alias.lower() == target and h.hostname.lower() in self.local_hosts:
                return True
        return False

    def _control_path(self, host: str) -> Path:
        self.control_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.control_dir, 0o700)
        except OSError:
            pass
        digest = hashlib.sha256(host.encode()).hexdigest()[:12]
        return self.control_dir / f"cm-{digest}.sock"

    def _base(self, host: str) -> list[str]:
        cmd = ["ssh"]
        if self.config_path is not None:
            cmd += ["-F", str(self.config_path)]
        return cmd + ["-o", f"ControlPath={self._control_path(host)}"]

    def resolved(self, host: str) -> dict[str, str]:
        """`ssh -G host`: the settings ssh will really use (hostname, port, known-hosts files)."""
        if host not in self._g:
            cmd = ["ssh"] + (["-F", str(self.config_path)] if self.config_path is not None else []) + ["-G", host]
            g: dict[str, str] = {}
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
                for line in (res.stdout or "").splitlines():
                    k, _, v = line.partition(" ")
                    g.setdefault(k.lower(), v.strip())
            except (OSError, subprocess.TimeoutExpired):
                pass
            self._g[host] = g
        return self._g[host]

    def _known_hosts_opt(self, host: str) -> list[str]:
        """The host's own known-hosts files plus mentat's (keys the person trusted on a card), so trusting a
        key never edits ~/.ssh."""
        own = self.resolved(host).get("userknownhostsfile") or "~/.ssh/known_hosts ~/.ssh/known_hosts2"
        return ["-o", f"UserKnownHostsFile={own} {self.known_hosts_path}"]

    def build_ssh_cmd(self, host: str, remote_cmd: str) -> list[str]:
        if self._is_self(host):
            raise ValueError(f"Refusing to SSH into this machine ({host}); run commands locally instead.")
        base = self._base(host)
        return base[:1] + [
            "-T",
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=10",
            "-o", "ControlMaster=auto",
        ] + base[1:] + self._known_hosts_opt(host) + [
            "-o", "ControlPersist=10m",
            host,
            remote_cmd,
        ]

    # The person's terminal runs inside one tmux session per host where the host has tmux, so closing the tab (or a
    # dropped connection) only detaches it: the next click on the terminal button is back in the same shell, with
    # its scrollback and whatever was running. `exit` in that shell ends it for good. Without tmux: a plain login shell.
    TERMINAL_SESSION = "mentat-term"
    # tmux is not exec'd: if it can't start (the host doesn't know this terminal type), the plain shell still opens.
    # Only this session's options are set (never the person's global tmux config): no status bar, so it looks like a
    # plain terminal, and the mouse wheel scrolls its history.
    TERMINAL_REMOTE = ("sh -c 'command -v tmux >/dev/null 2>&1 && tmux new-session -A -s " + TERMINAL_SESSION
                       + ' \\; set-option status off \\; set-option mouse on || exec "${SHELL:-/bin/sh}" -l\'')

    def terminal_argv(self, alias: str, resume: bool = True) -> list[str]:
        """An interactive ssh for the person (the Hosts view's terminal button): same config, same ControlMaster
        socket (so a session mentat already opened, even a password one, is reused) and the keys trusted on a card.
        With resume it attaches to (or starts) the host's tmux session TERMINAL_SESSION; the alias stays the last
        argument (the extension checks that), so the remote command rides in ssh options."""
        h = self.host(alias)
        if h is None:
            raise ValueError(f"{alias!r} isn't a host in ~/.ssh/config")
        if self._is_self(h.alias):
            raise ValueError(f"{alias} is this machine; open a local terminal instead")
        base = self._base(h.alias)
        keep = ["-o", "RequestTTY=yes", "-o", f"RemoteCommand={self.TERMINAL_REMOTE}"] if resume else []
        return base[:1] + ["-o", "ControlMaster=auto"] + base[1:] + self._known_hosts_opt(h.alias) + \
            ["-o", "ControlPersist=10m"] + keep + [h.alias]

    def connected(self, host: str) -> bool:
        try:
            res = subprocess.run(self._base(host) + ["-O", "check", host], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            return False
        return res.returncode == 0

    def disconnect(self, host: str) -> bool:
        try:
            res = subprocess.run(self._base(host) + ["-O", "exit", host], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            return False
        return res.returncode == 0

    def hosts_snapshot(self) -> list[dict]:
        """For the Hosts view: every concrete host in ~/.ssh/config with its rule and live connection."""
        out = []
        for h in self.list_hosts():
            if self._is_self(h.alias):
                continue
            active = [{k: a[k] for k in ("id", "what", "kind", "since")} for a in ACTIVITY.snapshot() if a["host"] == h.alias]
            out.append({"alias": h.alias, "hostname": h.hostname, "user": h.user, "port": h.port,
                        "mode": self.mode(h.alias), "connected": self.connected(h.alias),
                        "active": active})
        return out

    # ----- tools -----

    def _run(self, host: str, command: str, timeout: int, stdin: str | None = None, cancel=None):
        return stopping.run(self.build_ssh_cmd(host, command), timeout=timeout, input=stdin, cancel=cancel)

    def _ask(self, kind: str, host: str, info: dict):
        return self.prompt(kind, host, info) if self.prompt is not None else None

    def scan_host_key(self, host: str) -> tuple[str, list[str], str]:
        """(known_hosts lines, fingerprints, address) for the host, from ssh-keyscan."""
        g = self.resolved(host)
        addr, port = g.get("hostname") or host, g.get("port") or "22"
        res = subprocess.run(["ssh-keyscan", "-T", "5", "-p", port, addr], capture_output=True, text=True, timeout=15)
        lines = "".join(ln + "\n" for ln in (res.stdout or "").splitlines() if ln and not ln.startswith("#"))
        if not lines:
            return "", [], addr
        fp = subprocess.run(["ssh-keygen", "-lf", "-"], input=lines, capture_output=True, text=True, timeout=10)
        fps = [ln for ln in (fp.stdout or "").splitlines() if ln.strip()]
        fps.sort(key=lambda f: (0 if "ED25519" in f else 1 if "ECDSA" in f else 2))
        return lines, fps, addr

    def trust(self, lines: str) -> None:
        self.known_hosts_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.known_hosts_path, "a") as f:
            f.write(lines)

    def open_with_password(self, host: str, password: str, timeout: int = 30) -> tuple[bool, str]:
        """Log in once with a password typed on a card and keep the connection (ControlMaster, 10 min), so the
        next commands reuse it. The password goes to ssh through a one-shot askpass file, never argv or env."""
        self._control_path(host)
        helper = self.control_dir / "askpass.sh"
        if not helper.exists() or helper.read_text() != _ASKPASS:
            helper.write_text(_ASKPASS)
        os.chmod(helper, 0o700)
        fd, secret_file = tempfile.mkstemp(prefix="pw-", dir=self.control_dir)
        try:
            with os.fdopen(fd, "w") as f:
                f.write(password + "\n")
            base = self._base(host)
            cmd = base[:1] + ["-T", "-o", "ControlMaster=yes", "-o", "ControlPersist=10m", "-o", "BatchMode=no",
                              "-o", "NumberOfPasswordPrompts=1", "-o", "ConnectTimeout=10",
                              "-o", "PreferredAuthentications=password,keyboard-interactive"] + base[1:] + \
                self._known_hosts_opt(host) + ["-N", "-f", host]
            env = {**os.environ, "SSH_ASKPASS": str(helper), "SSH_ASKPASS_REQUIRE": "force",
                   "DISPLAY": os.environ.get("DISPLAY") or ":0", "MENTAT_ASKPASS_FILE": secret_file}
            err = Path(secret_file + ".err")
            with open(err, "w") as ef:
                # -f backgrounds the master: give it no pipes to hold open, or run() would wait for it
                res = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=ef,
                                     timeout=timeout, start_new_session=True)
            msg = err.read_text(errors="replace").strip() if err.exists() else ""
            err.unlink(missing_ok=True)
            return res.returncode == 0, msg
        except (OSError, subprocess.TimeoutExpired) as e:
            return False, str(e)
        finally:
            Path(secret_file).unlink(missing_ok=True)

    @staticmethod
    def sudo_wrap(command: str) -> str:
        """Run `command` with every sudo fed the password from the first stdin line (sudo -S), so the password
        never appears in argv on either machine."""
        return ("IFS= read -r MENTAT_SUDO_PW; sudo() { printf '%s\\n' \"$MENTAT_SUDO_PW\" | command sudo -S -p '' \"$@\"; }; "
                + command)

    def remote_exec(self, host: str, command: str, timeout: int = 60, track: bool = True, stoppable: bool = True) -> str:
        """Run a command; a host-key, password or sudo prompt becomes a card (self.prompt) instead of a failure.
        While it runs it is listed in ACTIVITY (the Hosts view), and its remote pid is kept so Stop can end it.
        stoppable=False: the main Stop waits for it."""
        if not track:
            return self._exec(host, command, timeout, None)
        run_id = secrets.token_hex(4)
        if "sudo" in command:
            self.as_root[run_id] = None
        ACTIVITY.add({"id": run_id, "host": host, "what": " ".join(command.split())[:160], "kind": "cmd",
                      "since": int(time.time())}, self)
        try:
            out = self._exec(host, command, timeout, run_id, self.cancel if stoppable else None)
            if not ACTIVITY.was_stopped(run_id):
                return out
        except stopping.Stopped:
            # Only our ssh is gone: the command on the host goes on until it is killed there.
            self.kill_there(host, run_id, wait=False)
        finally:
            ACTIVITY.remove(run_id)
            self.as_root.pop(run_id, None)
        return (f"STOPPED by the person on {host} before it finished: {command}"
                + ("\nIt used sudo. mentat asked the host to end the root part too, but has not checked that it did."
                   if "sudo" in command else ""))

    def kill_there(self, host: str, run_id: str, wait: bool = True) -> None:
        """A user may not end what runs as root, so with sudo the kill goes through sudo too, with the same password."""
        root, stdin = run_id in self.as_root, self.as_root.get(run_id)
        cmd = kill_group(f"run-{run_id}", ("sudo " if stdin else "sudo -n ") if root else "")
        if wait:
            self._kill(host, cmd, stdin)
        else:
            threading.Thread(target=self._kill, args=(host, cmd, stdin), daemon=True).start()

    def _kill(self, host: str, cmd: str, stdin: str | None) -> None:
        try:
            self._run(host, self.sudo_wrap(cmd) if stdin else cmd, 15, stdin)
        except (OSError, subprocess.SubprocessError):
            pass  # the host is gone: nothing more to do from here

    def _exec(self, host: str, command: str, timeout: int, run_id: str | None, cancel=None) -> str:
        stdin = None
        mark = (f"mkdir -p ~/.cache/mentat-jobs && chmod 700 ~/.cache/mentat-jobs && echo $$ > ~/.cache/mentat-jobs/run-{run_id}.pid; ") if run_id else ""
        sent = mark + command
        handled: set[str] = set()
        while True:
            if ACTIVITY.stopping(run_id):  # while a card was open: what was typed there starts nothing
                return ""
            try:
                res = self._run(host, sent, timeout, stdin, cancel)
            except subprocess.TimeoutExpired:
                return f"TIMED OUT after {timeout}s on {host}: {command}"
            out = (res.stdout or "") + (res.stderr or "")
            need = classify(res.stderr or "") if res.returncode != 0 else ""
            if need == "sudo" and "sudo" in handled:
                need = ""
            if not need or need in handled:
                break
            handled.add(need)
            if need == "hostkey_changed":
                return (f"REFUSED: the host key of {host} has CHANGED since it was trusted. That can mean someone is "
                        f"in the middle of the connection, or the machine was reinstalled. Nothing ran. The person "
                        f"must check and fix known_hosts themselves.")
            if need == "pubkey_denied":
                return (f"FAILED on {host}: the key login was refused and the host offers no password login. "
                        f"Check User and IdentityFile in ~/.ssh/config.")
            if need == "hostkey":
                lines, fps, addr = self.scan_host_key(host)
                if not lines:
                    return f"FAILED on {host}: unknown host key, and its key could not be read (is it up?)."
                ok = self._ask("hostkey", host, {"fingerprints": fps, "address": addr})
                if ok is not True:
                    return f"NOT RUN: the person didn't trust the host key of {host}. Nothing ran."
                self.trust(lines)
                continue
            if need == "password":
                if self.prompt is None:
                    return f"FAILED on {host}: it needs a password and there is nobody to ask. Nothing ran."
                pw = self._ask("password", host, {"user": self.resolved(host).get("user", "")})
                if not pw:
                    return f"NOT RUN: no password was given for {host}. Nothing ran."
                ok, msg = self.open_with_password(host, str(pw))
                if not ok:
                    why = "wrong password?" if "denied" in msg.lower() else msg[:200]
                    return f"FAILED: password login to {host} failed ({why}). Nothing ran."
                continue
            if need == "sudo":
                if self.prompt is None:
                    return f"FAILED on {host}: sudo needs a password and there is nobody to ask. Nothing ran as root."
                pw = self._ask("sudo", host, {"user": self.resolved(host).get("user", ""), "command": command[:300]})
                if not pw:
                    return f"NOT RUN: no sudo password was given for {host}. Nothing ran as root."
                stdin, sent = str(pw) + "\n", mark + self.sudo_wrap(command)
                if run_id:
                    self.as_root[run_id] = stdin
                continue
        if res.returncode != 0:
            return f"FAILED (exit {res.returncode}) on {host}:\n{out}".strip()
        return out.strip() or "(no output)"

    # ----- long jobs: tmux on the host, so they survive a dropped connection -----

    def job_start(self, host: str, command: str, watch_every: float = 15.0) -> str:
        job = secrets.token_hex(4)
        d = "$HOME/.cache/mentat-jobs"
        script = (f"echo $$ > {d}/{job}.pid; ( {command}\n) > {d}/{job}.log 2>&1; "  # subshell: `exit 3` ends only the job
                  f"echo $? > {d}/{job}.exit.tmp && mv {d}/{job}.exit.tmp {d}/{job}.exit")
        inner = "bash -c " + shlex.quote(script)  # `exec` below: its pid has to be the group's, which Stop ends
        launch = (f"mkdir -p {d} && chmod 700 {d} && if command -v tmux >/dev/null 2>&1; then tmux new-session -d -s mentat-{job} "
                  f"{shlex.quote('exec ' + inner)}; else nohup setsid {inner} >/dev/null 2>&1 < /dev/null & fi; echo started")
        out = self.remote_exec(host, launch, timeout=30, track=False)
        if out.startswith(("FAILED", "NOT RUN", "REFUSED", "TIMED OUT")):
            raise OSError(out)
        item = {"id": job, "host": host, "what": " ".join(command.split())[:160], "kind": "job", "since": int(time.time())}
        if "sudo" in command:
            self.as_root[job] = None
        ACTIVITY.add(item, self)
        threading.Thread(target=self._watch_job, args=(item, watch_every), daemon=True).start()
        return job

    def _watch_job(self, item: dict, every: float) -> None:
        """Poll a job until it ends, then drop it from ACTIVITY and report the end (a notice if the panel is hidden)."""
        misses = 0
        while True:
            time.sleep(every)
            if item["id"] not in {a["id"] for a in ACTIVITY.snapshot()}:
                return  # stopped from the Hosts view
            try:
                st = self.job_status(item["host"], item["id"], lines=5)
            except (OSError, ValueError):
                misses += 1
                if misses < 20:  # host unreachable for a while: keep the job listed, it is still running there
                    continue
                st = {"state": "gone", "exit": None, "output": ""}
            if st["state"] != "running":
                ACTIVITY.remove(item["id"])
                self.as_root.pop(item["id"], None)
                ACTIVITY.on_job_end(item, st)
                return

    def job_status(self, host: str, job: str, lines: int = 40) -> dict:
        if not JOB_ID.fullmatch(job or ""):
            raise ValueError(f"not a job id: {job!r}")
        n = max(1, min(int(lines), 400))
        f = f"$HOME/.cache/mentat-jobs/{job}"
        cmd = (f"if [ -f {f}.exit ]; then echo \"__STATE done $(cat {f}.exit)\"; "
               f"elif [ -f {f}.pid ] && kill -0 \"$(cat {f}.pid)\" 2>/dev/null; then echo '__STATE running'; "
               f"else echo '__STATE gone'; fi; tail -n {n} {f}.log 2>/dev/null")
        out = self.remote_exec(host, cmd, timeout=30, track=False)
        first, _, rest = out.partition("\n")
        m = re.match(r"__STATE (done|running|gone)(?: (\d+))?", first)
        if not m:
            raise OSError(out[:300])
        return {"state": m.group(1), "exit": int(m.group(2)) if m.group(2) else None, "output": rest.strip()}

    def remote_read(self, host: str, path: str, start: int = 1, end: int = 200) -> str:
        s = max(1, int(start))
        e = max(s, int(end))
        cmd = f"sed -n '{s},{e}p' {shlex.quote(path)}"
        return self.remote_exec(host, cmd)

    def remote_write(self, host: str, path: str, content: str) -> str:
        b64 = base64.b64encode(content.encode("utf-8")).decode("ascii")
        qpath = shlex.quote(path)
        cmd = f"mkdir -p $(dirname {qpath}) && printf '%s' {shlex.quote(b64)} | base64 -d > {qpath}"
        return self.remote_exec(host, cmd, stoppable=False)  # a write cut in the middle would leave half a file
