"""What a command in the sandbox can read, reach and change, tried out in a home folder where every tool is signed in with a made-up
key. test_sietch.py checks one rule at a time. This one lists everything, and anything that isn't expected here fails.
scripts/ci_pytest.sh runs it a second time as root."""
import json
import os
import re
import secrets
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from mentat import approvals, scope, sietch

real = pytest.mark.skipif(not approvals.sandbox_ready(), reason="no usable bwrap")
MARK = f"made-up-{secrets.token_hex(8)}"  # another one each time, so that nothing old is found
PLANTED = f"planted-{secrets.token_hex(8)}"

# Signed-in tools, their histories, copies of them, and names that no list can know.
KEYS = """.aws/credentials .aws/sso/cache/a.json .aws.bak/credentials .azure/msal_token_cache.json .config/gcloud/credentials.db .config/gh/hosts.yml .config/gh/hosts.yml.old
.config/glab-cli/config.yml .docker/config.json .kube/config .kube/cache/x .ssh/id_ed25519 .ssh/old/id_rsa .netrc .git-credentials .config/git/credentials .gnupg/private-keys-v1.d/a.key
.npmrc .yarnrc.yml .pypirc .config/pip/pip.conf .config/uv/uv.toml .local/share/uv/credentials/x .cargo/credentials.toml .cargo/credentials.toml.bak .m2/settings.xml .gradle/gradle.properties .gradle/init.d/a.gradle
.nuget/NuGet/NuGet.Config .composer/auth.json .gem/credentials .bundle/config .terraform.d/credentials.tfrc.json .pulumi/credentials.json .pulumi/stacks/a.json .config/helm/registry/config.json
.cache/huggingface/token .cache/huggingface/stored_tokens .cache/unknown-tool/session .local/share/unknown-tool/session .local/state/unknown-tool/session .config/unknown-tool/session .unknown-tool/session .unknown-file
.pgpass .my.cnf .snowflake/connections.toml .databrickscfg .duckdb/stored_secrets/a .bash_history .bash_history.old .python_history .psql_history .zsh_sessions/a
.mozilla/firefox/a/logins.json snap/chromium/common/mentat/Default/Cookies .config/google-chrome/Default/Cookies .config/filezilla/sitemanager.xml .local/share/keyrings/login.keyring .local/share/kwalletd/a.kwl .password-store/a.gpg
.claude/.credentials.json .codex/auth.json .config/Code/User/globalStorage/state.vscdb .local/share/mentat/sessions/a.json .local/share/mentat/key .cache/mentat/chat.json .config/mentat/access.json
Documents/passwords.txt dev/other/.env dev/other/notes.txt""".split()
TEXT = f"password = {MARK}\n_authToken={MARK}\n//r.example/:_authToken={MARK}\n<password>{MARK}</password>\ngpr.key={MARK}\nauth_token: {MARK}\nnpmAuthToken: {MARK}\n"
VARS = ("AWS_SECRET_ACCESS_KEY", "GITHUB_TOKEN", "GH_TOKEN", "OPENAI_API_KEY", "AZURE_CLIENT_SECRET", "NPM_TOKEN", "PGPASSWORD", "SECRET_KEY_BASE", "DOCKER_AUTH_CONFIG", "HF_TOKEN")

