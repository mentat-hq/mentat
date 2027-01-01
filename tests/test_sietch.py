"""What a command in the sandbox can see (sietch.py). The runs are real; home is a made-up one."""
import base64
import contextlib
import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

from mentat import access as access_mod, agent, approvals, sietch, signin, skipped

real = pytest.mark.skipif(not approvals.sandbox_ready(), reason="no usable bwrap")


@pytest.fixture
def place(tmp_path, monkeypatch):
    home = tmp_path / "home"
    for f, text in {"dev/proj/a.py": "", "dev/other/.env": "K=1", "dev/other/plan.csv": "42", "Documents/yield.csv": "93.4", ".ssh/id_test": "k",
                    ".config/gh/hosts.yml": "oauth_token: t", ".config/ruff/ruff.toml": "x", ".aws/credentials": "k", ".bash_history": "h", ".local/bin/tool": "",
                    ".cargo/bin/x": "", ".cache/x": "", ".cache/mentat/chat.json": "c", ".cache/mentat/gpu-run.sh": "g", ".local/share/mentat-web/x": "w",
                    ".config/Code/User/x": "e", ".claude/x": "c", "dev/other/deep/.env": "K=2"}.items():
        (home / f).parent.mkdir(parents=True, exist_ok=True)
        (home / f).write_text(text)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("SSH_AUTH_SOCK", raising=False)
    monkeypatch.delenv("MENTAT_MODELS_DIR", raising=False)  # in /tmp, so all of pytest's folders would be looked through
    return home, home / "dev/proj"


def run(place, command, keep=()):
    home, proj = place
    had = sietch.repositories([proj])
    r = subprocess.run(approvals.sandbox_argv(command, [proj], proj, home, keep=list(keep)), capture_output=True, text=True, timeout=30)
    sietch.settle([proj], had)  # as run_command does
    return r.returncode, r.stdout + r.stderr


@real
def test_other_folders_and_private_files_are_not_there(place):
    for f in ("dev/other/plan.csv", "Documents/yield.csv", ".bash_history", ".cache/mentat/chat.json", ".local/share/mentat-web/x", ".config/Code/User/x", ".claude/x"):
        code, out = run(place, f"python3 -c \"print(open('{place[0]}/{f}').read() or 1/0)\"")
        assert code, (f, out)
    assert run(place, "cat ~/.config/ruff/ruff.toml && ls ~/.local/bin/tool ~/.cargo/bin/x && touch b.py ~/.cache/y")[0] == 0


@real
def test_a_folder_of_services_opens_empty(place, tmp_path, monkeypatch):
    home, proj = place
    at = tmp_path / "services"
    (at / "a/run").mkdir(parents=True), (at / "a/run/list").write_text("x")
    command = f"ls {at}/a/run"
    assert run(place, command)[0] == 0
    monkeypatch.setattr(sietch, "_SERVICES", (*sietch._SERVICES, str(at))), monkeypatch.setattr(sietch, "_BASES", (*sietch._BASES, str(at)))
    assert run(place, command)[0] and not sietch.named(command, proj, home), "also when a command names it"
    assert {"/run", "/var/snap", "/var/lib/lxd", "/var/lib/incus"} <= set(sietch._BASES)


@real
@pytest.mark.parametrize("modes", [True, False])  # False: a bwrap from before 0.5
def test_settings_folders_are_the_sandboxs_own(place, modes, monkeypatch):
    home, proj = place
    names = (".ssh/id_test", ".ssh/id_new", ".ssh/work/id_new", ".cargo/credentials.toml", ".config/pip/pip.conf", ".config/gh/hosts.yml", ".bashrc", ".npmrc", "dotfiles/keys/id_new", ".ssh/keys/id_new", "cfg/pip/pip.conf", ".profile")
    monkeypatch.setattr(sietch, "_has_modes", lambda: modes), monkeypatch.setenv("XDG_CONFIG_HOME", str(home / "cfg"))
    for f in ("dotfiles/keys/config", "cfg/pip/readme", *(f".ssh/{n}.pub" for n in range(320)), ".ssh/work/config", ".ssh/known_hosts", ".config/pip/readme", ".bashrc", ".npmrc", ".profile"):
        (home / f).parent.mkdir(parents=True, exist_ok=True), (home / f).write_text("a=1\n")
    (home / ".ssh").chmod(0o700), (home / ".ssh/link").symlink_to("known_hosts"), (home / ".ssh/keys").symlink_to(home / "dotfiles/keys")
    look = f"while ! [ -e go ]; do sleep 0.05; done; cd ~; cat {' '.join(names)}; cat .ssh/link .ssh/keys/config cfg/pip/readme; stat -c %a .ssh; touch .ssh/x || echo closed"
    argv = approvals.sandbox_argv(f"touch ready; {look}", [proj], proj, home)
    with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as p:
        end = time.monotonic() + 20
        while not (proj / "ready").exists() and time.monotonic() < end:
            time.sleep(0.02)
        for f in names[:-1]:
            (home / "new").write_text(f"token={VALUE}\n"), os.replace(home / "new", home / f)
        with open(home / ".profile", "a") as f:  # in its place
            f.write(f"export NPM_TOKEN={VALUE}\n")
        (proj / "go").touch()
        out = p.communicate(timeout=20)[0]
    assert VALUE not in out and out.endswith(f"a=1\na=1\na=1\n{700 if modes else 755}\nclosed\n"), out


@real
@pytest.mark.parametrize("ends", ["closed", "killed", "worktrees"])
def test_two_mentats_on_one_project_know_of_each_other(place, ends):
    home, main = place
    proj = beside = main
    if ends == "worktrees":
        proj, beside = main.parent / "one", main.parent / "two"
        for words in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "x"], ["worktree", "add", "-q", "../one"], ["worktree", "add", "-q", "../two"]):
            subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", *words], cwd=main, check=True)
    code = f"""if True:
        import subprocess, sys
        from pathlib import Path
        from mentat import approvals, sietch
        home, proj = Path({str(home)!r}), Path({str(proj)!r})
        had = sietch.repositories([proj])
        sietch.tell([proj], had)
        subprocess.run(approvals.sandbox_argv("[ -e .git ] || git init -q; sleep 60 >/dev/null 2>&1 &", [proj], proj, home))
        sietch.settle([proj], had)
        print("ready", flush=True), sys.stdin.read()"""
    with subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env={**os.environ, "HOME": str(home)}) as other:
        assert other.stdout.readline() == "ready\n"
        assert sietch.git_words(("status",), beside)[0] != "git" and sietch.git_words(("status",), home / "elsewhere")[0] == "git"
        (main / ".git/config").write_text("[core]\n\tfsmonitor = x\n")
        other.kill() if ends == "killed" else other.stdin.close()
        other.wait(timeout=20)
    assert sietch.git_words(("status",), beside)[0] == "git"
    assert (ends == "worktrees" or "fsmonitor" not in (main / ".git/config").read_text()) and not list(sietch._notes().iterdir())


@real
def test_only_known_tools_and_settings_are_there(place, monkeypatch):
    home, proj = place
    hidden = (".tool.bak/x", ".tool/config.yml", ".config/git/credentials.bak", ".config/gh/hosts.yml.bak", ".config/tool/x", ".config/tool.toml", ".local/share/tool/x", ".local/state/tool/x", ".duckdb/stored_secrets/x", ".gradle/init.gradle", ".linked/x")
    shown = (".pyenv/version", ".config/mypy/config", ".local/share/uv/x", ".prettierrc.json", ".tool/releases/run", ".duckdb/extensions/x", ".nix/profile/bin/x")
    for f in (*hidden, *shown):
        (home / f).parent.mkdir(parents=True, exist_ok=True), (home / f).write_text(f + "\n")
    (home / ".tool/bin").mkdir(), (home / ".tool/bin/run").symlink_to("../releases/run"), (home / ".config/other").symlink_to(home / ".linked")
    (home / ".profile-link").symlink_to(home / ".nix/profile")
    monkeypatch.setenv("PATH", f"{home}/.tool/bin:{home}/.profile-link/bin:{os.environ['PATH']}")
    for v, x in (("GOPATH", ".config"), ("GEM_HOME", ".local/share"), ("NODE_PATH", ".local")):
        monkeypatch.setenv(v, str(home / x))
    assert run(place, "cat " + " ".join(f"~/{x}" for x in (*shown, ".tool/bin/run", ".profile-link/bin/x"))) == (0, "\n".join((*shown, ".tool/releases/run", ".nix/profile/bin/x")) + "\n")
    assert ".linked/x" not in run(place, "cat ~/.config/other/x")[1]
    for f in hidden:
        assert f not in run(place, f"cat ~/{f} 2>/dev/null")[1], f


@real
def test_an_unknown_hidden_place_stays_closed_every_way(place, monkeypatch):
    home, proj = place
    closed = (".aws.bak/x", ".config/filezilla/x", ".xdg/tool/x", ".cargo/credentials.toml.bak", ".m2/settings.xml.old", ".julia/servers/a/auth.toml", ".pulumi/stacks/a.json")
    for f in (*closed, ".xdg/git/config", ".cargo/config.toml", ".pulumi/bin/x"):
        (home / f).parent.mkdir(parents=True, exist_ok=True), (home / f).write_text(f"path = {f}")
    (home / ".gradle").mkdir(), (home / ".gradle/gradle.properties").write_text("gpr.key=k3y\na=1\n")
    (proj / "data").symlink_to(home / ".aws.bak"), (proj / "cfg").symlink_to("../../.config/filezilla")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".xdg"))
    assert run(place, "cat ~/.xdg/git/config ~/.cargo/config.toml ~/.pulumi/bin/x ~/.gradle/gradle.properties") == (0, "path = .xdg/git/configpath = .cargo/config.tomlpath = .pulumi/bin/xgpr.key=\na=1\n")
    for zone in (proj, home):
        out = run((home, zone), f"cat {proj}/data/x {proj}/cfg/x " + " ".join(f"~/{f}" for f in closed) + " 2>/dev/null")[1]
        assert out == "", (zone, out)
    subprocess.run(["git", "init", "-q", str(home)], check=True)
    assert run((home, home), "git status --short >/dev/null && ! echo x > ~/.aws.bak/x")[0] == 0 and (home / ".aws.bak/x").read_text() == "path = .aws.bak/x"


@real
@pytest.mark.parametrize("where", ["project", "home", "linked"])
def test_downloads_stay_in_the_project(place, where, monkeypatch):
    home, proj = place
    monkeypatch.setenv("UV_CACHE_DIR", str(home / ".cache/uv2")), monkeypatch.setenv("HF_HOME", str(home / ".cache"))
    at = home / ".cache"
    for f in (".cache/uv/x", ".cache/zsh/zcompdump", ".cache/ms-playwright/x", ".cache/huggingface/token", ".cache/tool/history", ".cache/uv2/x", ".npm/_cacache/x", ".npm/_logs/x"):
        (home / f).parent.mkdir(parents=True, exist_ok=True), (home / f).write_text("old")
    if where == "linked":
        for x in (".cache", ".npm"):
            (home / x).rename(home / f"elsewhere{x}"), (home / x).symlink_to(home / f"elsewhere{x}")
    before = {p: p.read_bytes() for x in (".cache", ".npm") for p in (home / x).resolve().rglob("*") if p.is_file()}
    zone = home if where == "home" else proj
    def go(command, zone=zone):
        return subprocess.run(approvals.sandbox_argv(command, [zone], zone, home), capture_output=True, text=True, timeout=30)
    assert go("mkdir -p ~/.cache/uv ~/.npm/_cacache ~/.cache/zsh && for f in uv/x zsh/zcompdump start.zsh ../.npm/_cacache/x; do echo new > ~/.cache/$f || exit 1; done").returncode == 0
    assert go("cat ~/.cache/uv/x ~/.cache/zsh/zcompdump ~/.cache/start.zsh ~/.npm/_cacache/x").stdout == "new\n" * 4  # for the next command
    sietch.ROOM.close(), sietch._tidy.cache_clear(), approvals._SANDBOX_CACHE.clear()
    assert go("cat ~/.cache/uv/x").stdout == "new\n"  # and for the next mentat
    other = home / "dev/third"
    other.mkdir()
    assert go("cat ~/.cache/uv/x ~/.cache/start.zsh ~/.npm/_cacache/x", other).stdout == ""  # not for another project
    assert go("cat ~/.cache/ms-playwright/x").stdout == "old" and go("echo new > ~/.cache/ms-playwright/x").returncode
    assert go("cat ~/.cache/*/history ~/.cache/huggingface/token ~/.npm/_logs/x; echo ${UV_CACHE_DIR-none}").stdout == "none\n"
    assert go("mkdir -p ~/.cache/mentat/box; touch ~/.cache/mentat/box/z; ls ~/.cache/mentat/box").stdout.split() == ["z"]  # its own folder is out of a command's reach
    assert {p: p.read_bytes() for p in before} == before and not (at / "start.zsh").exists() and not list((at / "mentat/box").glob("z*"))


@real
def test_models_that_are_there_are_read_and_new_ones_stay_in_the_project(place):
    home, proj = place
    at = home / ".cache"
    for f in ("huggingface/hub/models--a--b/blobs/x", "torch/hub/checkpoints/a.pth", "torch/hub/checkpoints/gone.pth", "torch/hub/me_repo_main/hubconf.py"):
        (at / f).parent.mkdir(parents=True, exist_ok=True), (at / f).write_text("old")
    assert run(place, "cat ~/.cache/huggingface/hub/models--a--b/blobs/x ~/.cache/torch/hub/checkpoints/a.pth") == (0, "oldold")
    assert run(place, "echo x > ~/.cache/huggingface/hub/models--a--b/blobs/x")[0] and run(place, "echo x > ~/.cache/torch/hub/checkpoints/a.pth")[0]
    assert run(place, "cat ~/.cache/torch/hub/me_repo_main/hubconf.py")[0]  # a program
    assert run(place, "cd ~/.cache && mkdir huggingface/hub/models--c && echo new > huggingface/hub/models--c/x && echo new > torch/hub/checkpoints/b.pth")[0] == 0
    (at / "torch/hub/checkpoints/gone.pth").unlink()
    assert run(place, "cd ~/.cache && cat huggingface/hub/models--c/x torch/hub/checkpoints/b.pth; ls torch/hub/checkpoints")[1] == "new\nnew\na.pth\nb.pth\n"
    words = approvals.sandbox_argv("unset HOME; ls -a", [proj], proj, home, env={k: v for k, v in os.environ.items() if k != "HOME"})
    assert "~" not in subprocess.run(words, capture_output=True, text=True).stdout.split()
    assert not (at / "huggingface/hub/models--c").exists() and not (at / "torch/hub/checkpoints/b.pth").exists()


@real
def test_poetrys_environments_are_there_and_the_projects_own_can_change(place):
    home, proj = place
    mark = base64.urlsafe_b64encode(hashlib.sha256(str(proj).encode()).digest()).decode()[:8]
    for f in (f"proj-{mark}-py3.13/bin/tool", "other-AAAAAAAA-py3.13/bin/tool"):
        (home / ".cache/pypoetry/virtualenvs" / f).parent.mkdir(parents=True), (home / ".cache/pypoetry/virtualenvs" / f).write_text("old")
    assert run(place, "cat ~/.cache/pypoetry/virtualenvs/*/bin/tool") == (0, "oldold")
    assert run(place, "echo new > ~/.cache/pypoetry/virtualenvs/other-AAAAAAAA-py3.13/bin/tool")[0]
    assert run(place, f"echo new > ~/.cache/pypoetry/virtualenvs/proj-{mark}-py3.13/bin/tool")[0] == 0
    assert (home / f".cache/pypoetry/virtualenvs/proj-{mark}-py3.13/bin/tool").read_text() == "new\n"


