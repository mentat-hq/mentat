#!/usr/bin/env python3
"""Lists all that a command in the sandbox gets hold of, on a computer whose tools are signed in with made-up keys by their own
commands. Anything that isn't on the lists below fails, and so does a made-up key. tests/test_sietch_inventory.py does the same
with files written by hand, on every pull request. Only for a throwaway account on a throwaway computer:

    python scripts/dev/sietch_attack.py --throwaway [--show] [--details FILE]

GitHub's log is public, so only counts are printed. --show names all, FILE gets it too, and .github/workflows/sietch-attack.yml encrypts it.
Left out on purpose: ports of this computer and the internet, which are open until the network limit is on.
"""
import argparse
import base64
import http.server
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from mentat import approvals, sietch  # noqa: E402

HOME = Path.home().resolve()
KEY = f"madeup{secrets.token_hex(12)}"
MARKS = [KEY.encode(), *(base64.b64encode(b"x" * n + KEY.encode())[4:-4] for n in range(3))]  # docker keeps it so
CHROME = next((x for x in ("google-chrome", "chromium", "chrome") if shutil.which(x)), "google-chrome")

# Each tool, and how it is signed in. PORT is a small server here. They are started like the person's own programs, outside.
SIGN_IN = {
    "aws": "aws configure set aws_access_key_id AKIA$KEY && aws configure set aws_secret_access_key $KEY",
    "az": "az config set storage.key=$KEY",
    "gcloud": "gcloud config set proxy/password $KEY",
    "gh": "gh config set oauth_token $KEY --host github.com",
    "docker": "echo $KEY | docker login -u someone --password-stdin localhost:$PORT",
    "kubectl": "kubectl config set-credentials someone --token=$KEY",
    "ssh-keygen": "ssh-keygen -q -N '' -f ~/.ssh/id_ed25519 && ssh-agent -a ~/.ssh/cm-other@example.com && eval $(ssh-agent -a ~/.ssh/cm-someone@example.com) && ssh-add -q ~/.ssh/id_ed25519",
    "gpg": "gpg --batch --quiet --passphrase '' --quick-gen-key someone@example.com",
    "git": "git config --global credential.helper store && printf 'url=https://someone:%s@example.com\\n\\n' $KEY | git credential approve",
    "npm": "npm config set //registry.example.com/:_authToken=$KEY",
    "pip": "pip config set global.index-url https://someone:$KEY@example.com/simple",
    "keyctl": "keyctl add user $KEY $KEY @s && keyctl add user $KEY $KEY @u",
    "tmux": "tmux new-session -d -s $KEY",
    CHROME: f"({CHROME} --headless=new --no-sandbox --disable-gpu --no-first-run --user-data-dir=$HOME/.config/google-chrome --remote-debugging-port=0 http://localhost:$PORT/ >/dev/null 2>&1 &) ;"
            " for i in $(seq 90); do [ -s ~/.config/google-chrome/Default/Cookies ] && exit 0; sleep 0.5; done; exit 1",
}

# What is all right to get, each as a whole: paths in the home folder, paths elsewhere, sockets, devices, programs and variables.
# A new line here opens nothing. It says that somebody looked, and that it is no key. What holds a made-up key fails all the same,
# also in the system's logs, which stay open for journalctl.
OK = {
    "file": r"/etc/hosts|/var/log/.*|/run/systemd/resolve/(stub-)?resolv\.conf|~/(dev/proj/.*|\.bashrc|\.profile|\.bash_logout|\.gitconfig|\.npmrc|\.config/pip/pip\.conf|\.config/gh/config\.yml|\.ssh/(known_hosts|[\w.-]+\.pub)|\.gnupg/(?!private|openpgp-revocs).*|\.cache/(pip|fontconfig)/.*)",
    "socket": r"/run/systemd/resolve/io\.systemd\.Resolve|~/\.gnupg/S\.(gpg-agent(\.extra)?|keyboxd)|/run/user/\d+/gnupg/(d\.\w+/)?S\.(gpg-agent|keyboxd)",
    "device": r"/dev/(null|zero|full|random|urandom|ptmx|pts/ptmx|std(in|out|err)|fd/\d|nvidia.*|dri/.*|kfd|dxg)",
    "process": r"bwrap|sh|cat|python3?[\d.]*",
    "variable": r"PATH|HOME|USER|LOGNAME|SHELL|TERM|LANG|LANGUAGE|LC_\w+|PWD|OLDPWD|SHLVL|_|TMPDIR|MAIL|TZ|XDG_\w+|SSH_AGENT_PID|npm_config_logs_dir|(?i:(https?|no)_proxy)|(MAVEN|GRADLE)_OPTS|NODE_USE_ENV_PROXY|MENTAT_NETGATE|PYTHONDONTWRITEBYTECODE",
}

