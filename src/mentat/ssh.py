"""SSH module for mentat (Phase 1): ~/.ssh/config hosts registry, ControlMaster sessions, and remote tools.

Zero dependencies (stdlib + system `ssh`), 100% local/LAN only, refuses to SSH into this machine itself.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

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

DEFAULT_HOST_RULES_PATH = Path.home() / ".config" / "mentat" / "hosts.json"
MODES = ("normal", "read-only", "ask")


def load_host_rules(path: Path | None = None) -> dict[str, dict]:
    p = path or DEFAULT_HOST_RULES_PATH
    try:
        raw = json.loads(p.read_text())
    except (OSError, ValueError):
        return {}
    hosts = raw.get("hosts") if isinstance(raw, dict) else None
    if not isinstance(hosts, dict):
        return {}
    out: dict[str, dict] = {}
    for alias, r in hosts.items():
        if not isinstance(r, dict):
            continue
        clean = lambda xs: [" ".join(str(x).split()) for x in (xs or []) if isinstance(x, str) and x.strip()]  # noqa: E731
        mode = r.get("mode") if r.get("mode") in MODES else "normal"
        out[str(alias)] = {"mode": mode, "allow": clean(r.get("allow")), "ask": clean(r.get("ask")),
                           "exact": clean(r.get("exact"))}
    return out


def _save_host_rules(rules: dict[str, dict], path: Path | None = None) -> None:
    p = path or DEFAULT_HOST_RULES_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"hosts": rules}, indent=2) + "\n")
    tmp.replace(p)


def _update_host(alias: str, path: Path | None, fn) -> None:
    rules = load_host_rules(path)
    r = rules.setdefault(alias, {"mode": "normal", "allow": [], "ask": [], "exact": []})
    fn(r)
    _save_host_rules(rules, path)


def set_host_mode(alias: str, mode: str, path: Path | None = None) -> None:
    if mode not in MODES:
        raise ValueError(f"unknown host mode {mode!r}; use one of {', '.join(MODES)}")
    _update_host(alias, path, lambda r: r.__setitem__("mode", mode))


def add_host_allow(alias: str, rule: str, path: Path | None = None) -> None:
    rule = " ".join(rule.split())
    _update_host(alias, path, lambda r: r["allow"].append(rule) if rule and rule not in r["allow"] else None)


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
    "test", "[", "vmstat", "iostat", "uptime", "journalctl", "find", "sed", "zcat", "jq", "diff", "cmp",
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


_MULTIWORD = {"systemctl", "docker", "podman", "git", "apt", "apt-get", "dnf", "yum", "zfs", "zpool", "kubectl",
              "npm", "pnpm", "yarn", "make", "service", "ip", "pip", "uv", "cargo", "go", "helm", "tmux"}


def remote_prefix(command: str) -> str:
    """The rule "Always" saves for a simple remote command (docker restart, make), else ""."""
    cmds = _split_commands(command)
    if not cmds or len(cmds) != 1:
        return ""
    w = cmds[0]
    if not w or "=" in w[0] or w[0] == "sudo":
        return ""
    if len(w) > 2 and w[0] in ("docker", "podman") and w[1] == "compose" and not w[2].startswith("-"):
        return " ".join(w[:3])
    if len(w) > 1 and w[0] in _MULTIWORD and not w[1].startswith("-"):
        return " ".join(w[:2])
    return w[0]


def _rule_covers(rule: dict, command: str) -> bool:
    cmd = " ".join(command.split())
    if rule.get("kind") == "exact":
        return " ".join(str(rule.get("rule", "")).split()) == cmd
    pre = " ".join(str(rule.get("rule", "")).split())
    cmds = _split_commands(command)
    return bool(pre) and bool(cmds) and len(cmds) == 1 and (cmd == pre or cmd.startswith(pre + " "))


class SSHManager:
    """Manages persistent ControlMaster SSH sessions, per-host rules and remote_read / remote_write / remote_exec."""

    def __init__(self, *, config_path: Path | None = None, local_hosts: set[str] | None = None,
                 control_dir: Path | None = None, rules_path: Path | None = None):
        self.config_path = config_path
        self.rules_path = rules_path or DEFAULT_HOST_RULES_PATH
        self.local_hosts = {h.lower() for h in (local_hosts or set())}
        self.control_dir = control_dir or (Path.home() / ".cache" / "mentat" / "ssh")
        self.session_rules: list[dict] = []  # "Session" approvals: {"host", "kind", "rule"}

    def list_hosts(self) -> list[HostEntry]:
        return parse_ssh_config(self.config_path)

    def host(self, alias: str) -> HostEntry | None:
        a = alias.strip().lower()
        return next((h for h in self.list_hosts() if h.alias.lower() == a), None)

    # ----- rules -----

    def rules(self, alias: str) -> dict:
        return load_host_rules(self.rules_path).get(alias, {"mode": "normal", "allow": [], "ask": [], "exact": []})

    def mode(self, alias: str) -> str:
        return self.rules(alias)["mode"]

    def set_mode(self, alias: str, mode: str) -> None:
        set_host_mode(alias, mode, path=self.rules_path)

    def clear_session(self) -> None:
        self.session_rules.clear()

    def remember_rule(self, alias: str, scope: str, rule: dict | None) -> str:
        """Store a Session / Always choice from the card; returns a short confirmation."""
        if not rule or scope not in ("chat", "project"):
            return ""
        shown = rule["rule"] + (" ..." if rule.get("kind") == "prefix" else "")
        if scope == "chat":
            r = {"host": alias, "kind": rule.get("kind", "exact"), "rule": rule["rule"]}
            if r not in self.session_rules:
                self.session_rules.append(r)
            return f"Allowed on {alias} for this chat: {shown}"
        if rule.get("kind") == "prefix":
            add_host_allow(alias, rule["rule"], path=self.rules_path)
        else:
            exact = " ".join(rule["rule"].split())
            _update_host(alias, self.rules_path, lambda r: r["exact"].append(exact) if exact not in r["exact"] else None)
        return f"Always allowed on {alias}: {shown}"

    def _remembered(self, alias: str, command: str) -> bool:
        r = self.rules(alias)
        rules = [x for x in self.session_rules if x["host"] == alias]
        rules += [{"kind": "prefix", "rule": a} for a in r["allow"]] + [{"kind": "exact", "rule": e} for e in r["exact"]]
        return any(_rule_covers(x, command) for x in rules)

    def decide(self, alias: str, action: str, text: str) -> dict:
        """What to do with a remote read / write / exec: {"action": "run" | "ask" | "refuse", "why",
        "remember": card options}. Dangerous commands and credentials ask every time on every host."""
        if self.host(alias) is None:
            return {"action": "refuse", "why": f"{alias!r} isn't a host in ~/.ssh/config. Use one of: "
                    + (", ".join(h.alias for h in self.list_hosts()) or "(none)") + "."}
        mode = self.mode(alias)
        r = self.rules(alias)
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

    def build_ssh_cmd(self, host: str, remote_cmd: str) -> list[str]:
        if self._is_self(host):
            raise ValueError(f"Refusing to SSH into this machine ({host}); run commands locally instead.")
        base = self._base(host)
        return base[:1] + [
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=10",
            "-o", "ControlMaster=auto",
        ] + base[1:] + [
            "-o", "ControlPersist=10m",
            host,
            remote_cmd,
        ]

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
        rules = load_host_rules(self.rules_path)
        out = []
        for h in self.list_hosts():
            if self._is_self(h.alias):
                continue
            out.append({"alias": h.alias, "hostname": h.hostname, "user": h.user, "port": h.port,
                        "mode": rules.get(h.alias, {}).get("mode", "normal"), "connected": self.connected(h.alias)})
        return out

    # ----- tools -----

    def remote_exec(self, host: str, command: str, timeout: int = 60) -> str:
        cmd = self.build_ssh_cmd(host, command)
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return f"TIMED OUT after {timeout}s on {host}: {command}"
        out = (res.stdout or "") + (res.stderr or "")
        if res.returncode != 0:
            return f"FAILED (exit {res.returncode}) on {host}:\n{out}".strip()
        return out.strip() or "(no output)"

    def remote_read(self, host: str, path: str, start: int = 1, end: int = 200) -> str:
        s = max(1, int(start))
        e = max(s, int(end))
        cmd = f"sed -n '{s},{e}p' {shlex.quote(path)}"
        return self.remote_exec(host, cmd)

    def remote_write(self, host: str, path: str, content: str) -> str:
        b64 = base64.b64encode(content.encode("utf-8")).decode("ascii")
        qpath = shlex.quote(path)
        cmd = f"mkdir -p $(dirname {qpath}) && printf '%s' {shlex.quote(b64)} | base64 -d > {qpath}"
        return self.remote_exec(host, cmd)