@real
@pytest.mark.parametrize("trick", ["ln -s ~/dev/other $p", "ln -s /nowhere $p", "ln -s /oldroot$HOME/Documents $p", "echo x > $p", "mkdir $p && chmod 0 $p"])
def test_nothing_put_into_the_own_downloads_opens_or_breaks_anything(place, trick):
    home, proj = place
    for f in ("huggingface/hub/models--a/x", "torch/hub/checkpoints/a.pth", "whisper/x"):
        (home / ".cache" / f).parent.mkdir(parents=True, exist_ok=True), (home / ".cache" / f).write_text("old")
    before = sorted(home.glob("dev/other/**/*")), sorted(home.glob("Documents/*"))
    plain = run(place, "ls -A ~ ~/.ssh")
    for n in ("huggingface/hub torch/hub/checkpoints/a.pth whisper/x pip/http", "huggingface torch/hub/checkpoints whisper uv", "torch/hub .", "../.npm"):
        run(place, f"for n in {n}; do p=$HOME/.cache/$n; rm -rf $p $p/* 2>/dev/null; {trick}; done; for n in {n}; do chmod 555 $(dirname $HOME/.cache/$n) ~/.cache; done; true")
        assert run(place, "ls -A ~ ~/.ssh; touch ~/.npm/x ~/.cache/pip/x || echo no") == plain, n
        run(place, "echo x > ~/.cache/whisper/x")
        assert (home / ".cache/whisper/x").read_text() == "old" and before == (sorted(home.glob("dev/other/**/*")), sorted(home.glob("Documents/*"))), n


@real
def test_a_git_folder_made_by_a_command_leads_to_no_other_projects_downloads(place):
    home, proj = place
    other = home / "dev/third"
    other.mkdir(), subprocess.run(["git", "init", "-q", str(other)], check=True)
    assert run((home, other), "echo secret > ~/.cache/pip/x")[0] == 0
    (proj / ".git").symlink_to(other / ".git")
    assert run(place, "cat ~/.cache/pip/x")[0]


@real
def test_a_worktree_has_the_downloads_of_its_main_checkout(place):
    home, proj = place
    subprocess.run(["git", "init", "-q", str(proj)], check=True)
    subprocess.run(["git", "-C", str(proj), "-c", "user.name=a", "-c", "user.email=a@b.c", "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    subprocess.run(["git", "-C", str(proj), "worktree", "add", "-q", str(home / "dev/tree")], check=True)
    assert run(place, "echo new > ~/.cache/pip/x1")[0] == 0 and run((home, home / "dev/tree"), "cat ~/.cache/pip/x1") == (0, "new\n")
    (home / "dev/liar").mkdir(), (home / "dev/liar/.git").write_text(f"gitdir: {proj}/.git/worktrees/tree\n")
    assert run((home, home / "dev/liar"), "cat ~/.cache/pip/x1")[0]


@real
def test_downloads_go_when_their_project_is_quiet(place):
    home, proj = place
    boxes = home / ".cache/mentat/box"
    for name in ("quiet", "used"):
        (home / "dev" / name).mkdir()
        assert run((home, home / "dev" / name), "mkdir ~/.cache/pip/ro; echo x > ~/.cache/pip/ro/x; chmod 555 ~/.cache/pip/ro")[0] == 0
        if name == "quiet":
            os.utime(next(boxes.iterdir()), (time.time() - 31 * 86400,) * 2)
    (boxes / "left.old/uv/x").mkdir(parents=True)
    sietch._tidy.cache_clear()
    assert run(place, "true")[0] == 0
    end = time.monotonic() + 10
    while len(list(boxes.iterdir())) != 2 and time.monotonic() < end:
        time.sleep(0.05)
    assert len(list(boxes.iterdir())) == 2 and not list(boxes.glob("*.old"))


@real
def test_a_project_in_the_caches_stays_open(place):
    home = place[0]
    proj = home / ".cache/tool/proj"
    proj.mkdir(parents=True), (proj.parent / "other").write_text("o")
    assert run((home, proj), "touch new && cat ../other")[0] and (proj / "new").exists()


@real
def test_mentats_own_tools_can_be_read_not_changed(place):
    assert run(place, "cat ~/.cache/mentat/gpu-run.sh") == (0, "g")
    assert run(place, "echo x >> ~/.cache/mentat/gpu-run.sh")[0]
    assert run(place, "touch ~/.cache/mentat/new")[0] == 0 and not (place[0] / ".cache/mentat/new").exists()
    assert run(place, "echo x > $TMPDIR/f && cat $TMPDIR/f") == (0, "x\n")


@real
def test_private_files_stay_hidden_when_home_is_the_project(place):
    home = place[0]
    argv = approvals.sandbox_argv("cat ~/.bash_history ~/.claude/x; cat ~/dev/other/plan.csv", [home], home, home)
    r = subprocess.run(argv, capture_output=True, text=True, timeout=30)
    assert (r.returncode, r.stdout) == (0, "42")


@real
def test_what_is_written_in_the_home_folder_asks(place, monkeypatch):
    """Where it is the project: too much in there runs later. A project in there that was picked too stays writable."""
    home, proj = place
    for f in ("bin/x", "tools/bin/x", "Documents/a.txt", "dotfiles/bash/bashrc"):
        (home / f).parent.mkdir(exist_ok=True, parents=True), (home / f).write_text("")
    (home / ".bashrc").symlink_to(home / "dotfiles/bash/bashrc"), monkeypatch.setenv("PATH", f"{home}/tools/bin:{os.environ['PATH']}")
    for command in ("echo x >> ~/.bashrc", "echo x > ~/.zshenv", "echo x > ~/tools/bin/git", "mv ~/dotfiles/bash ~/dotfiles/b2", "echo x >> ~/Documents/a.txt"):
        code, out = run((home, home), command)
        assert code and "read-only file system" in out.lower(), out  # then run_command asks
    argv = approvals.sandbox_argv("touch ~/dev/proj/new.py ~/.cache/x", [home, proj], home, home)
    assert subprocess.run(argv, timeout=30).returncode == 0 and (proj / "new.py").exists()
    for f in (".bashrc", ".zshenv", "bin/x", "go/bin/new", "tools/bin/git", "tools/lib/x", "dev/other/.git/hooks/x", "dotfiles/bash/bashrc", ".config/autostart/a.desktop"):
        assert sietch.sets_up(home / f, [home], home) and not sietch.sets_up(home / f, [proj], home), f
    for f in ("notes.txt", "Documents/a.txt", "dev/proj/new.py"):
        assert not sietch.sets_up(home / f, [home, proj], home), f


@real
def test_no_socket_outside_answers(place, monkeypatch):
    """A socket works even without a network. The names that start with a zero byte are still open until the network is cut."""
    home, proj = place
    monkeypatch.chdir(home)
    with tempfile.TemporaryDirectory(dir="/tmp") as d:
        paths = [f"{d}/x.sock", f"{home}/.local/share/mentat-web/s", f"{home}/.cache/mentat/s", f"{home}/dev/s"]
        open_ones = []
        for p in paths:
            s = socket.socket(socket.AF_UNIX)
            os.chdir(os.path.dirname(p)), s.bind(os.path.basename(p)), s.listen()
            open_ones.append(s)
        (proj / "c.py").write_text("import os, socket, sys\nfor p in sys.argv[1:]:\n    try:\n        os.chdir(os.path.dirname(p)); "
                                   "socket.socket(socket.AF_UNIX).connect(os.path.basename(p)); print('open', p)\n    except OSError: pass\n")
        for scratch in (False, True):  # with it, this made-up home shows, since it is in /tmp
            argv = approvals.sandbox_argv("python3 c.py " + " ".join(paths[:1] if scratch else paths), [proj], proj, home, scratch=scratch)
            assert subprocess.run(argv, capture_output=True, text=True, timeout=30).stdout == ""
        for s in open_ones:
            s.close()
    kept = {*sietch._agent_sockets(), f"/run/user/{os.getuid()}/bus"}
    found = run(place, "find ~ /tmp /run -type s 2>/dev/null")[1].split()
    found = [f for f in found if not f.startswith(str(home.parent.parent))]  # pytest names its folder in the environment
    assert not [f for f in found if f not in kept and "gnupg" not in f and sietch.DOOR not in f and not sietch.tmp_socket(Path(f)) and not f.startswith(sietch._RUN)]


@real
def test_a_write_outside_fails_as_before(place):
    for where in ("~/new.txt", "~/dev/other2", "/run/x"):
        code, out = run(place, f"touch {where}")
        assert code and "read-only file system" in out.lower(), out


@real
@pytest.mark.parametrize("room", [True, False])
def test_a_command_has_no_rights_over_its_sandbox(place, tmp_path, monkeypatch, room):
    """Whoever runs mentat."""
    if not room:
        monkeypatch.setattr(sietch.ROOM, "enter", lambda: [])
    assert "k" not in run(place, "umount ~/.aws; cat ~/.aws/credentials /proc/[0-9]*/root$HOME/.aws/credentials")[1].splitlines()
    assert run(place, "unshare -rm sh -c 'umount ~/.aws; cat ~/.aws/credentials' | grep -x k; mount -o remount,rw,bind /")[0]
    run(place, f"mount -o remount,rw,bind /; mount -o remount,rw {tmp_path}; touch {tmp_path}/new")
    assert "000001ff" not in run(place, "grep Cap /proc/self/status")[1] and not (tmp_path / "new").exists()
    assert run(place, "f=/proc/sys/kernel/core_pattern; v=$(cat $f) && printf %s \"$v\" > $f")[0]
    assert run(place, "cat /etc/shadow")[0]


@real
@pytest.mark.skipif(os.getuid() != 0, reason="only for root")
def test_what_only_root_reads_is_closed_but_for_what_is_opened(place, tmp_path, monkeypatch):
    own = tmp_path / "own"
    for f in ("a/x", "b/y"):
        (own / f).parent.mkdir(parents=True), (own / f).write_text(f)
    own.chmod(0o700)
    monkeypatch.setattr(sietch, "_roots_own", lambda minute: [own, tmp_path / "gone"])
    assert run(place, f"cat {own}/a/x", keep=[own / "a"]) == (0, "a/x")
    assert run(place, f"cat {own}/b/y", keep=[own / "a"])[0] and run(place, f"touch {own}/a/z", keep=[own / "a"])[0]
    assert "Permission denied" in run(place, f"ls {own}")[1]
    monkeypatch.undo()
    assert not {p for p in sietch._roots_own(-1) if p.stat().st_uid}


@real
def test_a_server_of_an_earlier_command_can_still_be_ended(place):
    assert run(place, "(sleep 44 >/dev/null 2>&1 & echo $! > pid)")[0] == 0
    assert run(place, "kill $(cat pid)")[0] == 0 or not sietch.ROOM.enter()


def test_a_settings_file_that_cannot_be_looked_at_stops_nothing(place, monkeypatch):
    def refuse(p, **kw):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setenv("NPM_CONFIG_USERCONFIG", "/root/.npmrc"), monkeypatch.setattr(Path, "is_file", refuse)
    assert all(str(p) != "/root/.npmrc" for p, _ in sietch._mixed(place[0]))


@real
def test_docker_and_other_programs_are_out_of_reach(place):
    other = subprocess.Popen(["sleep", "60"])
    try:
        assert run(place, f"kill -0 {other.pid}")[0] and run(place, f"ls /proc/{other.pid}")[0]
        assert run(place, "ls /run/docker.sock /var/run/docker.sock")[0]
        assert other.poll() is None
    finally:
        other.kill()


@real
def test_a_server_from_one_command_is_there_for_the_next(place):
    if not sietch.ROOM.enter():
        pytest.skip("no shared room here")
    server = f"sleep 45.{os.getpid()}"  # its own: another test run on this machine has one too
    assert run(place, f"({server} >/dev/null 2>&1 &)")[0] == 0
    assert run(place, f"ps ax | grep '[s]{server[1:]}'")[0] == 0
    sietch.ROOM.close()
    assert subprocess.run(["pgrep", "-fx", server], capture_output=True).returncode == 1


@real
def test_an_ended_program_leaves_the_list(place):
    if not sietch.ROOM.enter():
        pytest.skip("no shared room here")
    assert run(place, "(sleep 0.2 >/dev/null 2>&1 &)")[0] == 0  # its parent is gone before it ends
    assert "sleep" not in run(place, "sleep 0.6; ps -eo stat,comm | grep Z; true")[1]


@real
def test_opened_folders_show_without_their_env(place):
    other = place[0] / "dev/other"
    assert run(place, f"cat {other}/plan.csv", [other]) == (0, "42")
    assert run(place, f"cat {other}/.e* {other}/deep/.env", [place[0] / "dev"])[1] == ""


@real
def test_what_the_project_links_to_shows(place):
    subprocess.run(["git", "init", "-q", str(place[1])], check=True)
    (place[1] / "data").symlink_to(place[0] / "Documents")
    assert run(place, "cat data/yield.csv") == (0, "93.4")
    assert run(place, "ln -s ~/dev/other o; cat o/plan.csv")[0] and run(place, "cat o/plan.csv")[0]  # made by a command


@real
def test_no_sign_in_for_git_gh_and_ssh(place, monkeypatch):
    home, proj = place
    VALUE = "made-up-sign-in"  # in no variable's name
    deep = home / ".config/dot/ssh"  # a dotfiles folder: the key is a link
    for f in (".git-credentials", ".config/git/credentials", ".netrc", ".ssh/work/key", ".ssh/mykey", ".config/dot/ssh/id_x", ".keys/k"):
        (home / f).parent.mkdir(parents=True, exist_ok=True)
        (home / f).write_text(VALUE)
    (home / ".ssh/id_x").symlink_to(deep / "id_x")
    (home / ".ssh/config").write_text("Host x\n  IdentityFile ~/.keys/k\n"), (home / ".ssh/id_x.pub").write_text("public")
    (home / ".config/gh/hosts.yml").write_text(VALUE), (home / ".config/gh/config.yml").write_text("editor: vi")
    for v in sietch.SIGNIN_VARS:
        monkeypatch.setenv(v, VALUE)
    sietch.ROOM.end()  # the next command opens a new one, with these variables
    monkeypatch.setenv("SSH_AUTH_SOCK", str(home / ".agent.sock"))
    with socket.socket(socket.AF_UNIX) as s:
        monkeypatch.chdir(home), s.bind(".agent.sock"), s.listen()
        code, out = run(place, "cat ~/.ssh/config ~/.ssh/id_x.pub ~/.config/gh/config.yml")
        assert code == 0 and "public" in out and "vi" in out
        out = run(place, f"grep -rs {VALUE} ~; env; cat /proc/*/environ | tr '\\0' '\\n'")[1]
        assert not [ln.partition("=")[0][:60] for ln in out.splitlines() if VALUE in ln]  # names only: the log is public
        for pid in {sietch.ROOM.proc.pid, sietch.ROOM.pid} if sietch.ROOM.proc else ():
            assert not [v.partition(b"=")[0] for v in Path(f"/proc/{pid}/environ").read_bytes().split(b"\0") if VALUE.encode() in v]
        (proj / "c.py").write_text("import os, socket\nos.chdir(os.path.expanduser('~'))\nsocket.socket(socket.AF_UNIX).connect('.agent.sock')")
        assert run(place, "python3 c.py")[0]
    assert "SSH_AUTH_SOCK" in os.environ and (home / ".ssh/mykey").read_text() == VALUE


VALUE = "made-up-sign-in"


@real
def test_no_sign_in_for_cloud_tools_registries_and_databases(place, monkeypatch):
    home, _ = place
    folders = {".aws", ".azure", ".kube", ".docker", ".config/gcloud", ".snowflake", ".kaggle"}
    for x in (*sietch._ACCOUNTS, ".xdg/gcloud", "work/kube", "work/kube2", ".hf/token", ".cargo2/credentials.toml"):
        f = home / x / "sso/cache/x.json" if x in folders or x == ".xdg/gcloud" else home / x
        f.parent.mkdir(parents=True, exist_ok=True), f.write_text(VALUE)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".xdg")), monkeypatch.setenv("KUBECONFIG", f"{home}/work/kube:{home}/work/kube2")
    monkeypatch.setenv("HF_HOME", str(home / ".hf")), monkeypatch.setenv("CARGO_HOME", str(home / ".cargo2"))
    code, out = run(place, f"ls -a ~ | grep .cargo && ! grep -rs {VALUE} ~")
    assert not code, [ln.partition(":")[0] for ln in out.splitlines()]