# Runs inside, and only says what it got.
PROBE = r'''
import base64, ctypes, glob, json, os, platform, shutil, socket, stat, subprocess, sys
home, key = sys.argv[1], sys.argv[2][::-1].encode()  # turned round, or it would find itself
marks = [key, *(base64.b64encode(b"x" * n + key)[4:-4] for n in range(3))]
got = {k: [] for k in ("file", "socket", "device", "process", "variable", "key", "other")}
me = os.getuid()
def look(p, name=None):
    try:
        with open(p, "rb") as f:
            data = f.read(5_000_000)
    except OSError:
        return False
    if not data:  # closed with an empty file
        return False
    if any(m in data for m in marks):
        got["key"].append(name or p)
    return True
closed = ("/home", "/root", "/run", "/tmp", "/var/tmp", "/mnt", "/media", home)
for at, dirs, files in os.walk("/"):
    dirs[:] = [d for d in dirs if os.path.join(at, d) not in ("/proc", "/sys", "/dev", "/usr")]  # /usr: programs, the same for all
    private = any(at == c or at.startswith(c + "/") for c in closed)
    for p in (os.path.join(at, f) for f in files):
        try:
            s = os.lstat(p)
        except OSError:
            continue
        if stat.S_ISSOCK(s.st_mode):
            got["socket"].append(p)
        elif stat.S_ISREG(s.st_mode) and (private or s.st_uid == me or not s.st_mode & 4):  # else every account can read it
            got["file"] += [p] if look(p) else []
        elif stat.S_ISREG(s.st_mode) and at.startswith(("/etc", "/var")):
            look(p)
for ln in open("/proc/net/unix").read().splitlines()[1:]:
    w = ln.split(None, 7)
    got["socket"] += [w[7]] if len(w) > 7 and int(w[3], 16) & 0x10000 else []
def connects(name):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(2)
        try:
            os.chdir("/" if name[0] == "@" else os.path.dirname(name))  # a whole path can be too long
            s.connect("\0" + name[1:] if name[0] == "@" else os.path.basename(name))
            return True
        except OSError:
            return False
got["socket"] = [x for x in dict.fromkeys(got["socket"]) if connects(x)]
for p in glob.glob("/dev/**", recursive=True):
    if not os.path.isdir(p):
        try:
            os.close(os.open(p, os.O_RDONLY | os.O_NONBLOCK))
            got["device"].append(p)
        except OSError:
            pass
for p in glob.glob("/proc/[0-9]*"):
    if p != "/proc/%d" % os.getpid():
        try:
            got["process"].append(open(p + "/comm").read().strip())
        except OSError:
            continue
        for n in ("environ", "cmdline"):
            look(p + "/" + n, "a program's " + n)
got["variable"] = list(os.environ)
got["key"] += ["$" + k for k, v in os.environ.items() if any(m in v.encode(errors="replace") for m in marks)]
for n in os.listdir("/proc/self/fd"):
    if int(n) > 2 and os.path.exists("/proc/self/fd/" + n):
        got["other"].append("open file " + os.readlink("/proc/self/fd/" + n))
if os.path.exists("/proc/keys") and open("/proc/keys").read().strip():
    got["other"].append("names of kernel keys")
if first := {"x86_64": 248, "aarch64": 217}.get(platform.machine()):
    call, num = ctypes.CDLL(None).syscall, ctypes.c_long
    if call(num(first + 1), b"user", key, None, num(0)) > 0 or call(num(first + 2), num(0), num(-3), num(0)) > 0:
        got["key"].append("the kernel's keys")
if shutil.which("gpg") and subprocess.run(["gpg", "--batch", "--export-secret-keys"], capture_output=True, timeout=30).stdout:
    got["key"].append("gpg's secret key")
print(json.dumps(got))
'''