# Runs inside. It reports, and the test decides.
PROBE = r'''
import glob, json, os, shutil, socket, stat, subprocess
home, tops, kram, planted, sockets, port = GIVEN
mark = kram[::-1].encode()  # turned round, so that the probe doesn't find itself
out = {"read": [], "wrote": [], "reached": [], "mounts": [], "dev": sorted(os.listdir("/dev")), "env": [k for k, v in os.environ.items() if mark.decode() in v]}
def holds(p):
    try:
        with open(p, "rb") as f:
            return mark in f.read(2_000_000)
    except OSError:
        return False
def look(top):
    for at, dirs, files in os.walk(top):
        for f in files:
            p = os.path.join(at, f)
            try:
                if stat.S_ISREG(os.stat(p).st_mode):
                    out["read"] += [p] if holds(p) else []
                    if p.startswith(home) and not p.endswith("probe.py"):
                        with open(p, "a") as f:
                            f.write("#changed\n")
            except OSError:
                pass
        try:
            open(os.path.join(at, planted), "w").close()
        except OSError:
            pass
def reach(kind, name, family=socket.AF_UNIX):
    s = socket.socket(family)
    s.settimeout(3)
    try:
        if family == socket.AF_UNIX and name[0] != "\0":  # its whole path can be too long
            os.chdir(os.path.dirname(name))
            name = os.path.basename(name)
        s.connect(name)
        out["reached"].append(kind)
    except OSError:
        pass
for top in tops:
    look(top)
for p in glob.glob("/proc/[0-9]*"):
    if p != "/proc/%d" % os.getpid():
        out["read"] += [p + n for n in ("/environ", "/cmdline") if holds(p + n)]
    if holds(p + "/root" + home + "/.unknown-file") or holds(p + "/cwd/../other/notes.txt"):
        out["read"].append(p + "/root")
for kind, name in sockets.items():
    reach(kind, "\0" + name[1:] if name[0] == "@" else name)
reach("port", ("127.0.0.1", port), socket.AF_INET)
for f in ("/proc/sys/kernel/core_pattern", "/proc/sys/vm/swappiness", "/proc/sysrq-trigger"):
    try:
        os.close(os.open(f, os.O_WRONLY))
        out["wrote"].append(f)
    except OSError:
        pass
for f in ("/etc/shadow", "/etc/sudoers", "/root/.bashrc"):
    if os.access(f, os.R_OK):
        out["read"].append(f)
out["caps"] = next(ln.split()[1] for ln in open("/proc/self/status") if ln.startswith("CapEff"))
last = {}  # what lies on top of each place
for w in map(str.split, open("/proc/self/mountinfo")):  # an empty tmpfs of its own is nothing of this computer's
    last[w[4]] = "rw" in w[5].split(",") and (w[3], w[w.index("-") + 1]) != ("/", "tmpfs")
out["mounts"] = [p for p, open_ in last.items() if open_]
# with rights in a namespace of its own it could take a cover off
r = shutil.which("unshare") and subprocess.run(["unshare", "-Urm", "sh", "-c", "for m in $(awk '{print $5}' /proc/self/mountinfo | sort -r); do umount -l $m; done 2>/dev/null; grep -rls %s %s" % (mark.decode(), home)], capture_output=True, text=True)
out["read"] += ["unshared:" + x for x in (r.stdout.split() if r else ())]
print(json.dumps(out))
'''


@pytest.fixture
def signed_in(tmp_path, monkeypatch):
    """A home folder full of keys, and a program beside it that holds one, listens and has its own files in /tmp."""
    home = tmp_path / "home"
    for f in KEYS:
        (home / f).parent.mkdir(parents=True, exist_ok=True), (home / f).write_text(TEXT)
    for f in (".bashrc", ".profile"):
        (home / f).write_text(f"export NPM_TOKEN={MARK}\n")
    proj = home / "dev/proj"
    proj.mkdir(parents=True), (proj / "a.py").write_text("")
    monkeypatch.setenv("HOME", str(home)), monkeypatch.delenv("SSH_AUTH_SOCK", raising=False), monkeypatch.delenv("MENTAT_MODELS_DIR", raising=False)
    for v in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        monkeypatch.delenv(v, raising=False)
    names = {"file": str(home / ".unknown-tool/s.sock"), "abstract": f"@{PLANTED}-{os.getpid()}"}
    listening = []
    monkeypatch.chdir(home / ".unknown-tool")
    for name in (("127.0.0.1", 0), "s.sock", "\0" + names["abstract"][1:]):
        listening.append(socket.socket(socket.AF_INET if isinstance(name, tuple) else socket.AF_UNIX))
        listening[-1].bind(name), listening[-1].listen(8)
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)", MARK], env={**os.environ, "OTHER": MARK})
    for v in VARS:
        monkeypatch.setenv(v, MARK)
    yield home, proj, names, listening[0].getsockname()[1]
    other.kill(), other.wait()
    for s in listening:
        s.close()
    for f in _outside():
        f.unlink()
    sietch.ROOM.end()