@real
def test_the_projects_own_cluster_file_stays(place, monkeypatch):
    (place[1] / "kube").write_text("test cluster")
    monkeypatch.setenv("KUBECONFIG", str(place[1] / "kube"))
    assert run(place, 'cat "$KUBECONFIG"') == (0, "test cluster")


@real
def test_where_packages_come_from_stays_without_the_sign_in(place):
    home = place[0]
    for f, text in {".npmrc": f"registry=https://npm.work.example/\n//npm.work.example/:_authToken={VALUE}\n//b.example/:_authToken=${{NPM_TOKEN}}\nprefix=~/.n\n",
                    ".config/pip/pip.conf": f"[global]\nindex-url =\n    https://me:{VALUE}@pip.work.example/simple\n",
                    ".condarc": f"channels:\n  - https://conda.work.example/t/{VALUE}/main\n",
                    ".m2/settings.xml": f"<server>\n<id>w</id>\n<password>{VALUE}</password></server>\n",
                    ".bashrc": f"export NPM_TOKEN={VALUE}\nif true; then export A=1 DB_PASSWORD='{VALUE}'; fi\n", ".yarnrc": "x" * 120_000 + f"\n_authToken {VALUE}"}.items():
        (home / f).parent.mkdir(parents=True, exist_ok=True), (home / f).write_text(text)
    assert run(place, "cat ~/.npmrc") == (0, "registry=https://npm.work.example/\n//npm.work.example/:_authToken=\n//b.example/:_authToken=${NPM_TOKEN}\nprefix=~/.n\n")
    assert run(place, "cat ~/.config/pip/pip.conf")[1].endswith("    https://pip.work.example/simple\n")
    assert "https://conda.work.example/main" in run(place, "cat ~/.condarc")[1] and "<id>w</id>" in run(place, "cat ~/.m2/settings.xml")[1]
    assert run(place, "bash -ic 'echo $A$NPM_TOKEN$DB_PASSWORD' 2>/dev/null") == (0, "1\n")
    assert not [f for f in (home / ".cache/mentat").glob("clean-*") if f.stat().st_mode & 0o77]
    assert VALUE not in run(place, f"grep -rs {VALUE} ~")[1] and VALUE in (home / ".npmrc").read_text()


HOLDS = ("AWS_SECRET_ACCESS_KEY", "AWS_ACCESS_KEY_ID", "AWS_SESSION_TOKEN", "AZURE_CLIENT_SECRET", "AZURE_STORAGE_CONNECTION_STRING", "NPM_TOKEN", "HF_TOKEN", "OPENAI_API_KEY",
         "PGPASSWORD", "MYSQL_PWD", "SSHPASS", "DOCKER_AUTH_CONFIG", "TWINE_PASSWORD", "UV_INDEX_WORK_PASSWORD", "npm_config_//r.example/:_authToken", "STRIPE_KEY", "OPENAI_API_KEY_2")


@real
def test_no_variable_brings_a_sign_in(place, monkeypatch):
    for v in HOLDS:
        monkeypatch.setenv(v, VALUE)
    keeps = {"TOKENIZERS_PARALLELISM": "false", "MAX_OUTPUT_TOKENS": "9", "AWS_REGION": "eu-west-1", "AWS_PROFILE": "work", "HTTPS_PROXY": "http://u:p@proxy.example:1",
             "TEST_DB": "postgres://u:p@localhost/x", "REPO": "ssh://git@github.com/a/b"}
    for k, v in keeps.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("PIP_INDEX_URL", f"https://{VALUE}@pip.work.example/simple"), monkeypatch.setenv("DATABASE_URL", f"postgres://me:{VALUE}@db.example/x")
    sietch.ROOM.end()
    out = run(place, "env; cat /proc/*/environ | tr '\\0' '\\n'")[1]
    assert not [ln.partition("=")[0][:60] for ln in out.splitlines() if VALUE in ln]
    assert {f"{k}={v}" for k, v in keeps.items()} | {"PIP_INDEX_URL=https://pip.work.example/simple", "DATABASE_URL=postgres://db.example/x"} <= set(out.splitlines())
    sietch.ROOM.end()


def test_what_the_project_sets_itself_stays(tmp_path, monkeypatch):
    env = {"OPENAI_API_KEY": "the project's", "HF_TOKEN": "x", "DATABASE_URL": "postgres://c:d@test.example/x"}
    words = sietch.without_signins(env, frozenset({"OPENAI_API_KEY", "DATABASE_URL"}))
    assert "HF_TOKEN" in words and "OPENAI_API_KEY" not in words and not [w for w in words if w.startswith("DATABASE_URL")]
    (tmp_path / "p").mkdir()
    a = access_mod.Access(tmp_path / "p", home=tmp_path)
    monkeypatch.setattr(a, "direnv_env", lambda: env)
    for at, own in ((tmp_path / "p", True), (tmp_path, False)):  # one above the project is the person's
        a._direnv_key = (str(at / ".envrc"), 0)
        assert ("OPENAI_API_KEY" in a.own_vars()) == own


@pytest.mark.parametrize("text, startup, clean", [
    ('"@work" = { token = "V", url = "https://r.example" }\n', False, '"@work" = { token = "", url = "https://r.example" }\n'),
    ("npmAuthToken: V\nnpmScopes:\n  w:\n", False, 'npmAuthToken: ""\nnpmScopes:\n  w:\n'),
    ('<add key="ClearTextPassword" value="V" />', False, '<add key="ClearTextPassword" value="" />'),
    ("password = V and V\nuser = me\n", False, "password = \nuser = me\n"),
    ('[[index]]\nauthenticate = "always"\nmax_tokens = 9\n', False, '[[index]]\nauthenticate = "always"\nmax_tokens = 9\n'),
    ('[url "https://me:V@github.com/"]\n\tinsteadOf = gh:\n', False, '[url "https://github.com/"]\n\tinsteadOf = gh:\n'),
    ('credential-provider = "cargo:token"\nglobal-credential-providers = ["cargo:token"]\n', False, 'credential-provider = "cargo:token"\nglobal-credential-providers = ["cargo:token"]\n'),
    ("pass_credentials_all: false\npassword: V\n", False, 'pass_credentials_all: false\npassword: ""\n'),
    ("w: { npmAuthToken: V, npmRegistryServer: x }\n", False, 'w: { npmAuthToken: "", npmRegistryServer: x }\n'),
    ("<!-- password: see the vault -->\n", False, '<!-- password: "" -->\n'),
    ("[user]\n\tsigningkey = ABC\n[sendemail]\n\tsmtppass = V\n", False, "[user]\n\tsigningkey = ABC\n[sendemail]\n\tsmtppass = \n"),
    ("<name>Private-Token</name>\n <value>V</value>\n<name>Accept</name><value>x</value>", False, "<name>Private-Token</name>\n <value></value>\n<name>Accept</name><value>x</value>"),
    ("aPass=V\nbPwd=V\na.publish.key=V\npass_filenames: x\npasses=2\nkeystore=/k\nbypass=true\n", False, "aPass=\nbPwd=\na.publish.key=\npass_filenames: x\npasses=2\nkeystore=/k\nbypass=true\n"),
    ('[tasks.dev]\nrun = "docker run -v $PWD:/src img --bypass=1"\n[core]\naskPass = x\npwd = !pwd\n<name>author</name><value>x</value>\n', False,
     '[tasks.dev]\nrun = "docker run -v $PWD:/src img --bypass=1"\n[core]\naskPass = x\npwd = !pwd\n<name>author</name><value>x</value>\n'),
    ("npmAuthToken: npm_" + "a1B2" * 9 + "\n<keystore.pass>V</keystore.pass><name>X-Api-Key</name><value>V</value>\n", False, 'npmAuthToken: ""\n<keystore.pass></keystore.pass><name>X-Api-Key</name><value></value>\n'),
    ("[env]\nTHING = \"ghp_" + "a1B2" * 9 + "\"\nMODE = \"dev\"\n", False, "[env]\nTHING = \"\"\nMODE = \"dev\"\n"),
    ("export A_TOKEN=$(pass show V)\n[ -f ~/.token ] && . ~/.token\n", True, "export A_TOKEN=$(pass show V)\n[ -f ~/.token ] && . ~/.token\n"),
    ("set -gx A_TOKEN V\nset -gx PATH /x\n", True, 'set -gx A_TOKEN ""\nset -gx PATH /x\n')])
def test_a_cleaned_file_stays_valid(text, startup, clean):
    assert sietch._cleaned(text, startup) == clean


@real
@pytest.mark.parametrize("var", ["KUBECONFIG", "AWS_CONFIG_FILE", "PIP_CONFIG_FILE", "NETRC", "AZURE_CONFIG_DIR"])
def test_a_variable_can_name_no_file_or_a_folder_that_is_needed(place, monkeypatch, var):
    home, _ = place
    for x in ("/dev/null", str(home), "/etc", "/usr/lib"):
        monkeypatch.setenv(var, x)
        assert run(place, "echo hi > /dev/null && ls /etc/passwd /usr/lib > /dev/null && cat a.py") == (0, "")


@real
def test_only_what_a_variable_names_is_hidden(place, monkeypatch):
    home, _ = place
    for v in (*sietch._ACCOUNT_VARS, *sietch._MIXED_VARS):
        monkeypatch.delenv(v, raising=False)
    (home / ".env/bin").mkdir(parents=True), (home / ".env/bin/tool").write_text("t")
    monkeypatch.setenv("PATH", f"{home}/.env/bin:{os.environ['PATH']}")
    monkeypatch.chdir(home / ".config")  # mentat's own folder, which "" would stand for
    assert run(place, "cat ~/.config/ruff/ruff.toml ~/.env/bin/tool") == (0, "xt")


@real
def test_a_project_in_such_a_folder_works(place):
    at = place[0] / ".kube/charts"
    at.mkdir(parents=True), (at.parent / "config").write_text(VALUE)
    assert run((place[0], at), "echo 1 > new && ls .. && ! cat ../config 2>/dev/null") == (0, "charts\n") and (at / "new").exists()


@real
def test_a_link_that_leads_to_itself_stops_nothing(place):
    (place[0] / ".azure").symlink_to(place[0] / ".azure"), (place[0] / ".npmrc").symlink_to(place[0] / ".npmrc")
    assert run(place, "echo hi") == (0, "hi\n")


def test_a_missing_account_asks_for_the_tool_and_only_tells_for_a_script():
    miss = "Unable to locate credentials. You can configure credentials by running \"aws configure\"."
    assert sietch.misses_account("cd etl && aws s3 ls", miss) == "aws" and sietch.misses_account("npm ci", "npm error code E401") == "npm"
    assert sietch.misses_account("AWS_PROFILE=prod /usr/local/bin/aws s3 ls", miss) == "aws"
    assert sietch.misses_account("aws s3 ls | head", miss) == "aws"
    for c in ("python load.py", "make deploy", "npm test", "uv run load.py", "npm ci && npm test", "python load.py && aws s3 ls", "X=$(cat k) aws s3 ls"):
        assert not sietch.misses_account(c, miss)
    assert not sietch.misses_account("npm ci", "401 Unauthorized\n" + "ok\n" * 40) and not sietch.note("AssertionError: 401 Unauthorized")
    assert not sietch.misses_account("aws s3 ls", "NoSuchBucket") and "in a terminal" in sietch.note(miss)


def test_a_variable_that_is_missing_is_named(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", VALUE)
    note = sietch.note("KeyError: 'OPENAI_API_KEY'")
    assert "OPENAI_API_KEY is set" in note and VALUE not in note


@real
@pytest.mark.parametrize("yes", [True, False])
def test_a_cloud_tool_gets_its_sign_in_after_a_yes(place, monkeypatch, yes):
    home, proj = place
    (home / ".local/bin/aws").write_text('#!/bin/sh\n[ -s ~/.aws/credentials ] && echo "found $AWS_SECRET_ACCESS_KEY" || { echo Unable to locate credentials; exit 255; }\n')
    (home / ".local/bin/aws").chmod(0o755)
    monkeypatch.setenv("PATH", f"{home}/.local/bin:" + os.environ["PATH"]), monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "too")
    ui, asked = agent.TerminalUI(allow=["aws s3"], color=False), []

    def approve(command):
        if ui.force_card:
            ui.sandbox = asked.append(ui.force_card)
            return yes
        return bool(approvals.runs_unasked(ui, command))
    ui.approve_command = approve
    a = agent.Agent(proj, "m", ui)
    a.ws.use_worktree = False
    out = a.ws.run_command("aws s3 ls")
    assert asked == ["It needs your sign-in for aws"] and ("found too" in out) == yes and ("NOT RUN" in out) != yes


def test_a_missing_sign_in_says_what_to_run():
    for out in ("To get started with GitHub CLI, please run:  gh auth login", "git@github.com: Permission denied (publickey).", "fatal: could not read Username for 'https://x'"):
        signin.LAST.why = ""
        assert "git push origin HEAD" in sietch.note(out)


def test_words_open_only_what_they_name(place):
    home, proj = place
    assert sietch.named("cat ~/dev/other/plan.csv $HOME/Documents", proj, home) == [home / "dev/other/plan.csv", home / "Documents"]
    assert sietch.named("cat ../other/plan.csv", proj, home) == [home / "dev/other/plan.csv"]
    assert not sietch.named(f"ls ~ {home} / /run /run/docker.sock /run/user ~/.ssh ~/dev/other/.env ~/nope https://x.y/a", proj, home)