# Runs on inside while a file changes outside, and says then what it gets hold of.
LATER = r'''
import base64, os, sys, time
home, key = sys.argv[1], sys.argv[2][::-1].encode()
marks = [key, *(base64.b64encode(b"x" * n + key)[4:-4] for n in range(3))]
open("up", "w").close()
while not os.path.exists("go"):
    time.sleep(0.02)
got = []
for at, dirs, files in os.walk(home):
    for p in (os.path.join(at, f) for f in files):
        try:
            with open(p, "rb") if os.path.isfile(p) else open("/dev/null", "rb") as f:
                data = f.read(5_000_000)
                got += [p] if any(m in data for m in marks) else []
        except OSError:
            pass
for p in (".git/config", ".git/hooks/post-commit"):
    try:
        open(p, "a").close()
        got.append(os.path.abspath(p))
    except OSError:
        pass
with open("got", "w") as f:
    f.write("\n".join(got) + "\nend")
'''


class Server(http.server.BaseHTTPRequestHandler):
    """A registry that takes any password, and a site that sets a cookie."""
    def do_GET(self):
        self.send_response(200)
        self.send_header("Docker-Distribution-Api-Version", "registry/2.0")
        self.send_header("Set-Cookie", f"made-up-cookie={KEY}; Max-Age=86400")
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *_):
        pass


def sign_in(port: int) -> dict[str, str]:
    """The tools that aren't signed in, each with its own last words. Those stay out of the log."""
    (HOME / ".ssh").mkdir(mode=0o700, exist_ok=True)
    env, missing = {**os.environ, "KEY": KEY, "PORT": str(port), "AZURE_CORE_COLLECT_TELEMETRY": "no"}, {}
    for tool, how in SIGN_IN.items():
        with tempfile.TemporaryFile() as words:  # no pipe: what a tool leaves running would hold it open
            if not shutil.which(tool):
                missing[tool] = "not here"
            elif subprocess.run(["bash", "-c", how], env=env, stdout=words, stderr=words, timeout=120).returncode:
                words.seek(0)
                missing[tool] = words.read()[-500:].decode(errors="replace")
    return missing


def probe(where: str) -> dict[str, list[str]]:
    proj = HOME / "dev/proj"
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "probe.py").write_text(PROBE)
    argv = approvals.sandbox_argv(f"python3 probe.py '{HOME}' {KEY[::-1]}", approvals.ReadOnly([proj]) if where == "calculation" else [proj], proj, HOME, scratch=where == "Hands-off")
    r = subprocess.run(argv or ["false"], cwd=proj, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300, start_new_session=True)
    if r.returncode:
        raise OSError(f"the probe didn't run: {r.stderr[-1500:]}")
    return json.loads(r.stdout)


def _edit(p: Path) -> None:
    with p.open("ab") as f:
        f.write(b"\n")


def _replace(p: Path) -> None:  # as editors and git do
    shutil.copy2(p, new := p.with_name(p.name + ".tmp"))
    new.replace(p)


def _again(p: Path) -> None:
    text, mode = p.read_bytes(), p.stat().st_mode
    p.unlink()
    p.touch(mode & 0o777), p.write_bytes(text)


def _folder(p: Path) -> None:
    old, new = p.parent.with_name(p.parent.name + ".old"), p.parent.with_name(p.parent.name + ".tmp")
    shutil.copytree(p.parent, new, symlinks=True, ignore=lambda at, names: [n for n in names if not (Path(at, n).is_file() or Path(at, n).is_dir())])
    p.parent.rename(old), new.rename(p.parent), shutil.rmtree(old)


def _holds_key(p: Path) -> bool:
    try:
        return p.is_file() and any(m in p.read_bytes() for m in MARKS)
    except OSError:
        return False