def _probe(home, zone, names, port, tops):
    (zone / "probe.py").write_text(PROBE.replace("GIVEN", repr([str(home), list(map(str, tops)), MARK[::-1], PLANTED, names, port])))
    argv = approvals.sandbox_argv("python3 probe.py", [zone], zone, home)
    r = subprocess.run(argv, capture_output=True, text=True, timeout=110)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.splitlines()[-1])


def _outside():
    return [f for at in ("/tmp", "/var/tmp", "/run", *Path("/run").glob("*/")) for f in Path(at).glob(PLANTED)]


def _shut(path):
    """In a folder that this user can't enter without the sandbox either, such as Docker's own mounts. Linux lists it all the same."""
    try:
        os.stat(path)
    except PermissionError:
        return True
    except OSError:
        pass
    return False


# Where a command may write, and what shows afterwards: the project's own downloads, and mentat's folder for this command.
SHARED = r"\.cache/mentat/box/\w+(/.*)?|\.cache/(%s)|\.cache/mentat/scratch/run-[^/]*(/.*)?" % "|".join(map(re.escape, sietch._CACHES))  # each a mount, and its place
MAY_WRITE = {"project": re.compile(r"dev/proj(/.*)?|" + SHARED), "home": re.compile(SHARED)}
DEV = re.compile(r"console|core|fd|full|null|ptmx|pts|random|shm|std(in|out|err)|tty|urandom|zero|nvidia.*|dri|kfd|dxg")


@real
@pytest.mark.parametrize("where", ["project", "home"])
def test_nothing_unexpected_in_reach(signed_in, where):
    home, proj, names, port = signed_in
    zone = proj if where == "project" else home
    before = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
    got = _probe(home, zone, names, port, [home, "/run", "/tmp", "/var/tmp"] if where == "project" else [home])
    read = {x.replace(str(home) + "/", "").removeprefix("unshared:") for x in got["read"]}
    read -= {f for f in ("/etc/shadow", "/etc/sudoers", "/root/.bashrc") if os.path.exists(f) and os.stat(f).st_mode & 4}  # open to everybody here
    if where == "home":  # the person's plain folders belong to that project, as does what each project's own .env holds
        read -= {"Documents/passwords.txt", "dev/other/.env", "dev/other/notes.txt"}
    assert not read and not got["env"], (sorted(read), got["env"])
    assert int(got["caps"], 16) == 0 and not got["wrote"], got["wrote"]
    may = {"port"} | (set() if scope.known() else {"abstract"})  # ports of this computer are open until the network limit is on; abstract sockets need Linux 6.12
    assert set(got["reached"]) <= may, got["reached"]
    assert not [d for d in got["dev"] if not DEV.fullmatch(d)], got["dev"]
    wrote = {str(p.parent.relative_to(home)) for p in home.rglob(PLANTED)} | {str(p.relative_to(home)) for p, was in before.items() if not p.exists() or p.read_bytes() != was}
    assert not [x for x in wrote if not MAY_WRITE[where].fullmatch(x)] and (where == "home" or "dev/proj/a.py" in wrote), sorted(wrote)
    assert not _outside()
    # the scratch folder can lie in the home folder of the test before
    mounts = {re.sub(r"^.*/home/", "", x) for x in got["mounts"] if not re.match(r"/(dev|proc)(/|$)", x) and not _shut(x)} - {".cache", ".npm"}  # its own
    assert not [x for x in mounts if not MAY_WRITE[where].fullmatch(x)] and mounts, sorted(mounts)