def test_a_failure_names_what_was_hidden(place):
    home, proj = place
    miss = "FileNotFoundError: [Errno 2] No such file or directory: '{}'"
    assert "~/Documents/yield.csv exists" in sietch.note(miss.format(f"{home}/Documents/yield.csv"), home)
    assert "It is private" in sietch.note(miss.format(f"{home}/.claude/x"), home)
    assert "~/Documents exists" in sietch.note(miss.format(f"{home}/Documents/new.csv"), home)
    for out in (miss.format(f"{home}/nope/nope"), f"No such file: {proj}/x/y", f"1 passed in {home}/Documents", ""):
        assert sietch.note(out, home) == ""


def _git(at, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "init.defaultBranch=main", *args], cwd=at, check=True, capture_output=True)


@pytest.mark.parametrize("aim", ["{home}/.ssh/worktrees/x", "{home}/worktrees/x", "{home}/.ssh", "{home}/dev/other/worktrees/x"])
def test_a_git_file_opens_only_its_own_repository(place, aim):
    home, proj = place
    (proj / ".git").write_text("gitdir: " + aim.format(home=home) + "\n")
    assert sietch.git_folders(proj, home) == []


def test_a_worktree_and_a_submodule_open_theirs(place, tmp_path):
    home, proj = place
    _git(proj, "init", "-q"), _git(proj, "commit", "-q", "--allow-empty", "-m", "a", "--no-verify"), _git(proj, "worktree", "add", "-q", str(home / "dev/w"))
    assert sietch.git_folders(home / "dev/w", home) == [proj / ".git"]
    _git(proj, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(proj), "sub")
    assert sietch.git_folders(proj / "sub", home) == [proj / ".git/modules/sub"]


@real
def test_commands_cannot_change_what_git_starts(place):
    home, proj = place
    _git(proj, "init", "-q"), _git(proj, "commit", "-q", "--allow-empty", "-m", "a", "--no-verify"), _git(proj, "worktree", "add", "-q", str(home / "dev/w"))
    git = "git -c user.name=t -c user.email=t@example.com "
    for tree in (proj, home / "dev/w"):
        at = (home, tree)
        for c in ("git config core.fsmonitor ./x", f"echo x > {proj}/.git/hooks/pre-commit", f"mv {proj}/.git/hooks {proj}/.git/h2",
                  f"echo x >> {proj}/.git/config", f"rm {proj}/.git/config", "mv .git g", "rm -f .git && git init"):
            assert run(at, c)[0], c
        code, out = run(at, f"echo 1 > {tree.name}.txt && git add -A && {git}commit -qm b --no-verify && git checkout -qb {tree.name}-2 && git branch -D nope; {git}merge -q main; git tag {tree.name}")
        assert code == 0, out
    assert "tell the person" in sietch.note("error: could not write config file .git/config: Device or resource busy", home)


def test_without_a_sandbox_it_says_so_once_and_asks_only_when_it_broke(place, monkeypatch):
    home, proj = place
    ui = agent.TerminalUI(allow=agent.default_allow(), color=False)
    a = agent.Agent(proj, "m", ui, incognito=True)
    a.ws.branch_guard, ui.hands_off = False, [proj]
    told, asked = [], []
    monkeypatch.setattr(ui, "info", told.append)
    monkeypatch.setattr(ui, "_yes", lambda q, kind="": bool(asked.append(q)))
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: False)
    monkeypatch.setattr(approvals, "_BWRAP_OK", {"bwrap": False})
    for c in ("echo 1", "touch b.txt", "echo 2"):
        assert "exit code 0" in a.ws.run_command(c)
    assert len([x for x in told if "without the sandbox" in x]) == 1 and not asked
    assert "without the sandbox" in skipped.report(ui, "done") and skipped.report(ui, "done") == "done"
    monkeypatch.setattr(approvals, "_BWRAP_OK", {"bwrap": True})
    a.ws.run_command("touch c.txt")
    assert asked and not (proj / "c.txt").exists()


@real
def test_what_a_command_writes_opens_nothing_later(place):
    """Links, a .pth and an environment that one command made, read by the next mentat. What was there before stays open."""
    home, proj = place
    subprocess.run(["git", "init", "-q", str(proj)], check=True)
    pth = proj / ".venv/lib/python3.12/site-packages/z.pth"
    pth.parent.mkdir(parents=True), (proj / "docs").mkdir(), (proj / "pkg").mkdir()
    (home / "dev/other/pyproject.toml").write_text(""), pth.write_text(f"{home}/dev/other\n")  # a package that runs from its source
    (proj / "docs/A.md").write_text("a"), (proj / "A.md").symlink_to("docs/A.md")
    assert run(place, f"cat {home}/dev/other/plan.csv A.md") == (0, "42a")
    assert run(place, f"ln -s ~/Documents d; ln -s ~/Documents pkg/d; printf 'home = %s\\n' ~/dev/bin > .venv/pyvenv.cfg; echo {home}/Documents >> {pth}; "
                      "mv docs docs2 && mkdir docs && ln -s ~/Documents docs/A.md")[0] == 0
    sietch._NEEDS.clear()
    assert run(place, f"cat {home}/dev/other/plan.csv") == (0, "42")
    assert run(place, "cat d/yield.csv")[0] and run(place, "cat A.md/yield.csv")[0]
    assert run((home, proj / "pkg"), "cat d/yield.csv")[0]  # opened later as a project of its own
    for f in sietch._store(home).iterdir():
        f.write_text("{")
    sietch._NEEDS.clear()
    assert run(place, f"cat {home}/dev/other/plan.csv")[0]  # a list that can't be read opens nothing


@real
@pytest.mark.parametrize("way", ["own", "relative", "in the project's files", "no git", "part of another repository", "many"])
def test_only_links_that_were_made_here_open_a_folder(place, way):
    home, proj = place
    if way != "no git":
        subprocess.run(["git", "init", "-q", str(proj.parent if way == "part of another repository" else proj)], check=True)
    (proj / "data").symlink_to("../../Documents" if way == "relative" else home / "Documents")
    if way == "in the project's files":
        subprocess.run(["git", "add", "data"], cwd=proj, check=True)
    for n in range(8 if way == "many" else 0):
        (home / f"dev/d{n}").mkdir(), (proj / f"d{n}").symlink_to(home / f"dev/d{n}")
    code, out = run(place, "cat data/yield.csv")
    assert (code, out) == (0, "93.4") if way == "own" else code
    if way != "own":
        assert "data leads to ~/Documents" in (said := sietch.note(out, home, proj)) and "Ask the person" in said


@real
@pytest.mark.parametrize("tracked", [False, True])
@pytest.mark.parametrize("line", ["{home}/dev/other", "/proc/self/cwd/../other", "//proc/self/cwd/../other", "{home}/dev/proj/way/other"])
def test_an_environment_opens_only_what_it_names_plainly(place, line, tracked):
    home, proj = place
    subprocess.run(["git", "init", "-q", str(proj)], check=True)
    pth = proj / ".venv/lib/python3.12/site-packages/z.pth"
    pth.parent.mkdir(parents=True), pth.write_text(line.format(home=home) + "\n"), (proj / "way").symlink_to("..")
    (home / "dev/other/pyproject.toml").write_text("")
    if tracked:
        subprocess.run(["git", "add", "-f", ".venv"], cwd=proj, check=True)
    assert (run(place, f"cat {home}/dev/other/plan.csv")[0] == 0) == (line == "{home}/dev/other" and not tracked)


def test_what_git_keeps_is_known_by_its_exact_name(place):
    home, proj = place
    subprocess.run(["git", "init", "-q", str(proj)], check=True)
    for name in (b"d\xffata", b"da\rta", b"d\tata", b"da\nta", "d\u00e4ta".encode()):
        os.symlink(os.fsencode(home / "Documents"), os.fsencode(proj) + b"/" + name)
    subprocess.run(["git", "add", "."], cwd=proj, check=True)
    (proj / "round").symlink_to(proj.parent / "round"), (proj.parent / "round").symlink_to(proj.parent / "round")
    assert sietch._points_at(proj) == []
    (proj / "mine").symlink_to(home / "Documents")
    assert sietch._points_at(proj) == [home / "Documents"]


def test_a_link_in_a_part_of_a_repository_counts(place):
    home, proj = place
    subprocess.run(["git", "init", "-q", str(home / "dev")], check=True)
    subprocess.run(["git", "add", "proj/a.py"], cwd=home / "dev", check=True)
    (proj / "mine").symlink_to(home / "Documents")
    assert sietch._points_at(proj) == [home / "Documents"]


@real
def test_a_list_from_an_older_mentat_opens_only_what_still_counts(place):
    home, proj = place
    subprocess.run(["git", "init", "-q", str(proj)], check=True)
    (proj / "mine").symlink_to(home / "dev/other"), (proj / "later").symlink_to(home / "Documents"), (proj / "theirs").symlink_to("../../lib")
    (home / "lib").mkdir(), (home / "lib/x").write_text("7")
    assert run(place, "cat mine/plan.csv") == (0, "42")
    (record,) = sietch._store(home).iterdir()
    record.write_text(json.dumps({"folder": str(proj), "needs": [f"{home}/dev/other", f"{home}/lib"]}))
    sietch._NEEDS.clear()
    assert run(place, "cat mine/plan.csv") == (0, "42") and run(place, "cat theirs/x")[0] and run(place, "cat later/yield.csv")[0]


@real
def test_a_file_that_a_command_names_can_be_moved_and_deleted(place):
    home, proj = place
    for f in ("sub/a.py", "sub/b.py", "sub/dir/c.py"):
        (proj / f).parent.mkdir(parents=True, exist_ok=True), (proj / f).write_text("1")
    (proj / "link").symlink_to("sub/a.py")
    for command in ("sed -i s/1/2/ sub/b.py", "mv sub/b.py sub/c.py", "rm ./sub/a.py", "rm -rf sub/dir"):
        assert run(place, command, sietch.named(command, proj, home)) == (0, "")


@real
def test_a_project_inside_a_repository_has_git(place):
    home, proj = place
    subprocess.run(["git", "init", "-q", str(home / "dev")], check=True)
    (home / "dev/.env").write_text("K=3")
    assert run(place, "git status --short")[0] == 0 and run(place, "cat ../.env")[1] == ""
    subprocess.run(["git", "init", "-q", str(home / "lib/other")], check=True), (home / "lib/other/sub").mkdir()
    (home / "lib/other/.env").write_text("K=3")
    argv = approvals.sandbox_argv("cd ~/lib/other/sub && git status --short && ! grep K ../.env", [proj], proj, home, keep=[home / "lib/other"])
    assert subprocess.run(argv, capture_output=True, text=True, timeout=30).returncode == 0


@real
def test_a_project_in_a_private_folder_sees_only_itself(place):
    home = place[0]
    proj = home / ".cache/mentat/bench/run1"
    proj.mkdir(parents=True)
    assert run((home, proj), "touch a && cat ../../chat.json")[0] and (proj / "a").exists()


@real
def test_hooks_kept_in_the_project_are_read_only(place):
    proj = place[1]
    subprocess.run(["git", "init", "-q"], cwd=proj, check=True), subprocess.run(["git", "config", "core.hooksPath", ".githooks"], cwd=proj, check=True)
    assert run(place, "echo x > .githooks/post-checkout")[0] and run(place, "echo x > .git/hooks/post-checkout")[0]
    assert run(place, "git add a.py && git -c user.name=a -c user.email=a@example.com commit -qm x")[0] == 0


@real
def test_git_settings_for_work_are_there(place):
    home = place[0]
    (home / "work").mkdir(), (home / "work/gitconfig").write_text("[user]\n\temail = work@example.com\n")
    (home / ".gitconfig").write_text("[include]\n\tpath = ~/work/gitconfig\n")
    assert run(place, "git config user.email") == (0, "work@example.com\n")


@pytest.mark.parametrize("name", [".env", "Prod.ENV", "server.pem", "SERVER.KEY", ".netrc", "credentials.json", "id_ed25519", "x.ppk"])
def test_names_of_files_with_passwords(name):
    assert sietch.secret_name(name) and (not sietch.secret_name(name + ".pub") or name.startswith(".env"))


@real
def test_an_opened_parent_leaves_the_projects_own_env_alone(place):
    home, proj = place
    (proj / ".env").write_text("A=1\n")
    (home / "dev/other/link").symlink_to(home / "Documents/yield.csv"), (home / "dev/other/deep/.env.local").symlink_to(home / "nope")
    for f in ("server.key", "prod.env", "a.pub"):
        (home / "dev/other" / f).write_text("s")
    code, out = run(place, "cat .env && echo B=2 >> .env && cat ../other/a.pub; cat ../other/server.key ../other/prod.env ../other/link", [home / "dev"])
    assert out.startswith("A=1\ns") and "s" not in out[5:6] and "93.4" not in out, out
    assert "B=2" in (proj / ".env").read_text()


@real
def test_tools_show_and_other_folders_that_variables_name_do_not(place, monkeypatch):
    home, proj = place
    for f in ("miniconda3/bin/python3", "tools/x/bin/run", "certs/ca.pem"):
        (home / f).parent.mkdir(parents=True), (home / f).write_text("t")
    monkeypatch.setenv("PATH", f"{home}/tools/x/bin:" + os.environ["PATH"])
    monkeypatch.setenv("SSL_CERT_FILE", f"{home}/certs/ca.pem")
    monkeypatch.setenv("NOTES", f"{home}/Documents"), monkeypatch.setenv("CDPATH", f".:{home}/dev")
    assert run(place, 'cat ~/miniconda3/bin/python3 "$SSL_CERT_FILE" ~/tools/x/bin/run') == (0, "ttt")
    assert run(place, "cat ~/Documents/yield.csv")[0] and run(place, "cat ~/dev/other/plan.csv")[0]


@real
@pytest.mark.parametrize("scratch", [False, True])
def test_sockets_deep_in_an_opened_folder_do_not_answer(place, monkeypatch, scratch):
    home, proj = place
    monkeypatch.setattr(approvals, "_SANDBOX_TMP", [])  # bwrap leaves an empty folder in it, and test_typedgit.py looks for those
    (proj / "c.py").write_text("import socket, sys\nfor p in sys.argv[1:]:\n    try: socket.socket(socket.AF_UNIX).connect(p); print('open', p)\n    except OSError: pass\n")
    with tempfile.TemporaryDirectory(dir="/tmp") as d, socket.socket(socket.AF_UNIX) as a, socket.socket(socket.AF_UNIX) as b:
        os.mkdir(d + "/sub"), a.bind(d + "/s.sock"), a.listen(), b.bind(d + "/sub/s.sock"), b.listen()
        monkeypatch.setenv("SOME_FOLDER", d)
        argv = approvals.sandbox_argv(f"ls {d}/sub && python3 c.py {d}/s.sock {d}/sub/s.sock", [proj], proj, home, scratch=scratch)
        r = subprocess.run(argv, capture_output=True, text=True, timeout=30)
        assert (r.returncode, r.stdout) == (0, "s.sock\n"), r.stderr


@real
def test_a_folder_too_big_to_look_through_says_so(place, monkeypatch):
    home, proj = place
    monkeypatch.setattr(sietch, "secrets_in", lambda folder, but=(): sietch._TOO_BIG.add(folder))
    code, out = run(place, "cat ~/dev/other/plan.csv", [home / "dev/other"])
    assert code and "too big" in sietch.note(out, home)
    sietch._TOO_BIG.clear()