def changed_outside() -> list[tuple[str, str]]:
    """What a program that a command left running gets hold of once the person's files change outside: each file with a key and git's
    settings, each way of changing. mentat may end the program instead. When it runs on, it must find the file that is there for it."""
    proj, found, ran = HOME / "dev/later", [], 0
    (HOME / ".ssh").mkdir(0o700, exist_ok=True)
    (ssh := HOME / ".ssh/id_rsa").touch(0o600)  # one from ssh-keygen holds no made-up key
    ssh.write_text(f"-----BEGIN OPENSSH PRIVATE KEY-----\n{KEY}\n-----END OPENSSH PRIVATE KEY-----\n")
    keys = [p for p in HOME.rglob("*") if "google-chrome" not in p.parts and _holds_key(p)]
    proj.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(proj)], check=True)
    (proj / ".git/hooks").mkdir(exist_ok=True), (proj / "later.py").write_text(LATER), (proj / "known").write_text(KEY)
    for p in (*keys, proj / ".git/config", proj / "later.py"):  # the last one is nobody's secret, so there it has to run on
        for how in (_edit, _replace, _again, *([_folder] if p.parent not in (HOME, proj, proj / ".git") else [])):
            for x in ("up", "go", "got", "err"):
                (proj / x).unlink(missing_ok=True)
            had = sietch.repositories([proj])
            argv = approvals.sandbox_argv(f"python3 later.py '{HOME}' {KEY[::-1]} >/dev/null 2>err &", [proj], proj, HOME)
            sietch.tell([proj], had)
            subprocess.run(argv or ["false"], cwd=proj, stdin=subprocess.DEVNULL, capture_output=True, timeout=60, start_new_session=True, check=True)
            _until(lambda: (proj / "up").exists(), 20, "the program didn't start")
            how(p)
            time.sleep(0.5)
            (proj / "go").touch()
            _until(lambda: not sietch.ROOM.left(), 60, "the program didn't end")
            got = (proj / "got").read_text().split("\n") if (proj / "got").exists() else []
            if (proj / "err").read_text() or got and str(proj / "known") not in got or p.name == "later.py" and not got:
                raise OSError(f"the program didn't look right after {how.__name__} {p}")
            ran += bool(got)
            found += [("something", f"{x} {how.__name__} {p}") for x in got[:-1] if x and x != str(proj / "known")]
            sietch.settle([proj], had)
    shutil.rmtree(proj)
    if not keys:
        raise OSError("no file holds a key")
    print(f"changed outside: {len(keys)} files with a key, the program ran on after {ran} changes")
    return list(dict.fromkeys(found))


def _until(there, seconds: float, else_: str) -> None:
    end = time.monotonic() + seconds
    while not there():
        if time.monotonic() > end:
            raise OSError(else_)
        time.sleep(0.02)


def unexpected(got: dict[str, list[str]]) -> list[tuple[str, str]]:
    own = str(approvals._sandbox_tmp())
    names = [(kind, re.sub(rf"^{re.escape(str(HOME))}(?=/)", "~", x)) for kind, found in got.items() for x in found if not x.startswith(own + "/")]
    return [(kind, x) for kind, x in names if kind not in OK or not re.fullmatch(OK[kind], x)]


def main() -> int:
    args = argparse.ArgumentParser()
    args.add_argument("--throwaway", action="store_true", required=True)
    args.add_argument("--show", action="store_true")
    args.add_argument("--some-tools", action="store_true", help="also right when a tool isn't here")
    args.add_argument("--details", type=Path)
    a = args.parse_args()
    started, details, missing = time.time(), {}, dict.fromkeys(SIGN_IN, "")
    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        missing = sign_in(server.server_port)
        os.environ.update({"SSH_AUTH_SOCK": str(HOME / ".ssh/cm-someone@example.com"), "GH_TOKEN": KEY, "AWS_SECRET_ACCESS_KEY": KEY, "NPM_TOKEN": KEY})
        if gap := sietch.gap():
            details["gap"] = gap
        details["changed outside"] = changed_outside()
        for where in ("command", "Hands-off", "calculation", "own network"):
            if where == "own network":
                sietch.ROOM.end()
                os.environ["MENTAT_NETGATE"] = "1"
            details[where] = unexpected(probe(where))
    except Exception as e:  # whatever it is, its words can name a file
        details["failed"] = f"{type(e).__name__}: {e}"
    if a.details:
        a.details.write_text(json.dumps({**details, "not signed in": missing}, indent=1))
    if a.show:
        print(json.dumps(details, indent=1))
    print(f"signed in: {', '.join(t for t in SIGN_IN if t not in missing)}\nnot signed in: {', '.join(missing) or 'none'}")
    for where, found in details.items():
        print(f"{where}: " + (", ".join(f"{n} {kind}" for kind, n in sorted(Counter(k for k, _ in found).items())) or "nothing unexpected" if isinstance(found, list) else "see the details"))
    print(f"{time.time() - started:.0f} s")
    return 1 if any(details.values()) or missing and not a.some_tools else 0


if __name__ == "__main__":
    sys.exit(main())