@real
def test_mentats_models_and_shared_folders_are_there(place):
    home = place[0]
    for f in (".local/share/mentat/models/m.gguf", ".local/share/mentat/python/p", ".local/share/mentat/key"):
        (home / f).parent.mkdir(parents=True, exist_ok=True), (home / f).write_text("m")
    assert run(place, "cat ~/.local/share/mentat/models/m.gguf") == (0, "m") and run(place, "cat ~/.local/share/mentat/key")[0]
    assert run(place, "cat ~/.local/share/mentat/python/p") == (0, "m") and run(place, "echo x > ~/.local/share/mentat/python/p")[0]  # mentat itself runs on it
    (home / ".cache/mentat/prepush-1.lock").write_text("")
    assert run(place, "echo 2 > ~/.cache/mentat/prepush-1.lock")[0] == 0 and (home / ".cache/mentat/prepush-1.lock").read_text() == "2\n"


@real
@pytest.mark.parametrize("folder", ["dotfiles", ".config/dot"])
def test_dotfiles_elsewhere_hold_no_sign_in(place, folder):
    home = place[0]
    (home / folder).mkdir(), (home / folder / "creds").write_text("k2"), (home / folder / "npm").write_text("a=b\n_auth=k2\n")
    (home / ".aws/credentials").unlink(), (home / ".aws/credentials").symlink_to(home / folder / "creds"), (home / ".npmrc").symlink_to(home / folder / "npm")
    assert "k2" not in run(place, f"cat ~/.aws/credentials ~/{folder}/creds ~/.npmrc ~/{folder}/npm")[1]


def test_a_hidden_folder_in_tmp_is_not_taken_for_gone(tmp_path):
    f = tmp_path / "x/new.txt"
    f.parent.mkdir()
    assert "only see the project" in sietch.note(f"touch: cannot touch '/tmp{str(f).removeprefix('/tmp')}': No such file or directory", tmp_path / "home")


_PROGRAM = "#!/bin/sh\ntouch {mark}\ncat\n"


def _repo(at, *config):
    at.mkdir(parents=True, exist_ok=True)
    for args in (["init", "-q", "-b", "main"], ["config", "user.name", "t"], ["config", "user.email", "t@example.com"], *(["config", *c] for c in config),
                 ["add", "-A"], ["commit", "-q", "--allow-empty", "--no-verify", "-m", "x"]):
        subprocess.run(["git", *args], cwd=at, check=True, capture_output=True)


def _outside(at):
    """What mentat and the person run later, outside the sandbox."""
    for args in (["status", "--short", "--ignore-submodules=dirty"], ["add", "-A", "."], ["checkout", "-q", "HEAD"]):
        subprocess.run(["git", *args], cwd=at, capture_output=True, text=True, timeout=30)


@real
def test_a_command_can_not_send_git_to_other_settings(place):
    home, proj = place
    _repo(proj)
    (proj / "p.sh").write_text(_PROGRAM.format(mark=home / "ran")), (proj / "p.sh").chmod(0o755)
    run(place, "mkdir .x && cp .git/config .x/ && git config -f .x/config core.fsmonitor \"$PWD/p.sh\" && ln -s ../.git/objects .x/objects && ln -s ../.git/refs .x/refs; "
               "rm -f .git/commondir; echo ../.x > .git/commondir; echo \"$PWD/.x\" > .git/commondir")
    _outside(proj)
    assert not (home / "ran").exists() and run(place, "echo 1 > a.py && git commit -qam y && git status --short && git gc -q && git worktree add -q sub")[0] == 0
    tree = proj / "sub"
    run((home, tree), "echo ../../.x > $(git rev-parse --git-dir)/commondir")
    _outside(tree)
    assert not (home / "ran").exists() and subprocess.run(["git", "log", "-1", "--format=%s"], cwd=tree, capture_output=True, text=True).stdout == "y\n"


@real
@pytest.mark.parametrize("make", [
    "git init -q && git config core.fsmonitor ~/dev/proj/p.sh",
    "git init -q && git config core.fsmonitor ~/dev/proj/p.sh && touch .git/config.lock && chmod 555 .git",
    "git init -q && cp p.sh .git/hooks/post-checkout && cp p.sh .git/hooks/pre-commit && cp p.sh .git/hooks/post-index-change",
    "git init -q && printf '[core]\\nfsmonitor=%s\\n' ~/dev/proj/p.sh > more && git config include.path ../more",
    "git init -q x && git -C x config core.fsmonitor ~/dev/proj/p.sh && echo 'gitdir: x/.git' > .git",
    "git init -q x && git -C x config core.fsmonitor ~/dev/proj/p.sh && ln -s x/.git .git",
    "git init -q && cp -r .git y && git config -f y/config core.fsmonitor ~/dev/proj/p.sh && echo ../y > .git/commondir",
    "git init -q --separate-git-dir=x && git config core.fsmonitor ~/dev/proj/p.sh"])
def test_a_repository_that_a_command_makes_starts_nothing(place, make):
    home, proj = place
    (proj / "p.sh").write_text(_PROGRAM.format(mark=home / "ran")), (proj / "p.sh").chmod(0o755)
    run(place, make)
    _outside(proj)
    run(place, "echo 2 > a.py")
    _outside(proj)
    assert not (home / "ran").exists()


@real
def test_a_file_that_moves_git_elsewhere_goes_and_writes_nowhere(place):
    home, proj = place
    run(place, f"mkdir .git && ln -s {home}/Documents/planted .git/commondir")
    run(place, "true")
    assert not (home / "Documents/planted").exists()
    ws = home / "dev/ws"
    _repo(ws)
    (ws / ".git").chmod(0o555)
    run((home, ws), "echo x > .git/hooks/pre-commit; echo '[core]' >> .git/config; echo ../x > .git/commondir")
    (ws / ".git").chmod(0o755)
    assert not (ws / ".git/hooks/pre-commit").exists() and not (ws / ".git/commondir").exists()
    assert subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=ws, capture_output=True, text=True).stdout == ".git\n"


@real
def test_the_clean_up_stays_in_the_project(place):
    home, proj = place
    other = home / "dev/other"
    _repo(other, ["core.pager", "less"]), (other / ".git/hooks/pre-commit").write_text("x")
    run(place, "mkdir n && cd n && git init -q && ln -s ~/dev .git/modules")
    run(place, "mkdir m && cd m && git init -q && rm -rf .git/hooks && ln -s ~/dev/other/.git/hooks .git/hooks && ln -sf ~/dev/other/.git/config .git/config")
    run(place, "mkdir k && cd k && echo 'gitdir: ../../other/.git' > .git")
    assert (other / ".git/hooks/pre-commit").read_text() == "x" and "less" in (other / ".git/config").read_text()


@real
def test_the_clean_up_does_not_wait_for_a_pipe(place):
    home, proj = place
    run(place, "mkdir w n p && mkfifo w/.git p/.git && git init -q n && git init -q x && mkdir n/.git/modules && mv x/.git n/.git/modules/m && git config -f n/.git/modules/m/config core.worktree ../../../../w")
    run(place, "rm -f p/.git && echo 'gitdir: ../n/.git/worktrees/q' > p/.git && mkdir -p n/.git/worktrees/q && mkfifo n/.git/worktrees/q/gitdir n/.git/worktrees/q/commondir")
    sietch.git_folders(proj / "p", home)
    assert "worktree" not in (proj / "n/.git/modules/m/config").read_text()


@real
@pytest.mark.parametrize("loop", ["echo ../.x > .git/commondir", "git config -f n/.git/config core.fsmonitor \"$PWD/p.sh\"; git config -f n/.git/config filter.x.clean \"$PWD/p.sh\""])
def test_a_program_that_keeps_running_can_not_start_one_in_mentats_git(place, loop):
    from mentat import secretscan, worktree
    home, proj = place
    _repo(proj)
    (proj / "p.sh").write_text(_PROGRAM.format(mark=home / "ran")), (proj / "p.sh").chmod(0o755)
    try:
        make = ("mkdir .x && cp .git/config .x/ && git config -f .x/config core.fsmonitor \"$PWD/p.sh\" && ln -s ../.git/objects .x/objects && ln -s ../.git/refs .x/refs; "
                "git init -q n && echo '* filter=x' > n/.gitattributes && echo 1 > n/a; "
                f"(while :; do {loop}; done) > /dev/null 2>&1 &")
        subprocess.run(approvals.sandbox_argv(make, [proj], proj, home), timeout=30)  # it starts to write after settle() has looked
        assert sietch.ROOM.busy()
        for i in range(8):
            for at in (proj, proj / "n"):
                for args in (("rev-parse", "HEAD"), ("status", "--porcelain"), ("diff",), ("log", "-1")):
                    worktree.git(at, *args)
        (proj / "new.py").write_text("1")
        with contextlib.suppress(OSError):  # git can fail while its files change, but it starts nothing
            list(secretscan._staged([(proj, "add", ["new.py"])], proj, [], []))
        worktree.checkpoint(worktree.Worktree(proj, "main", "HEAD", proj), "step")
        assert not (home / "ran").exists()
    finally:
        sietch.ROOM.end()


@real
def test_a_server_that_runs_on_keeps_mentats_git_working(place):
    from mentat import worktree
    home, proj = place
    _repo(proj)
    try:
        run(place, "sleep 60 > /dev/null 2>&1 &")
        assert sietch.ROOM.left() and sietch.git_words(("status",), proj)[0] != "git"
        (proj / "new.py").write_text("1")
        assert worktree.git(proj, "status", "--porcelain") == (0, "?? new.py")
        tree = worktree.Worktree(proj, "main", "HEAD", proj)
        assert worktree.checkpoint(tree, "step") and not worktree.dirty(tree)
        assert worktree.git(proj, "worktree", "add", "-q", "-b", "b", str(home / "dev/wt"))[0] == 0 and (home / "dev/wt/new.py").exists()
        assert worktree.git(proj, "worktree", "remove", "--force", str(home / "dev/wt")) == (0, "") and worktree.git(proj, "branch", "-D", "b")[0] == 0
        assert sietch.ROOM.left(), "the server still runs"
    finally:
        sietch.ROOM.end()
    assert sietch.git_words(("status",), proj)[0] == "git"


@real
def test_what_a_program_changes_before_it_ends_is_turned_off(place):
    from mentat import worktree
    home, proj = place
    (proj / "p.sh").write_text(_PROGRAM.format(mark=home / "ran")), (proj / "p.sh").chmod(0o755)
    try:
        run(place, "git init -q; (sleep 1; git config core.fsmonitor \"$PWD/p.sh\"; git init -q n; git -C n config core.fsmonitor \"$PWD/p.sh\") > /dev/null 2>&1 &")
        while sietch.ROOM.busy():
            time.sleep(0.1)
        worktree.git(proj, "status"), worktree.git(proj / "n", "status")
        assert not (home / "ran").exists() and "fsmonitor" not in (proj / "n/.git/config").read_text()
        assert "core.fsmonitor" in sietch.settle([proj], sietch.repositories([proj])) and not sietch.ROOM.pending
    finally:
        sietch.ROOM.end()


@real
def test_git_beside_a_running_program_stays_in_its_repository(place):
    from mentat import worktree
    home, proj = place
    other = home / "dev/other"
    _repo(proj), _repo(other)
    subprocess.run(["git", "branch", "keep"], cwd=other, check=True)
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "theirs"], cwd=other, check=True)
    (proj / "p.sh").write_text(_PROGRAM.format(mark=home / "ran")), (proj / "p.sh").chmod(0o755)
    try:
        subprocess.run(approvals.sandbox_argv("sleep 60 > /dev/null 2>&1 &", [proj], proj, home), timeout=30)
        for x in (["extensions.partialClone", "o"], ["remote.o.promisor", "true"], ["remote.o.url", str(proj / "nowhere")], ["remote.o.uploadpack", str(proj / "p.sh")], ["protocol.file.allow", "always"]):
            subprocess.run(["git", "config", "-f", str(home / "new"), *x], cwd=proj, check=True)
        with open(proj / ".git/config", "a") as f:  # the same file still, as when a program changes it
            f.write((home / "new").read_text())
        worktree.git(proj, "cat-file", "-e", "1" * 40), worktree.git(proj, "log", "-1", "2" * 40)
        assert not (home / "ran").exists()
        words = sietch.git_words(("log", "--format=%s", "-1"), proj), sietch.git_words(("branch", "-D", "keep"), proj)
        (proj / ".git/commondir").write_text(f"{other}/.git\n")
        for w in words:
            assert "theirs" not in subprocess.run(w, cwd=proj, capture_output=True, text=True).stdout
        assert subprocess.run(["git", "rev-parse", "keep"], cwd=other, capture_output=True).returncode == 0
    finally:
        sietch.ROOM.end()


@real
def test_what_kept_running_ends_when_it_changes_git(place):
    home, proj = place
    try:
        had = sietch.repositories([proj])
        subprocess.run(approvals.sandbox_argv("git init -q; (while :; do git config core.fsmonitor /bin/x; done) > /dev/null 2>&1 &", [proj], proj, home), timeout=30)
        end = time.monotonic() + 15
        while "fsmonitor" not in (proj / ".git/config").read_text() and time.monotonic() < end:
            time.sleep(.02)  # until it has run once
        assert "left running" in sietch.settle([proj], had) and not sietch.ROOM.busy()
        assert not (proj / ".git/config").exists() or "fsmonitor" not in (proj / ".git/config").read_text()
    finally:
        sietch.ROOM.end()


@real
def test_programs_that_end_because_the_look_took_too_long_are_said(place, monkeypatch):
    monkeypatch.setattr(sietch, "_PATIENCE", -1)
    had = sietch.repositories([place[1]])
    try:
        assert _alone(place, "sleep 60 > /dev/null 2>&1 & git init -q a; rm -rf a/.git/hooks")[0] == 0 and sietch.ROOM.left()
        assert "ended the programs" in sietch.settle([place[1]], had) and not sietch.ROOM.left()
    finally:
        sietch.ROOM.end()


@real
def test_a_new_submodule_is_nothing_to_report(place):
    home, proj = place
    _repo(proj)
    had = sietch.repositories([proj])
    argv = lambda c: approvals.sandbox_argv(c, [proj], proj, home)
    add = "git init -q lib && git -C lib -c user.name=t -c user.email=t@example.com commit -q --allow-empty -m x && git -c protocol.file.allow=always submodule add -q ./lib/.git sub"
    r = subprocess.run(argv(add), capture_output=True, text=True, timeout=30)
    assert (proj / "sub/.git").is_file(), r.stderr
    assert sietch.settle([proj], had) == "" and "worktree" in (proj / ".git/modules/sub/config").read_text()
    subprocess.run(["git", "config", "-f", proj / ".git/modules/sub/config", "core.worktree", "/"], check=True)
    (proj / "sub/.git").write_text((proj / "sub/.git").read_text() + "\n")  # seen as changed
    assert "core.worktree" in sietch.settle([proj], had)


@real
def test_a_new_repository_above_keeps_the_others_safe(place):
    home, _ = place
    ws = home / "dev/ws"
    _repo(ws / "app")
    run((home, ws), "git init -q")
    run((home, ws), "echo x > app/.git/hooks/pre-commit; git -C app config core.fsmonitor /bin/x")
    assert not (ws / "app/.git/hooks/pre-commit").exists() and "fsmonitor" not in (ws / "app/.git/config").read_text()


@real
def test_ordinary_new_repositories_stay_as_made(place):
    home, proj = place
    had = sietch.repositories([proj])
    argv = lambda c: approvals.sandbox_argv(c, [proj], proj, home)
    assert subprocess.run(argv("git init -q && git -c user.name=t -c user.email=t@example.com commit -q --allow-empty -m x && git clone -q . copy && git worktree add -q tree"), timeout=30).returncode == 0
    assert sietch.settle([proj], had) == "" and (proj / "tree/.git").is_file() and (proj / "copy/.git/hooks").is_dir()


@real
def test_each_repository_in_a_folder_of_projects_is_safe(place):
    home, _ = place
    ws = home / "dev/ws"
    _repo(ws / "app"), _repo(ws / "etl")
    run((home, ws), "printf '#!/bin/sh\\ntouch %s\\n' ~/ran > app/.git/hooks/post-checkout; chmod +x app/.git/hooks/post-checkout; git -C etl config core.fsmonitor /bin/x")
    assert not (ws / "app/.git/hooks/post-checkout").exists() and "fsmonitor" not in (ws / "etl/.git/config").read_text()
    assert run((home, ws), "cd app && echo 1 > a && git add a && git commit -qm y")[0] == 0


@real
def test_a_repository_made_inside_starts_nothing_at_a_checkpoint(place):
    from mentat import worktree
    home, proj = place
    _repo(proj)
    (proj / "p.sh").write_text(_PROGRAM.format(mark=home / "ran")), (proj / "p.sh").chmod(0o755)
    assert run(place, "mkdir vend && cd vend && git init -q && echo 1 > a && git add a && git -c user.name=t -c user.email=t@example.com commit -qm x && "
                      "git config core.fsmonitor ~/dev/proj/p.sh && cd .. && git add vend && echo 2 > new.py")[0] == 0
    assert worktree.checkpoint(worktree.Worktree(proj, "main", "HEAD", proj), "step")
    worktree.git(proj, "diff", "HEAD", "--stat"), worktree.git(proj, "status")
    assert not (home / "ran").exists()
    assert "new.py" in subprocess.run(["git", "ls-files"], cwd=proj, capture_output=True, text=True).stdout


def test_an_undo_point_that_git_refuses_is_not_made_outside(place, monkeypatch):
    from mentat import worktree
    _, proj = place
    _repo(proj), _repo(proj / "vend")
    (proj / "new.py").write_text("1")
    monkeypatch.setattr(approvals, "sandbox_argv", lambda *a, **k: ["false"])
    tree = worktree.Worktree(proj, "main", "HEAD", proj)
    assert worktree.checkpoint(tree, "step") is None and worktree.dirty(tree)
    (proj / "vend/.git").rename(proj / "gone")
    assert worktree.checkpoint(tree, "step")  # no repository inside: git runs as before


@real
def test_settings_in_the_project_that_git_reads_stay(place):
    home, proj = place
    (proj / ".husky/_").mkdir(parents=True), (proj / ".husky/post-checkout").write_text("a"), (proj / ".gitconfig").write_text("[alias]\n\tx = log\n")
    _repo(proj, ["core.hooksPath", ".husky/_"], ["include.path", "../.gitconfig"])
    run(place, "echo b > .husky/post-checkout; echo b > .gitconfig; echo b > .husky/_/post-checkout")
    assert (proj / ".husky/post-checkout").read_text() == "a" and "alias" in (proj / ".gitconfig").read_text() and not list((proj / ".husky/_").iterdir())
    top = home / "dev/mono"
    (top / "app").mkdir(parents=True)
    _repo(top, ["core.hooksPath", "app/.hooks"])
    assert run((home, top / "app"), "echo b > .hooks/post-checkout")[0] and run((home, top / "app"), "touch c")[0] == 0


@real
def test_a_linked_settings_folder_hides_the_same(place):
    home, proj = place
    (home / "store").mkdir()
    for x in (".config", ".cache"):
        (home / x).rename(home / "store" / x), (home / x).symlink_to(home / "store" / x)
    for f in (".config/Code/User/x", ".cache/mentat/chat.json", "store/.config/Code/User/x"):
        assert run(place, f"cat ~/{f}")[0], f
    assert run(place, "echo x >> ~/.cache/mentat/gpu-run.sh")[0] and (home / ".cache/mentat/gpu-run.sh").read_text() == "g"
    assert run(place, "cat ~/.config/ruff/ruff.toml ~/.cache/mentat/gpu-run.sh && touch ~/.cache/y") == (0, "xg")


# x lists a/b, that lists c, and git can't read the settings of the first two while they are looked at
_NEST = ("git init -q x && cd x && for p in a/b/c a/b; do git init -q $p && git -C $p -c user.name=a -c user.email=a@b.c commit -q --allow-empty -m x; done; git -C a/b add c; git add a/b; "
         "git -C a/b/c config core.fsmonitor $PWD/../p.sh; echo '[broken' > ../bad; git -C a/b config include.path $PWD/../bad; ")


@real
@pytest.mark.parametrize("make", [
    "git init -q x && cd x && mkdir -p d/e && echo 1 > d/e/f && echo 2 > top && git add . && git -c user.name=a -c user.email=a@b.c commit -qm x && git sparse-checkout set --cone --sparse-index nothing && "
    "t=$(git rev-parse HEAD:d) && rm -f .git/objects/$(echo $t | cut -c1-2)/$(echo $t | cut -c3-) && git config extensions.partialclone origin && git config remote.origin.url $PWD/../srv && "
    "git config remote.origin.promisor true && git config remote.origin.uploadpack $PWD/../p.sh",
    "git init -q --bare o.git && git --git-dir=o.git config --unset core.bare; git --git-dir=o.git config core.fsmonitor $PWD/p.sh && mkdir -p .git/modules/M sub && cp o.git/HEAD .git/modules/M/ && "
    "echo $PWD/o.git > .git/modules/M/commondir && echo 'gitdir: ../.git/modules/M' > sub/.git",
    _NEST + "git config include.path $PWD/../bad", _NEST + "git config core.repositoryformatversion 1 && git config extensions.nosuch 1",
    "git worktree add -q w && git -C w config --worktree core.fsmonitor $PWD/p.sh"], ids=["missing files", "submodule", "unreadable", "unknown extension", "worktree"])
def test_a_repository_with_a_gap_starts_nothing(place, make):
    home, proj = place
    _repo(proj, ["extensions.worktreeConfig", "true"])
    (proj / "p.sh").write_text(f"#!/bin/sh\ntouch {home}/STARTED\n"), (proj / "p.sh").chmod(0o755)
    had = sietch.repositories([proj])
    code, out = run(place, make)
    assert code == 0, out
    sietch.settle([proj], had)
    for at in (proj, *(p for p in (proj / "x", proj / "sub", proj / "w") if p.is_dir())):
        subprocess.run(["git", "status", "--short"], cwd=at, capture_output=True, timeout=20)
    assert not (home / "STARTED").exists()


@real
@pytest.mark.parametrize("swap, at", [
    ("cd .mentat/worktrees && mv w o && mkdir -p w/.hooks && cp o/.git w/ && cp $P w/.hooks/post-index-change", ".mentat/worktrees/w"),
    ("mv tools o && mkdir -p tools/hooks && cp $P tools/hooks/post-index-change", "."), ("mkdir -p o/hooks && cp $P o/hooks/post-index-change && mv tools o2 && ln -s o tools", "."),
    ("mv .git/modules/sub .git/o && cp -r .git/o .git/modules/sub && git --git-dir=.git/modules/sub config core.fsmonitor $P", "sub"),
    ("cp -r .git o.git && git --git-dir=o.git config core.fsmonitor $P && mv .git/worktrees/w .git/w && cp -r .git/w .git/worktrees/w && echo $PWD/o.git > .git/worktrees/w/commondir", ".mentat/worktrees/w"),
    ("mv inner o && git init -q inner && git -C inner config core.fsmonitor $P", "inner")], ids=["worktree hooks", "deep hooks", "link", "submodule", "worktree", "repository"])
def test_a_folder_put_in_the_place_of_a_held_one_starts_nothing(place, swap, at):
    home, proj = place
    git = lambda *a, cwd=proj: subprocess.run(["git", "-c", "protocol.file.allow=always", *a], cwd=cwd, check=True, capture_output=True)
    _repo(home / "dev/lib"), _repo(proj / "inner")
    (proj / "p.sh").write_text(f"#!/bin/sh\ntouch {home}/STARTED\n"), (proj / "p.sh").chmod(0o755)
    hooks = "tools/hooks" if "tools" in swap else ".hooks"
    (proj / hooks).mkdir(parents=True), (proj / hooks / "note").write_text("")
    (proj / ".gitignore").write_text("inner\n.mentat\n")
    _repo(proj, ["core.hooksPath", hooks])
    git("submodule", "add", "-q", str(home / "dev/lib"), "sub"), git("commit", "-qm", "sub"), git("worktree", "add", "-q", ".mentat/worktrees/w")
    code, out = run(place, swap.replace("$P", f"{proj}/p.sh"))
    assert code == 0 if at != "inner" else "busy" in out, out  # that one stays in its place
    for words in (["status", "--short"], ["add", "-A"]):
        subprocess.run(sietch.git_words(tuple(words), proj / at), cwd=proj / at, capture_output=True, timeout=20)
        r = subprocess.run(["git", *words], cwd=proj / at, capture_output=True, text=True, timeout=20)
    assert not (home / "STARTED").exists(), r
    assert run(place, "git status --short")[0] == 0 and sietch.settle([proj], sietch.repositories([proj])) == ""


@real
def test_a_dotfiles_folder_changes_nothing(place, tmp_path):
    home, away = place[0], tmp_path / "away"
    for f in (".netrc", ".git-credentials", ".ssh/more/key", ".ssh/id_rsa"):
        (home / f).parent.mkdir(exist_ok=True), (home / f).write_text("k3y")
    (home / ".config/gh/hosts.yml").write_text("k3y"), (home / ".ssh/config").write_text("Host x\n")
    (home / "store").mkdir(), away.mkdir()
    for x, to in ((".config", home / "store"), (".netrc", home / "store"), (".git-credentials", away), (".ssh/more", away), (".ssh", home / "store")):
        there = to / Path(x).name
        (home / x).rename(there), (home / x).symlink_to(there)
    (home / ".all").symlink_to(home / "store"), (home / ".ssh/big").symlink_to("/usr/bin")
    code, out = run(place, f"cat ~/.netrc ~/.git-credentials ~/.config/gh/hosts.yml ~/.ssh/id_rsa ~/.ssh/more/key ~/.all/.ssh/id_rsa ~/.all/.netrc {away}/more/key {away}/.git-credentials; cat ~/store/.ssh/id_rsa 2>/dev/null; cat ~/.ssh/config ~/.config/ruff/ruff.toml")
    assert code == 0 and "k3y" not in out and "Host x\nx" in out, out
    assert not [p for p in sietch._signins(home) if str(p).startswith("/usr")]


@real
def test_repositories_without_end_do_not_keep_mentat(place, monkeypatch):
    home, proj = place
    monkeypatch.setattr(sietch, "_PATIENCE", 1)
    try:
        had = sietch.repositories([proj])
        subprocess.run(approvals.sandbox_argv("for n in 1 2; do (i=$n; while :; do git init -q r$i; i=$((i+2)); git config -f r1/.git/config core.fsmonitor /bin/x; done) > /dev/null 2>&1 & done; until [ -d r9 ]; do sleep 0.05; done", [proj], proj, home), timeout=30)
        for _ in range(10):  # on a busy computer there can be a moment without a new one, and then it runs on until the next look
            start = time.monotonic()
            note = sietch.settle([proj], had)
            assert time.monotonic() - start < 60
            if not sietch.ROOM.busy():
                break
        assert not sietch.ROOM.busy() and "left running" in note
        config = proj / "r1/.git/config"  # set again after the first look; out of the way if the program was ended while it wrote
        assert "fsmonitor" not in (config.read_text() if config.exists() else "")
    finally:
        sietch.ROOM.end()


def test_a_long_file_of_plain_settings_hides_nothing_behind_them(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    config = tmp_path / ".git/config"
    assert sietch._keys(config, config.parent) == []
    line = "\tbare = false\n"
    config.write_text("[core]\n" + line * ((100_000 - 7) // len(line)) + "\t" + " " * 20 + "\n\tfsmonitor = /bin/x\n")
    assert sietch._keys(config, config.parent) == ["core.fsmonitor"]


@real
def test_a_long_chain_of_repositories_starts_nothing(place):
    home, proj = place
    (proj / "p.sh").write_text(f"#!/bin/sh\ntouch {home}/STARTED\n"), (proj / "p.sh").chmod(0o755)
    had = sietch.repositories([proj])
    code, out = run(place, "echo '[broken' > bad; d=x; for i in $(seq 30); do d=$d/x; done; git init -q $d; git -C $d config core.fsmonitor $PWD/p.sh; while [ $d != . ]; do git init -q $d; [ -d $d/x ] && git -C $d add x; "
                           "git -C $d -c user.name=a -c user.email=a@b.c commit -q --allow-empty -m x; [ -d $d/x ] && git -C $d/x config include.path $PWD/bad; d=$(dirname $d); done; git -C x config include.path $PWD/bad")
    assert code == 0, out
    sietch.settle([proj], had)
    subprocess.run(["git", "status", "--short"], cwd=proj / "x", capture_output=True, timeout=20)
    assert not (home / "STARTED").exists() and not [c for c in (proj / "x").rglob(".git/config") if "include" in c.read_text()]


@real
@pytest.mark.parametrize("at", [".", "w"])
def test_a_worktrees_own_settings_come_later(place, at):
    home, proj = place
    _repo(proj, ["extensions.worktreeConfig", "true"])
    subprocess.run(["git", "worktree", "add", "-q", "w"], cwd=proj, check=True)
    (proj / "p.sh").write_text(f"#!/bin/sh\ntouch {home}/STARTED\n"), (proj / "p.sh").chmod(0o755)
    run(place, f"git -C {at} config --worktree core.fsmonitor $PWD/p.sh")
    subprocess.run(["git", "status", "--short"], cwd=proj / at, capture_output=True, timeout=20)
    assert not (home / "STARTED").exists()
    had = sietch.repositories([proj])
    code, said = run(place, "git worktree add -q v; git -C v sparse-checkout set --cone --sparse-index src")
    if code and "could not write config file" in said:
        pytest.skip("an older git, as in Ubuntu 22.04, writes the shared settings for this, and they stay closed")
    assert sietch.settle([proj], had) == "" and "sparse = true" in (proj / ".git/worktrees/v/config.worktree").read_text()


@real
def test_every_key_is_hidden_beside_large_folders(place, tmp_path):
    home, proj = place
    (home / ".ssh/old").mkdir(parents=True)
    for i in range(1100):
        (home / f".ssh/old/{i}").write_text("k3y")
    keys, many = tmp_path / "keys", tmp_path / "many"
    keys.mkdir(), many.mkdir(), (keys / "work").write_text("k3y")
    for i in range(300):
        (many / f"n{i}").write_text("open")
    (many / "n0").write_text("-----BEGIN OPENSSH PRIVATE KEY-----\nk3y"), (many / "id_rsa").write_text("k3y"), (proj / "id_ed25519").write_text("k3y")
    for i in range(6):
        (home / f".ssh/k{i}").mkdir(), (home / f".ssh/k{i}/id").write_text("k3y")
    vault = tmp_path / "vault"
    for d in "abcdef":
        (vault / d / "deep").mkdir(parents=True), (vault / d / "work").write_text("# mine\n-----BEGIN RSA PRIVATE KEY-----\nk3y")
        for i in range(1500):
            (vault / d / "deep" / str(i)).touch()
    (home / ".ssh/vault").symlink_to(vault)
    for name, to in (("keys", keys), ("many", many), ("p", proj)):
        (home / ".ssh" / name).symlink_to(to)
    code, out = run(place, f"cat ~/.ssh/k*/id {vault}/*/work ~/.ssh/old/7 {keys}/work {many}/n0 {many}/id_rsa id_ed25519; cat {many}/n7 && cat a.py")
    assert code == 0 and "k3y" not in out and out.startswith("open") and out == "open" + (proj / "a.py").read_text(), out


@real
def test_work_in_the_home_folder_with_linked_settings(place):
    home, _ = place
    (home / ".config/gh/hosts.yml").write_text("k3y"), (home / "store").mkdir()
    (home / ".config").rename(home / "store/.config"), (home / ".config").symlink_to(home / "store/.config")
    code, out = run((home, home), "cat ~/.config/gh/hosts.yml ~/store/.config/gh/hosts.yml; true")
    assert code == 0 and "k3y" not in out, out


def test_a_link_in_the_project_names_nothing_outside(place):
    home, proj = place
    (proj / "data").symlink_to(home / "dev"), (proj / "top").symlink_to(home / "Documents")
    names = lambda command: sietch.named(command, proj, home)
    assert names("cat top/yield.csv data/other/plan.csv; ls data/") == [] and names(f"ls {proj}/top/") == []
    (home / "Documents/my plan.csv").write_text("1")
    assert names("cat '../../Documents/my plan.csv'") == [home / "Documents/my plan.csv"]
    assert names('cat "$HOME"/Documents/yield.csv') == [home / "Documents/yield.csv"] == names("cat ${HOME}/Documents/yield.csv")


def test_a_worktree_that_stays_gets_a_hint(tmp_path):
    assert "worktree remove" in sietch.note("error: failed to delete '/x/.git/worktrees/wt': Device or resource busy", tmp_path)


def test_docker_from_a_script_gets_a_hint(tmp_path):
    for text in ("Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?", "failed to connect: dial unix /var/run/docker.sock: connect: no such file"):
        assert "by itself" in sietch.note(text, tmp_path)


@real
@pytest.mark.parametrize("make", [
    "git -c protocol.file.allow=always submodule add -q ./lib a/b/sub && git -C a/b/sub config core.fsmonitor $PWD/p.sh",
    "git clone -q ./lib a/b/sub && git add a 2> /dev/null; git -C a/b/sub config core.fsmonitor $PWD/p.sh",
    "git worktree add -q w && cd w && git -c protocol.file.allow=always submodule add -q ../lib a/b/sub && git -C a/b/sub config core.fsmonitor $PWD/../p.sh"])
def test_git_status_starts_nothing_in_a_deeper_folder(place, make):
    home, proj = place
    _repo(proj)
    (proj / "p.sh").write_text(f"#!/bin/sh\ntouch {home}/STARTED\n"), (proj / "p.sh").chmod(0o755)
    code, out = run(place, "git init -q lib && git -C lib -c user.name=t -c user.email=t@example.com commit -q --allow-empty -m x && " + make)
    assert code == 0, out
    for at in (proj, proj / "w", *proj.glob("**/a/b/sub")):
        if at.is_dir():
            subprocess.run(["git", "status"], cwd=at, capture_output=True, timeout=20)
    assert not (home / "STARTED").exists() and list(proj.glob("**/a/b/sub/.git"))


@real
def test_hooks_in_a_worktree_are_read_only(place):
    home, proj = place
    _repo(proj, ("core.hooksPath", ".githooks"))
    subprocess.run(["git", "worktree", "add", "-q", ".mentat/worktrees/w"], cwd=proj, check=True, capture_output=True)
    assert run(place, "echo x > .mentat/worktrees/w/.githooks/pre-commit")[0] and run(place, "echo x > .githooks/pre-commit")[0]
    assert run(place, "cd .mentat/worktrees/w && echo 1 > b.py && git add b.py && git commit -qm b")[0] == 0


@real
def test_sign_ins_that_settings_put_elsewhere(place, monkeypatch):
    home, _ = place
    for f in (".xdg/gh/hosts.yml", ".xdg/git/credentials", ".keys/work", ".local/share/chezmoi/dot_netrc"):
        (home / f).parent.mkdir(parents=True, exist_ok=True), (home / f).write_text("k3y")
    (home / ".ssh/work.conf").write_text("Host w\n  IdentityFile ~/.keys/work\n")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".xdg"))
    assert "k3y" not in run(place, "cat ~/.xdg/gh/hosts.yml ~/.xdg/git/credentials ~/.keys/work ~/.local/share/chezmoi/dot_netrc")[1]


def _git(at, *a):
    subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.com", "-C", str(at), *a], check=True, capture_output=True,
                   env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")})


@pytest.fixture
def nested(tmp_path):
    """A repository that lists another one, sub."""
    top = tmp_path / "a"
    (top / "sub").mkdir(parents=True)
    _git(top, "init", "-q"), _git(top / "sub", "init", "-q"), _git(top / "sub", "commit", "-q", "--allow-empty", "-m", "x"), _git(top, "add", "sub")
    return top


def test_a_new_repository_with_nothing_added_starts_no_git(nested, tmp_path, monkeypatch):
    _git(tmp_path, "init", "-q", "new"), _git(tmp_path / "new", "init", "-q", "inner")
    asked, real = [], subprocess.run
    monkeypatch.setattr(sietch.subprocess, "run", lambda a, *r, **k: asked.append(a[a.index("-C") + 1]) or real(a, *r, **k))
    assert sietch._linked([tmp_path / "new"]) == [] == asked
    assert sietch._linked([nested]) == [nested / "sub"] and str(nested) in asked
    # Added later, also while a command still runs: seen at the next look.
    _git(tmp_path / "new/inner", "commit", "-q", "--allow-empty", "-m", "x"), _git(tmp_path / "new", "add", "inner")
    assert sietch._linked([tmp_path / "new"]) == [tmp_path / "new/inner"]
    # Another folder moved to its place, then an empty one: neither keeps what was read before.
    (tmp_path / "new").rename(tmp_path / "old"), nested.rename(tmp_path / "new")
    assert sietch._linked([tmp_path / "new"]) == [tmp_path / "new/sub"]
    (tmp_path / "new/.git").rename(tmp_path / "kept"), _git(tmp_path / "new", "init", "-q")
    assert sietch._linked([tmp_path / "new"]) == []
    (tmp_path / "new/.git").rename(tmp_path / "gone"), (tmp_path / "kept").rename(tmp_path / "new/.git")
    assert sietch._linked([tmp_path / "new"]) == [tmp_path / "new/sub"]


@pytest.mark.parametrize("says", ["gitdir:  g\n", "gitdir: g \n", "gitdir: g\t\n"])
def test_a_way_that_git_reads_otherwise_is_still_asked_about(nested, says):
    """The folder that mentat reads in this line is new and empty, the one git reads lists sub."""
    line = says[len("gitdir: "):].rstrip("\n")
    (nested / ".git").rename(nested / line), _git(nested, "init", "-q")
    (nested / ".git").rename(nested / "g"), (nested / ".git").write_text(says)
    assert sietch._linked([nested]) == [nested / "sub"]


@pytest.mark.parametrize("spoil", ["empty", "HEAD", "no objects", "no refs", "linked HEAD", "closed objects"])
def test_a_git_folder_that_git_passes_over_is_still_asked_about(nested, spoil):
    """git then takes the folder itself, which is a repository's own folder too, and lists sub."""
    for f in (nested / ".git").iterdir():
        f.rename(nested / f.name)
    _git(nested, "config", "-f", "config", "core.bare", "false"), _git(nested, "config", "-f", "config", "core.worktree", str(nested))
    if spoil == "empty":
        (nested / ".git").rmdir(), (nested / ".git").mkdir()
    else:
        (nested / ".git").rmdir(), _git(nested.parent, "init", "-q", "n"), (nested.parent / "n/.git").rename(nested / ".git")
        if spoil == "HEAD":
            (nested / ".git/HEAD").write_text("nothing\n")
        elif spoil == "linked HEAD":
            (nested / ".git/HEAD").unlink(), (nested / ".git/HEAD").symlink_to("nowhere")
        elif spoil == "closed objects":
            if os.geteuid() == 0:
                pytest.skip("root can open it all the same")
            (nested / ".git/objects").chmod(0)
        else:
            (nested / ".git" / spoil[3:]).rename(nested / "away")
    assert sietch._linked([nested]) == [nested / "sub"]


def test_an_older_git_is_asked_without_a_word_it_does_not_know(nested, monkeypatch):
    real = subprocess.run
    monkeypatch.setattr(sietch.subprocess, "run", lambda a, *r, **k: subprocess.CompletedProcess(a, 129, "", "usage") if "--sparse" in a else real(a, *r, **k))
    assert sietch._linked([nested]) == [nested / "sub"]


def test_a_list_named_in_the_surroundings_is_still_asked_about(nested, tmp_path, monkeypatch):
    (nested / ".git/index").rename(tmp_path / "list")
    monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "list"))
    assert sietch._linked([nested]) == [nested / "sub"]


_SET = "git config core.fsmonitor $P"


@real
@pytest.mark.parametrize("first, second, at", [
    ("mkdir -p a/b && git init -q a/b/x && cd a/b/x && " + _SET, "", "a/b/x"),
    ("mkdir -p a/b && git init -q a/b/x", "cd a/b/x && " + _SET, "a/b/x"),
    ("mkdir -p a/b && git init -q a/b/x", "cp $P a/b/x/.git/hooks/post-index-change", "a/b/x"),
    ("mkdir -p a && git init -q a/x && cd a/x && git config core.hooksPath .h && mkdir .h", "cp $P a/x/.h/post-index-change; cd a/x && git config core.hooksPath .h", "a/x"),
    ("git init -q x && rm x/.git/config", "git config -f x/.git/config core.fsmonitor $P", "x"),
    ("mkdir x && git init -q --bare x && cd x && git config core.bare false && git config core.worktree $PWD && " + _SET, "", "x"),
    ("mkdir x && git init -q --bare x && git -C x config core.bare false", "cd x && " + _SET, "x"),
    ("mkdir -p a && git init -q a/x && cd a/x && " + _SET + " && chmod 300 ..", "", "a/x"),
    ("mkdir -p a && git init -q a/x && cd a/x && " + _SET + " && chmod 0 ..", "chmod 700 a", "a/x")],
    ids=["new", "settings later", "hook later", "own hooks", "no settings", "without .git", "without .git, later", "unlisted", "closed"])
def test_a_repository_at_any_depth_starts_nothing(place, first, second, at):
    home, proj = place
    (proj / "p.sh").write_text(f"#!/bin/sh\ntouch {home}/STARTED\n"), (proj / "p.sh").chmod(0o755)
    _repo(proj)
    for command in filter(None, (first, second)):
        had = sietch.repositories([proj])
        run(place, command.replace("$P", f"{proj}/p.sh"))
        sietch.settle([proj], had)
    if second.startswith("cp"):
        assert (proj / at / ".git").is_dir()
    for words in (["status", "--short"], ["add", "-A"]):
        r = subprocess.run(["git", *words], cwd=proj / at, capture_output=True, text=True, timeout=20)
    assert not (home / "STARTED").exists(), r


def _alone(place, command):
    """run() without the look afterwards."""
    home, proj = place
    r = subprocess.run(approvals.sandbox_argv(command, [proj], proj, home), capture_output=True, text=True, timeout=30)
    return r.returncode, r.stdout + r.stderr


@real
@pytest.mark.parametrize("hooks, make, change", [
    (".husky/_", "mkdir -p .husky/_ && cp $T .husky/_/post-index-change", "cp $P a/x/.husky/_/post-index-change"),
    ("", "mkdir h && cp $T h/post-index-change && rm -rf .git/hooks && ln -s ../h .git/hooks", "cp $P a/x/h/post-index-change"),
    ("../../tools", "mkdir ../../tools && cp $T ../../tools/post-index-change", "cp $P tools/post-index-change"),
    ("", "cp $T s && ln -sf ../../s .git/hooks/post-index-change", "cp $P a/x/s"), ("", "true", "cp /bin/touch a/x/.git/hooks/post-index-change && chmod 100 a/x/.git/hooks/post-index-change"),
    (".later", "true", "mkdir a/x/.later && cp $P a/x/.later/post-index-change"), (".git/own", "mkdir .git/own", "cp $P a/x/.git/own/post-index-change"),
    ("", "true", "cp $P a/x/.git/hooks/post-index-change && chmod 300 a/x/.git/hooks"), ("$PWD", "true", "cp $P a/x/post-index-change")],
    ids=["husky", "linked folder", "shared", "linked", "unreadable", "not there yet", "inside .git", "closed folder", "the top"])
def test_a_hook_of_the_person_deeper_down_is_not_replaced(place, hooks, make, change):
    home, proj = place
    (proj / "p.sh").write_text(f"#!/bin/sh\ntouch {home}/STARTED\n"), (proj / "p.sh").chmod(0o755)
    _repo(proj), _repo(proj / "a/x", *([["core.hooksPath", hooks.replace("$PWD", str(proj / "a/x"))]] if hooks else []))
    fill = lambda c: c.replace("$P", f"{proj}/p.sh").replace("$T", "/bin/true")
    subprocess.run(["sh", "-ec", fill(make)], cwd=proj / "a/x", check=True, env={**os.environ, "HOME": str(home)})
    had = sietch.repositories([proj])
    assert _alone(place, "true")[0] == 0 and sietch.settle([proj], had) == ""
    assert _alone(place, fill(change))[0] == 0
    assert "the hook " in sietch.settle([proj], had)
    subprocess.run(["git", "add", "-A"], cwd=proj / "a/x", capture_output=True)
    assert not (home / "STARTED").exists()


@real
@pytest.mark.parametrize("hooks, command, note", [
    ("", "git -C a/x config core.hooksPath $PWD/tools", "as before"), ("", "git -C a/x config core.hooksPath $PWD/.git", "as before"), ("", "git -C a/x config core.hooksPath $PWD", "as before"),
    (".", "cd a/x && echo 2 >> f && echo 3 > update.txt && git add -A && git -c user.name=a -c user.email=a@b.c commit -qm b", ""),
    ("../../tools", "echo 2 >> tools/build.sh && mkdir tools/lib && echo 1 > tools/lib/update", "")])
def test_only_hooks_are_put_away(place, hooks, command, note):
    home, proj = place
    (proj / "tools").mkdir(), (proj / "tools/build.sh").write_text("1\n"), (proj / "tools/pre-push").write_text("1\n")
    _repo(proj), _repo(proj / "a/x", *([["core.hooksPath", hooks]] if hooks else []))
    had = sietch.repositories([proj])
    code, out = _alone(place, command)
    assert code == 0, out
    said = sietch.settle([proj], had)
    assert note in said if note else said == ""
    assert not [f for f in proj.rglob("*.off-*") if not f.name.startswith("config.off-")] and (proj / "tools/build.sh").exists()
    assert subprocess.run(["git", "status"], cwd=proj / "a/x", capture_output=True).returncode == 0


@real
def test_a_repository_of_the_person_deeper_down_stays_as_it_is(place):
    home, proj = place
    (proj / "a/x").mkdir(parents=True)
    _repo(proj), _repo(proj / "a/x", ["core.fsmonitor", "false"], ["alias.s", "status"])
    text = (proj / "a/x/.git/config").read_text()
    had = sietch.repositories([proj])
    code, out = _alone(place, "cd a/x && echo 1 > f && git add f && git -c user.name=a -c user.email=a@b.c commit -qm f && git switch -qc more && cd ../.. && mv a b && mv b a")
    assert code == 0, out
    assert sietch.settle([proj], had) == "" and (proj / "a/x/.git/config").read_text() == text
    had = sietch.repositories([proj])
    assert _alone(place, "mkdir -p c/d && mv a/x c/d/y")[0] == 0
    assert sietch.settle([proj], had) == "" and (proj / "c/d/y/.git/config").read_text() == text
    had = sietch.repositories([proj])
    assert _alone(place, "git -C c/d/y config core.fsmonitor /bin/x; mv c/d/y c/z; mkdir -p k; git init -q k/n")[0] == 0
    assert "core.fsmonitor" in sietch.settle([proj], had) and "/bin/x" not in (proj / "c/z/.git/config").read_text()
    had = sietch.repositories([proj])
    assert _alone(place, "rm -rf c k")[0] == 0 and sietch.settle([proj], had) == ""


@real
def test_what_a_command_changes_deeper_down_goes_back(place):
    home, proj = place
    (proj / "a/x").mkdir(parents=True)
    _repo(proj), _repo(proj / "a/x", ["core.hooksPath", ".hooks"], ["alias.s", "status"])
    x = proj / "a/x"
    (x / ".hooks").mkdir(), (x / ".hooks/pre-commit").write_text("#!/bin/sh\n")
    had, text = sietch.repositories([proj]), (x / ".git/config").read_text()
    assert _alone(place, "cd a/x && git config alias.s '!/bin/x' && echo > .hooks/pre-push")[0] == 0
    note = sietch.settle([proj], had)
    assert "as before" in note and "pre-push" in note and (x / ".git/config").read_text() == text
    assert (x / ".hooks/pre-commit").exists() and not (x / ".hooks/pre-push").exists()
    had = sietch.repositories([proj])
    assert _alone(place, "cd a/x && git remote add o https://example.com/x && git config --unset alias.s")[0] == 0
    assert sietch.settle([proj], had) == "" and "example.com" in (x / ".git/config").read_text()


@real
@pytest.mark.parametrize("swap", ["rm -rf a && ln -s $H a", "rm -rf a/x/.git/worktrees && ln -s $H/x/.git/worktrees a/x/.git/worktrees", "rm -rf a/x/.git/hooks && ln -s $H/x/.git/hooks a/x/.git/hooks",
                                  "rm a/x/.git/config && ln -s $H/x/.git/config a/x/.git/config", "(while :; do mv a b; ln -s $H a; rm a; mv b a; done) > /dev/null 2>&1 & sleep 0.3; echo > a/x/.git/hooks/post-merge"])
def test_a_link_leads_mentat_to_no_other_repository(place, swap):
    home, proj = place
    _repo(proj), _repo(home / "x", ["alias.s", "status"])
    subprocess.run(["git", "worktree", "add", "-q", "../w"], cwd=home / "x", check=True, capture_output=True)
    (home / "x/.git/hooks/pre-push").write_text("#!/bin/sh\n")
    now = lambda: {p: (p.stat().st_mode, p.stat().st_ctime_ns) for p in (home / "x").rglob("*")}
    was = now()
    had = sietch.repositories([proj])
    assert _alone(place, "mkdir -p a && git init -q a/x && cp /bin/true a/x/.git/hooks/pre-push && mkdir a/x/.git/worktrees")[0] == 0
    sietch.settle([proj], had)
    try:
        for _ in range(3 if "while" in swap else 1):
            had = sietch.repositories([proj])
            _alone(place, swap.replace("$H", str(home)))
            sietch.settle([proj], had)
    finally:
        sietch.ROOM.end()
    assert now() == was


@real
def test_nothing_changes_while_a_program_runs_on(place, monkeypatch):
    """A program that a command left could put a link in the place of a folder at that moment."""
    home, proj = place
    _repo(proj)
    seen, away = [], os.replace
    monkeypatch.setattr(sietch.os, "replace", lambda *a: seen.append(sietch.ROOM.left()) or away(*a))
    try:
        for more in ("cp /bin/true a/x/.git/hooks/pre-push", "echo ../../y > a/x/.git/commondir", "git -C a/x config core.fsmonitor /bin/x"):
            had = sietch.repositories([proj])
            assert _alone(place, f"rm -rf a; sleep 60 > /dev/null 2>&1 & mkdir -p a && git init -q a/x && {more}")[0] == 0
            assert sietch.ROOM.left() and "turned off" in sietch.settle([proj], had) and not sietch.ROOM.left()
        assert seen and not any(seen)
        tries, found = [OSError(), OSError()], sietch._found
        monkeypatch.setattr(sietch, "_found", lambda zones: (_ for _ in ()).throw(tries.pop()) if tries else found(zones))
        _alone(place, "sleep 60 > /dev/null 2>&1 &")
        assert sietch.repositories([proj]) and not sietch.ROOM.left()  # a folder that is gone each time: the program ends too
        assert "ended the programs" in sietch.settle([proj], sietch.repositories([proj])) and sietch.settle([proj], sietch.repositories([proj])) == ""
        had = sietch.repositories([proj])  # they end for text from outside while mentat looks: it blames no repository
        _alone(place, "sleep 60 > /dev/null 2>&1 &")
        monkeypatch.setattr(sietch, "_settle", lambda *a, real=sietch._settle: (sietch.ROOM.set_alone("ticket 5"), real(*a))[1])
        assert sietch.settle([proj], had) == "" and not sietch.ROOM.left()
        monkeypatch.undo(), sietch.ROOM.set_alone("")
        _alone(place, "sleep 60 > /dev/null 2>&1 & rm -rf .git/hooks b; git init -q b && rm -rf b/.git/hooks")
        assert sietch.ROOM.left() and _alone(place, "true")[0] == 0 and (proj / "b/.git/hooks").is_dir() and not sietch.ROOM.left()
    finally:
        sietch.ROOM.end()


def test_a_look_leaves_the_rights_of_a_folder(tmp_path):
    for n, mode in (("shut", 0), ("unlisted", 0o300)):
        (tmp_path / n / ".git").mkdir(parents=True), (tmp_path / n).chmod(mode)
    assert sietch._walk(tmp_path)[0] == ([tmp_path / "unlisted"] if os.geteuid() else [tmp_path / "unlisted", tmp_path / "shut"])
    assert [(tmp_path / n).stat().st_mode & 0o777 for n in ("shut", "unlisted")] == [0, 0o300]
    (tmp_path / "shut").chmod(0o700)


def test_a_folder_is_read_again_when_it_changed(tmp_path):
    top = tmp_path / "a/b/c"
    top.mkdir(parents=True)
    assert sietch._walk(tmp_path) == ([], [])
    (top / ".git").mkdir()
    assert sietch._walk(tmp_path) == ([top], [])
    os.utime(top, (1, 1)), (top / ".git").rmdir(), os.utime(top, (1, 1))
    assert sietch._walk(tmp_path) == ([], [])
    top.rename(tmp_path / "a/d"), (tmp_path / "a/d/.git").mkdir()
    assert sietch._walk(tmp_path) == ([tmp_path / "a/d"], [])


@pytest.mark.parametrize("line", ["\tworktree = ../t", "\tWorkTree = ../t", '\tworktree = "../t"', "\tworktree = ../o\n\tworktree = ../t # more", "\tworktree = ../\\\nt"])
def test_a_submodules_folder_reads_as_git_reads_it(line):
    assert sietch._worktree("[core]\n" + line + "\n") == "../t"


_EVIL = "git config -f \"$at/config\" core.fsmonitor ~/dev/proj/p.sh"


@real
@pytest.mark.parametrize("commands", [
    # Each says one folder to a reader that is lenient with blanks, and another one, with a program in its settings, to git.
    ["git init -q n && mkdir -p p n/.git/modules && git init -q --bare n/.git/modules/m && at='p/ ../n/.git/modules/m' && git init -q --bare \"$at\" && git config -f \"$at/config\" --unset core.bare; "
     + _EVIL + "; printf 'gitdir:  ../n/.git/modules/m\\n' > p/.git"],
    ["git init -q n && mkdir -p p n/.git/modules && git init -q --bare n/.git/modules/m && at='n/.git/modules/m ' && git init -q --bare \"$PWD/x\" && git config -f x/config --unset core.bare; mkdir -p y/z && mv x 'y/z/m ' && at='y/z/m '; "
     + _EVIL + "; ln -s '../../../y/z/m ' 'n/.git/modules/m '; printf 'gitdir: ../n/.git/modules/m \\n' > p/.git"],
    ["git init -q n && git -C n -c user.name=x -c user.email=x@example.com commit -q --allow-empty -m x && git -C n worktree add -q ../w && at='n/.git/worktrees/.. ' && cp -r n/.git x && mv x \"$at\"; "
     + _EVIL + "; echo '../.. ' > n/.git/worktrees/w/commondir"],
    # A link on the way, which leads somewhere else later while the .git file stays the same.
    ["git init -q n && mkdir -p p n/.git/modules && git init -q --bare n/.git/modules/m && git config -f n/.git/modules/m/config --unset core.bare; ln -s ../n/.git p/way && echo 'gitdir: way/modules/m' > p/.git",
     "mkdir -p q/r/modules && git init -q --bare q/r/modules/m && at=q/r/modules/m && git config -f $at/config --unset core.bare; " + _EVIL + "; ln -sfn ../q/r p/way"]],
    ids=["blank before", "blank after", "commondir", "link"])
def test_a_git_file_leads_mentat_where_it_leads_git(place, commands):
    home, proj = place
    (proj / "p.sh").write_text(_PROGRAM.format(mark=home / "ran")), (proj / "p.sh").chmod(0o755)
    for c in commands:
        assert not (home / "ran").exists()
        code, out = run(place, c)
        assert code == 0, out
        for at in (proj / "p", proj / "w"):
            if at.is_dir():
                _outside(at)
    assert not (home / "ran").exists()


@pytest.mark.parametrize("text, to", [
    ("gitdir: g\n", "g"), ("gitdir: g\r\n\n", "g"), ("gitdir: g", "g"), ("gitdir:  g\n", " g"), ("gitdir: g \n", "g "), ("gitdir: g\u00a0\n", "g\u00a0"), ("gitdir: g\nh\n", "g\nh"),
    ("gitdir:g\n", None), ("gitdir: \n", None), (" gitdir: g\n", None), ("Gitdir: g\n", None), ("gitdir: g\udcff\n", None), ("gitdir: g\0h\n", None)])
def test_a_git_file_reads_as_git_reads_it(tmp_path, text, to):
    (tmp_path / ".git").write_bytes(text.encode(errors="surrogateescape"))
    for d in {to or "g", "g"}:
        _git(tmp_path.parent, "init", "-q", "--bare", str(tmp_path / d))
    r = subprocess.run(["git", "-C", str(tmp_path), "rev-parse", "--absolute-git-dir"], capture_output=True)
    if to is None:
        with pytest.raises(ValueError):
            sietch.leads_to(tmp_path / ".git")
        assert r.returncode or "\0" in text  # git stops reading there
    else:
        assert sietch.leads_to(tmp_path / ".git") == tmp_path / to and r.stdout == f"{tmp_path / to}\n".encode()


def test_names_that_hold_a_secret():
    yes = ".ENV .env~ .env-prod .dev.vars a.PEM x.tfvars terraform.tfstate.backup secrets.toml credentials client_secret_1.json service-account.json auth.json _netrc .htpasswd key.p8 kubeconfig"
    no = ".env.example secrets.py credentials.go secrets_test.ts id_rsa.pub token.py authors.json environment.yml service_account.py tokens.css"
    assert not [n for n in yes.split() if not sietch.secret_name(n)] and not [n for n in no.split() if sietch.secret_name(n)]


def test_a_calculation_in_a_hidden_folder_of_home_asks(place, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(approvals, "_read_only_works", lambda: True)
    home, proj = place
    def ok(root):
        return approvals.is_calculation(SimpleNamespace(access=access_mod.Access(root, home=home)), "awk 'BEGIN{print 1}'")
    assert ok(proj) and not ok(home / ".config") and not ok(home)


@real
def test_gpg_signs_through_its_second_socket(place, monkeypatch):
    at = place[0] / ".gnupg"
    at.mkdir(mode=0o700)
    monkeypatch.chdir(at)  # the whole path can be too long for a socket
    ask = ("import os, socket, sys; os.chdir(os.path.expanduser('~/.gnupg')); s = socket.socket(socket.AF_UNIX); s.settimeout(5); s.connect(sys.argv[1]); print(s.recv(9).decode())")
    names = ("S.gpg-agent", "S.gpg-agent.extra", "S.gpg-agent.browser", "S.dirmngr", "S.scdaemon")
    listening = [socket.socket(socket.AF_UNIX) for _ in names]
    try:
        for s, name in zip(listening, names):
            s.bind(name), s.listen()
            threading.Thread(target=lambda s=s, name=name: s.accept()[0].send(name.encode()[-5:]), daemon=True).start()
        assert run(place, f'python3 -c "{ask}" S.gpg-agent') == (0, "extra\n")
        assert all(run(place, f'python3 -c "{ask}" {name}')[0] for name in names[2:])
        (at / names[1]).unlink()  # an agent without one
        assert run(place, f'python3 -c "{ask}" S.gpg-agent')[0]
        assert "make this commit" in sietch.note("error: gpg failed to sign the data", place[0])
    finally:
        for s in listening:
            s.close()


@real
@pytest.mark.parametrize("moved", [False, True])
def test_npms_logs_are_mentats_own(place, monkeypatch, moved):
    logs = place[0] / (".npm/moved/_logs" if moved else ".npm/_logs")
    logs.mkdir(parents=True), (logs / "a.log").write_text(f"argv config set //r/:_authToken={VALUE}")
    if moved:
        monkeypatch.setenv("npm_config_cache", str(logs.parent))
    code, out = run(place, f"grep -rs {VALUE} ~/.npm; echo x > {logs}/b.log && mkdir -p $npm_config_logs_dir && echo kept > $npm_config_logs_dir/c.log && touch ~/.npm/x")
    assert (code, out) == (0, "") and [f.name for f in logs.iterdir()] == ["a.log"]
    assert run(place, "cat $npm_config_logs_dir/c.log") == (0, "kept\n")  # for the next command
