import io
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from mentat import cli, models, release, system, windows, ollama
from mentat.system import Runner


# ---------- tiers ----------

@pytest.mark.parametrize("vram,expected", [
    (None, "cpu"), (4, "cpu"), (5.9, "cpu"), (6, "small"), (8, "small"), (12, "medium"),
    (15.4, "medium"), (15.5, "large"), (16, "large"), (24, "large"), (80, "large"),
])
def test_pick_tier(vram, expected):
    assert models.pick_tier(vram).name == expected


def test_get_tier_override_and_auto():
    assert models.get_tier("large", 4).name == "large"
    assert models.get_tier("auto", 16).name == "large"
    with pytest.raises(ValueError):
        models.get_tier("huge", 16)


def test_setup_downloads_the_model_the_agent_runs_on_this_hardware():
    """#493: setup picked qwen3:8b on a 16 GB laptop with no GPU while the agent's cpu tier runs qwen3.5:4b."""
    from mentat import hardware
    for vram in (None, *(n / 2 for n in range(49))):  # 0 to 24 GB in half steps
        hw, tier = hardware.pick(vram), models.get_tier("auto", vram)
        assert (hw.model, hw.context) == (tier.model, tier.context), vram  # #949
    assert [hardware.pick(n).model for n in (6, 9.9, 10, 11.9, 12)] == ["qwen3.5:4b"] * 2 + ["qwen3.5:9b"] * 2 + ["gemma4:12b"]
    for vram in (None, 0, 4, 5.9):
        hw, tier = hardware.pick(vram), models.get_tier("auto", vram)
        assert hw.name == tier.name == "cpu" and (tier.model, tier.context) == (hw.model, hw.context)
    for vram in (6, 12, 24):  # where cpu ends agrees too
        assert (hardware.pick(vram).name == "cpu") == (models.pick_tier(vram).name == "cpu")


def test_tiers_ordered_by_size():
    sizes = [models.TIERS[n].min_vram_gb for n in models.ORDER]
    assert sizes == sorted(sizes)


# ---------- hardware parsing ----------

def test_parse_nvidia_smi_single_and_multi():
    assert system.parse_nvidia_smi("NVIDIA GeForce RTX 4060 Ti, 16380\n") == ("NVIDIA GeForce RTX 4060 Ti", 16.0)
    multi = "GPU A, 8192\nGPU B, 24576\n"
    assert system.parse_nvidia_smi(multi) == ("GPU B", 24.0)
    assert system.parse_nvidia_smi("") is None
    assert system.parse_nvidia_smi("No devices were found") is None


def test_parse_meminfo():
    assert system.parse_meminfo("MemTotal:       31751260 kB\nMemFree: 1 kB\n") == 30.3


# ---------- Windows helpers ----------

def test_has_user():
    assert windows.has_user("alice\n")
    assert not windows.has_user("root\n")
    assert not windows.has_user("")


# ---------- CLI ----------

def fake_machine(os_name="linux", vram=16.0):
    return system.Machine(os_name, "GPU" if vram else None, vram, 32.0)


def test_setup_dry_run_linux(monkeypatch, capsys):
    monkeypatch.setattr(cli, "detect", lambda: fake_machine())
    monkeypatch.setattr(ollama, "installed", lambda: False)
    assert cli.main(["setup", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "Model qwen3.8:27b-q3" in out and out.count("would download it for llama.cpp") == 1
    monkeypatch.setattr(cli, "detect", lambda: fake_machine(vram=12.0))
    assert cli.main(["setup", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "Model gemma4:12b" in out and "eviewer" not in out
    assert "qwen3.5:4b" not in out  # the swap is downloaded only when someone switches to it
    assert "would add mentat to your apps" in out and "VS Code" not in out


def test_setup_dry_run_linux_without_a_gpu(monkeypatch, capsys):
    """A laptop with no GPU has vram None; setup must not compare it with a number (TypeError on a real laptop)."""
    monkeypatch.setattr(cli, "detect", lambda: fake_machine("linux", None))
    monkeypatch.setattr(ollama, "installed", lambda: False)
    assert cli.main(["setup", "--dry-run"]) == 0
    assert "TypeError" not in capsys.readouterr().out


def test_use_saves_the_model_for_both(monkeypatch):
    monkeypatch.delenv("MENTAT_SETTINGS")
    monkeypatch.setattr(cli, "detect", lambda: fake_machine())
    monkeypatch.setattr(cli.engine, "complete", lambda m: True)
    assert cli.main(["use", "qwen3:4b"]) == 0 and cli.settings.load()["model"] == "qwen3:4b"


def test_setup_tier_override(monkeypatch, capsys):
    monkeypatch.setattr(cli, "detect", lambda: fake_machine(vram=8.0))
    monkeypatch.setattr(ollama, "installed", lambda: True)
    assert cli.main(["setup", "--dry-run", "--tier", "large"]) == 0
    out = capsys.readouterr().out
    assert "qwen3.8:27b-q3" in out and "partly on the CPU" in out


def test_wsl_script_installs_git_when_missing(monkeypatch, capsys):
    monkeypatch.setattr(cli, "detect", lambda: fake_machine("windows", 8.0))
    monkeypatch.setattr(windows, "distros", lambda: ["Ubuntu"])
    assert cli.main(["setup", "--dry-run", "--source", "git+https://example.invalid/x"]) == 0
    out = capsys.readouterr().out
    assert "command -v git" in out and "apt-get install" in out
    assert out.index("command -v git") < out.index("uvx --quiet --no-cache")


def test_setup_windows_dry_run_forwards_tier(monkeypatch, capsys):
    monkeypatch.setattr(cli, "detect", lambda: fake_machine("windows", 8.0))
    monkeypatch.setattr(windows, "distros", lambda: ["Ubuntu"])
    assert cli.main(["setup", "--dry-run", "--source", "git+https://example.invalid/x"]) == 0
    out = capsys.readouterr().out
    assert "VS Code" not in out
    assert "mentat setup --from-windows --tier small --yes" in out


def test_setup_rejects_macos(monkeypatch):
    monkeypatch.setattr(cli, "detect", lambda: fake_machine("macos"))
    assert cli.main(["setup", "--dry-run"]) == 1


def test_models_command(monkeypatch, capsys):
    monkeypatch.setattr(cli, "detect", lambda: fake_machine(vram=24.0))
    assert cli.main(["models"]) == 0
    out = capsys.readouterr().out
    assert "qwen3.8:27b-q3" in out and "<- fits" in out.split("qwen3.8:27b-q3")[1].splitlines()[0]


# ---------- VS Code version check and WSL fallback ----------

# ---------- CLI ----------



from mentat import demo  # its own tests: tests/test_demo.py


# Model downloads: tests/test_sources.py


def test_install_self(monkeypatch, tmp_path):
    import shutil
    calls = []
    r = Runner()
    monkeypatch.setenv("XDG_BIN_HOME", str(tmp_path))
    monkeypatch.setattr(windows, "own_source", lambda: None)
    monkeypatch.setattr(r, "run", lambda cmd, **kw: calls.append(cmd))
    monkeypatch.setattr(shutil, "which", lambda n: "/usr/bin/uv" if n == "uv" else None)
    cli.install_self(r)
    assert calls[0][:3] == ["uv", "tool", "install"] and calls[0][-1] == demo.SOURCE
    calls.clear()
    monkeypatch.setattr(shutil, "which", lambda n: "/x/" + n)  # already installed
    cli.install_self(r)
    assert calls == []


def test_install_self_ignores_ephemeral_uvx_and_verifies_version(monkeypatch, tmp_path):
    import shutil, subprocess
    calls = []
    update_envs = []
    verified = []
    r = Runner()
    monkeypatch.setenv("XDG_BIN_HOME", str(tmp_path))
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}/usr/bin")
    monkeypatch.setattr(windows, "own_source", lambda: "git+https://example.invalid/own@123")

    def fake_run(cmd, **kw):
        calls.append(cmd)
        if len(cmd) >= 3 and cmd[1:3] == ["tool", "update-shell"]:
            update_envs.append(kw.get("env"))
        if cmd[:3] == ["uv", "tool", "install"]:
            bin_path = tmp_path / "mentat"
            bin_path.write_text("#!/bin/sh\n")
            bin_path.chmod(0o755)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(r, "run", fake_run)
    monkeypatch.setattr(shutil, "which", lambda n: "/usr/bin/uv" if n == "uv" else "/home/u/.cache/uv/archive-v0/abc/bin/mentat")
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: verified.append(cmd) or subprocess.CompletedProcess(cmd, 0, "0.1.0", ""))

    assert cli.install_self(r) is True
    assert calls[0] == ["uv", "tool", "install", "--force", "--quiet", "--no-cache", "--link-mode=copy", *release.PYTHON, "git+https://example.invalid/own@123"]
    assert calls[1] == ["/usr/bin/uv", "tool", "update-shell"]
    assert str(tmp_path) not in (update_envs[0] or {}).get("PATH", "").split(os.pathsep)
    assert verified == [[str(tmp_path / "mentat"), "--version"]]


@pytest.mark.parametrize("rc, said, shown", [
    (0, "Updated configuration file: /home/u/.bashrc\n", False),
    (2, "error: The executable directory `/home/u/.local/bin` is not in PATH, but the Bash configuration files are already\n       up-to-date\n", False),
    (2, "error: Permission denied\n", True)])
def test_a_second_install_shows_no_error_about_the_path(monkeypatch, tmp_path, capsys, rc, said, shown):
    import shutil, subprocess
    r = Runner()
    monkeypatch.setenv("XDG_BIN_HOME", str(tmp_path))
    monkeypatch.setattr(shutil, "which", lambda n: "/usr/bin/uv" if n == "uv" else None)

    def fake_run(cmd, **kw):
        if cmd[1:3] == ["tool", "update-shell"]:
            assert kw["capture"]  # else uv writes to the terminal itself
            return subprocess.CompletedProcess(cmd, rc, "", said)
        (tmp_path / "mentat").write_text("#!/bin/sh\n")
        (tmp_path / "mentat").chmod(0o755)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(r, "run", fake_run)
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "0.1.0", ""))
    assert cli.install_self(r, source="x") is True
    out = "".join(capsys.readouterr())
    assert ("Permission denied" in out) is shown and "up-to-date" not in out


def test_install_self_source_precedence(monkeypatch, tmp_path):
    import shutil, subprocess
    calls = []
    r = Runner()
    monkeypatch.setenv("XDG_BIN_HOME", str(tmp_path))
    bin_path = tmp_path / "mentat"
    bin_path.write_text("#!/bin/sh\n")
    bin_path.chmod(0o755)
    monkeypatch.setattr(r, "run", lambda cmd, **kw: calls.append(cmd) or subprocess.CompletedProcess(cmd, 0))
    monkeypatch.setattr(shutil, "which", lambda n: "/usr/bin/uv" if n == "uv" else None)
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "0.1.0", ""))

    monkeypatch.setattr(windows, "own_source", lambda: "git+https://example.invalid/own")
    assert cli.install_self(r, source="git+https://example.invalid/explicit") is True
    assert calls[0][-1] == "git+https://example.invalid/explicit"

    calls.clear()
    bin_path.unlink()
    assert cli.install_self(r) is False  # binary missing after install
    assert calls[0][-1] == "git+https://example.invalid/own"

    calls.clear()
    monkeypatch.setattr(windows, "own_source", lambda: None)
    cli.install_self(r)
    assert calls[0][-1] == demo.SOURCE


def test_install_self_failure_stops_setup_linux(monkeypatch, tmp_path, capsys):
    import argparse, shutil, subprocess
    monkeypatch.setenv("XDG_BIN_HOME", str(tmp_path))
    monkeypatch.setattr(windows, "own_source", lambda: None)
    monkeypatch.setattr(shutil, "which", lambda n: "/usr/bin/uv" if n == "uv" else None)
    r = Runner()

    # 1. uv tool install fails
    monkeypatch.setattr(r, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1))
    assert cli.install_self(r) is False

    # 2. uv tool install succeeds, but mentat --version fails
    def fake_run_ok(cmd, **kw):
        if cmd[:3] == ["uv", "tool", "install"]:
            bin_path = tmp_path / "mentat"
            bin_path.write_text("#!/bin/sh\n")
            bin_path.chmod(0o755)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(r, "run", fake_run_ok)
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", "broken"))
    assert cli.install_self(r) is False

    # 3. setup_linux returns 1 without printing "Done. Try it:"
    for name, reply in (("install", "installed"), ("start", ""), ("check", {"tok_s": 50, "tools": True})):
        monkeypatch.setattr(cli.engine, name, lambda *a, reply=reply: reply)
    monkeypatch.setattr(cli.enginebuild, "system_libraries", lambda r: None)
    monkeypatch.setattr(cli, "download_model", lambda r, m, *a: m)
    args = argparse.Namespace(from_windows=True, source="git+x", tier="auto", model=None)
    capsys.readouterr()
    rc = cli.setup_linux(r, cli.TIERS["small"], fake_machine("wsl", 8.0), args)
    out = capsys.readouterr().out
    assert rc == 1
    assert "Done. Try it:" not in out


def test_cli_imports_without_unix_only_os_calls():
    """Native Windows has no os.sysconf/geteuid/uname; importing the CLI must not need them."""
    import subprocess, sys
    src = Path(__file__).parent.parent / "src"
    code = (
        "import os, sys\n"
        f"sys.path.insert(0, {str(src)!r})\n"
        "for n in ('sysconf', 'geteuid', 'uname', 'killpg', 'getpgid'):\n"
        "    if hasattr(os, n): delattr(os, n)\n"
        "from mentat import cli\n"
        "print('ok')\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert out.stdout.strip() == "ok", out.stderr


def test_merged_wslconfig_keeps_other_keys():
    new = windows.merged_wslconfig("[wsl2]\nmemory=4GB\nautoProxy=false\n[experimental]\nsparseVhd=true\n")
    assert "memory=4GB" in new and "sparseVhd=true" in new
    assert "autoProxy=false" in new  # keys we do not manage are left alone
    assert new.index("dnsTunneling=true") < new.index("[experimental]")
    assert windows.merged_wslconfig("").splitlines()[0] == "[wsl2]"
    assert windows.merged_wslconfig("[user]\ndefault=Ubuntu\n").count("[wsl2]") == 1


def test_resolv_conf_from_windows_dns():
    assert windows.resolv_conf(["10.1.2.3", "8.8.8.8"], "corp.example") == (
        "search corp.example\nnameserver 10.1.2.3\nnameserver 8.8.8.8\n")  # no duplicate fallback
    assert windows.resolv_conf(["1.1.1.1"], "") == "nameserver 1.1.1.1\nnameserver 8.8.8.8\n"


def test_wslconfig_is_in_the_windows_profile(monkeypatch, tmp_path):
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "windows-user"))
    monkeypatch.setenv("USER", "a-different-ubuntu-name")
    assert windows.wslconfig_path() == tmp_path / "windows-user" / ".wslconfig"


def test_usable_dns_drops_link_local_and_ipv6_keeps_order():
    got = windows.usable_dns(["10.1.1.1", "fec0:0:0:ffff::1", "169.254.1.2", "10.1.1.1", "8.8.4.4", "fe80::1"])
    assert got == ["10.1.1.1", "8.8.4.4"]


def test_vpn_adapter_dns_ranks_above_wifi():
    text = ("Wi-Fi|35|Intel Wi-Fi 6 AX201|192.168.1.1\n"
            "Ethernet 2|6|PANGP Virtual Ethernet Adapter|10.9.8.7,10.9.8.6\n"
            "Loopback|75|Software Loopback|\n")
    assert windows.rank_dns(windows.parse_dns_rows(text)) == ["10.9.8.7", "10.9.8.6", "192.168.1.1"]
    # without a VPN adapter the lowest metric wins
    assert windows.rank_dns([("a x", 50, ["1.1.1.1"]), ("b y", 10, ["2.2.2.2"])]) == ["2.2.2.2", "1.1.1.1"]


def _probe(tmp_path, getent_ok=True, curl="ok"):
    """Run NET_PROBE with fake getent and curl on PATH. curl: ok, fail, missing."""
    import subprocess
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    (bin_ / "getent").write_text(f"#!/bin/sh\nexit {0 if getent_ok else 2}\n")
    (bin_ / "curl").unlink(missing_ok=True)
    if curl != "missing":
        (bin_ / "curl").write_text("#!/bin/sh\n" + ("exit 0\n" if curl == "ok" else "echo 'Connection timed out' >&2; exit 28\n"))
    for f in bin_.iterdir():
        f.chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_}:/usr/bin:/bin" if curl != "missing" else str(bin_) + ":/nonexistent"}
    return subprocess.run(["/bin/sh", "-s"], input=windows.NET_PROBE, capture_output=True, text=True, env=env)


def test_net_probe_is_a_shell_script_that_needs_no_python(tmp_path):
    assert _probe(tmp_path).returncode == 0
    res = _probe(tmp_path, getent_ok=False)
    assert res.returncode != 0 and res.stderr.startswith("DNS lookup of github.com failed")  # ensure_network keys on this
    res = _probe(tmp_path, curl="fail")
    assert res.returncode != 0 and "Connection timed out" in res.stderr
    assert _probe(tmp_path, curl="missing").returncode == 0  # cannot check is not "offline"


def test_only_dns_failures_trigger_the_dns_fix(monkeypatch, capsys):
    monkeypatch.setattr(windows, "wsl_probe", lambda: "https://registry.ollama.ai/v2/: timed out")
    called = []
    monkeypatch.setattr(windows, "fix_resolv", lambda r: called.append(1) or [])
    monkeypatch.setattr(windows, "wslconfig_path", lambda: (_ for _ in ()).throw(AssertionError("must not touch .wslconfig")))
    windows.ensure_network(Runner())
    assert not called and "Setup continues" in capsys.readouterr().out


def test_root_steps_go_through_wsl_root_when_started_from_windows(monkeypatch):
    monkeypatch.delenv("MENTAT_ROOT_VIA_WSL", raising=False)
    assert system.root_via_wsl() == []
    monkeypatch.setenv("MENTAT_ROOT_VIA_WSL", "Ubuntu")
    assert system.sudo_prefix() == ["wsl.exe", "-d", "Ubuntu", "-u", "root", "--"]
    assert system.sudo_prefix(non_interactive=True) == system.sudo_prefix()  # no stray "-n" after wsl.exe
    monkeypatch.delenv("MENTAT_ROOT_VIA_WSL")
    assert system.sudo_prefix(non_interactive=True)[-1:] in (["-n"], [])


def test_root_steps_in_windows_mode_never_shells_out_to_sudo(monkeypatch, tmp_path):
    """Started from Windows (MENTAT_ROOT_VIA_WSL set), every root step must go through `wsl.exe -u root`."""
    import subprocess
    monkeypatch.setenv("MENTAT_ROOT_VIA_WSL", "Ubuntu")
    seen = []
    def fake_run(cmd, *a, **k):
        seen.append(list(cmd) if not isinstance(cmd, str) else [cmd])
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(ollama, "DROPIN", tmp_path / "override.conf")
    ollama.DROPIN.write_text("")
    r = Runner()
    ollama.remove_config(r)
    r.write(tmp_path / "x" / "f", "data", sudo=True)
    offline_cmds = [*system.sudo_prefix(), "systemctl", "daemon-reload"]
    assert offline_cmds[:6] == ["wsl.exe", "-d", "Ubuntu", "-u", "root", "--"]
    assert seen, "nothing ran"
    assert not any("sudo" in c for c in seen), seen
    assert all(c[0] == "wsl.exe" for c in seen), seen


def test_wsl_script_probes_root_route_before_switching_to_it(monkeypatch, capsys):
    monkeypatch.setattr(cli, "detect", lambda: fake_machine("windows", 8.0))
    monkeypatch.setattr(windows, "distros", lambda: ["Ubuntu"])
    assert cli.main(["setup", "--dry-run", "--source", "git+https://example.invalid/x"]) == 0
    out = capsys.readouterr().out
    assert "-u root -- true" in out and "else ROOT=sudo" in out  # falls back to sudo when interop doesn't work
    assert out.index("-u root -- true") < out.index("uvx --quiet --no-cache")
    assert out.count("export MENTAT_ROOT_VIA_WSL") == 1 and out.index("-u root -- true") < out.index("export MENTAT_ROOT_VIA_WSL")


def test_own_source_reads_uv_direct_url(monkeypatch):
    class Dist:
        def read_text(self, name):
            assert name == "direct_url.json"
            return '{"url": "https://github.com/mentat-hq/mentat", "vcs_info": {"vcs": "git", "commit_id": "abc123"}}'
    import importlib.metadata as md
    monkeypatch.setattr(md, "distribution", lambda name: Dist())
    assert windows.own_source() == "git+https://github.com/mentat-hq/mentat@abc123"
    wheel = windows.RELEASES + "v0.2.9/mentat-0.2.9-py3-none-any.whl"
    monkeypatch.setattr(Dist, "read_text", lambda self, name: '{"url": "%s", "archive_info": {}}' % wheel)
    assert windows.own_source() == wheel
    wheel = "file:///home/me/mentat-0.2.9-py3-none-any.whl"  # the offline bundle: no such path in another system
    assert windows.own_source() is None
    monkeypatch.setattr(md, "distribution", lambda name: (_ for _ in ()).throw(md.PackageNotFoundError(name)))
    assert windows.own_source() is None


@pytest.mark.skipif(not shutil.which("bash"), reason="runs the Linux side's shell")
@pytest.mark.parametrize("have, usage, runs", [
    ("0.2.10", "--skip-vscode", "kept"), ("0.2.9", "--skip-vscode", "uvx"), ("0.2.8", "--skip-vscode", "uvx"), ("", "", "uvx"),
    ("1.0.5", "[paths ...]", "uvx"), ("1.0.5", "[paths ...]'; exit 2; '", "uvx")])  # PyPI's other mentat
def test_release_wheel_never_replaces_a_newer_mentat_of_ours_in_linux(tmp_path, have, usage, runs):
    import subprocess
    bin_dir = tmp_path / ".local" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "uvx").write_text('#!/bin/sh\necho "uvx $*"\n')
    if have:
        (bin_dir / "mentat").write_text(
            f"#!/bin/sh\ncase \"$*\" in\n--version) echo {have} ;;\n'setup --help') echo '{usage}' ;;\n*) echo \"kept $*\" ;;\nesac\n")
    for f in bin_dir.iterdir():
        f.chmod(0o755)
    wheel = windows.RELEASES + "v0.2.9/mentat-0.2.9-py3-none-any.whl"
    out = subprocess.run(["bash", "-c", "set -e; " + windows.setup_command(wheel, ["--yes"])], capture_output=True, text=True,
                         env={"HOME": str(tmp_path), "PATH": f"{bin_dir}:/usr/bin:/bin"}, check=True).stdout
    last = out.splitlines()[-1]
    assert last.startswith(runs) and "setup --from-windows --yes" in last
    assert (f"--source {wheel}" in last) == (runs == "uvx")
    assert ("a different program" in out) == (have == "1.0.5")


def _fake_wsl(monkeypatch, listed, users, rc=0, group="sudo:x:27:", uids=("", "1000"), uid1000=""):
    """distros() answers from `listed` in turn; id -un from `users`; id -u NAME from `uids` in turn; getent passwd 1000
    from `uid1000` (exit 2 when empty, like getent); every command returns rc."""
    import subprocess
    calls = []
    uids = list(uids)
    monkeypatch.setattr(windows, "distros", lambda: listed.pop(0) if len(listed) > 1 else listed[0])
    monkeypatch.setattr(windows.sys.stdin, "isatty", lambda: True, raising=False)

    def fake(*a, **k):
        if "getent" in a and "passwd" in a:
            out = uid1000
        elif "getent" in a:
            out = group
        elif "command" in " ".join(a):
            out = "/usr/bin/passwd"
        elif "-u" in a:
            out = uids.pop(0) if len(uids) > 1 else uids[0]
        else:
            out = users.pop(0) if len(users) > 1 else users[0]
        return type("O", (), {"stdout": out + "\n", "returncode": 0 if out.strip() else 2})
    monkeypatch.setattr(windows, "_wsl", fake)

    class R(Runner):
        def run(self, cmd, **kw):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, rc, "", "")
    return R(), calls


def test_fresh_install_never_opens_a_linux_shell_and_creates_the_user(monkeypatch, capsys):
    monkeypatch.setenv("USERNAME", "Alice")
    r, calls = _fake_wsl(monkeypatch, [[], ["Ubuntu"]], ["", "alice\n"])
    assert windows.ensure_wsl(r) is True
    assert ["wsl.exe", "--install", "-d", "Ubuntu", "--no-launch"] in calls
    assert any("useradd" in c and "alice" in c and "sudo" in c for c in calls)
    assert any(c[-3:] == ["passwd", "--", "alice"] for c in calls)
    assert "exit" not in capsys.readouterr().out


def test_nonzero_install_exit_is_fine_when_ubuntu_exists(monkeypatch, capsys):
    r, calls = _fake_wsl(monkeypatch, [[], ["Ubuntu"]], ["alice\n"], rc=1)
    assert windows.ensure_wsl(r) is True
    assert "company policy" not in capsys.readouterr().out


def test_blocked_message_only_when_ubuntu_is_really_missing(monkeypatch, capsys):
    r, _ = _fake_wsl(monkeypatch, [[]], [""], rc=1)
    assert windows.ensure_wsl(r) is False
    said = capsys.readouterr().out
    assert said.index("nobody clicked Yes") < said.index("company policy")  # Windows' question also ends by itself


def test_password_failure_does_not_make_the_user_default(monkeypatch):
    monkeypatch.setenv("USERNAME", "Alice")
    r, calls = _fake_wsl(monkeypatch, [["Ubuntu"]], [""])
    monkeypatch.setattr(r, "run", lambda cmd, **kw: (calls.append(cmd), __import__("subprocess").CompletedProcess(cmd, 1 if "passwd" in cmd else 0, "", ""))[1])
    assert windows.ensure_wsl(r) is False
    assert not any("wsl.conf" in " ".join(c) for c in calls)


def test_linux_username_is_safe(monkeypatch):
    for raw, want in [("Alice Smith", "alicesmith"), ("-rf", "user"), ("9lives", "user"), ("", "user"), ("Root", "user")]:
        monkeypatch.setenv("USERNAME", raw)
        assert windows.linux_username() == want


REAL_WSL_LIST = windows.wsl_list

WSL_LV = (
    "  NAME            STATE           VERSION\n"
    "* docker-desktop  Running         2\n"
    "  Ubuntu-22.04    Stopped         2\n"
    "  Ubuntu-24.04    Running         2\n"
    "  Legacy          Stopped         1\n"
)


def _fake_wsl_list(monkeypatch, text, rc=0, utf16=True):
    import subprocess
    raw = text.encode("utf-16-le") if utf16 else text.encode()
    monkeypatch.setattr(windows.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a[0], rc, raw, b""))


def test_wsl_list_parses_utf16_and_utf8_and_ignores_errors(monkeypatch):
    for utf16 in (True, False):
        _fake_wsl_list(monkeypatch, WSL_LV, utf16=utf16)
        rows = REAL_WSL_LIST()
        assert ("docker-desktop", True, 2) in rows and ("Legacy", False, 1) in rows and len(rows) == 4
    _fake_wsl_list(monkeypatch, "Windows Subsystem for Linux has no installed distributions.\n", rc=1)
    assert REAL_WSL_LIST() == []
    _fake_wsl_list(monkeypatch, "help text with spaces and no table\nanother line here\n")
    assert REAL_WSL_LIST() == []


def test_pick_distro_prefers_the_default_ubuntu_then_plain_then_newest():
    pick = windows.pick_distro
    assert pick([]) == "Ubuntu"
    assert pick([("docker-desktop", True, 2)]) == "Ubuntu"  # not an Ubuntu: install one
    assert pick([("Ubuntu-22.04", False, 2), ("Ubuntu-24.04", False, 2)]) == "Ubuntu-24.04"
    assert pick([("Ubuntu-24.04", False, 2), ("Ubuntu", False, 2)]) == "Ubuntu"
    assert pick([("Ubuntu", False, 2), ("Ubuntu-22.04", True, 2)]) == "Ubuntu-22.04"  # the person's default wins
    assert pick([("Ubuntu-24.04", True, 1)]) == "Ubuntu-24.04"  # WSL 1 is still picked: ensure_wsl explains it
    assert pick([("Ubuntu-9.04", False, 2), ("Ubuntu-24.04", False, 2)]) == "Ubuntu-24.04"


def test_setup_uses_the_existing_ubuntu_everywhere(monkeypatch):
    monkeypatch.setattr(windows, "DISTRO", "Ubuntu")
    monkeypatch.setattr(windows, "wsl_list", lambda: [("Ubuntu-24.04", True, 2)])
    seen = []
    monkeypatch.setattr(windows, "ensure_wsl", lambda r, *a: seen.append(windows.DISTRO) or False)
    windows.setup(Runner(dry_run=True), None, [])
    assert seen == ["Ubuntu-24.04"]
    assert "Ubuntu-24.04" in windows.git_install() and '"Ubuntu "' not in windows.git_install()


def test_wsl1_ubuntu_is_not_used(monkeypatch, capsys):
    monkeypatch.setattr(windows, "DISTRO", "Ubuntu-24.04")
    monkeypatch.setattr(windows, "wsl_list", lambda: [("Ubuntu-24.04", True, 1)])
    assert windows.ensure_wsl(Runner(dry_run=True)) is False
    assert "wsl --set-version Ubuntu-24.04 2" in capsys.readouterr().out


def test_wsl_list_survives_bad_bytes_and_a_bom(monkeypatch):
    import subprocess
    raw = b"\xff\xfe" + "  NAME  STATE  VERSION\n* Ubuntu  Running  2\n".encode("utf-16-le") + b"\x41"
    monkeypatch.setattr(windows.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a[0], 0, raw, b""))
    assert ("Ubuntu", True, 2) in REAL_WSL_LIST()


import pytest


REAL_WSL_SUPPORTS_NAME = windows.wsl_supports_name
REAL_FINISH_FIRST_RUN = windows.finish_first_run


@pytest.fixture(autouse=True)
def _no_real_wsl(monkeypatch):
    """Never run the real wsl.exe from a test, and never leak a picked distro name into the next test."""
    monkeypatch.setattr(windows, "wsl_list", lambda: [])
    monkeypatch.setattr(windows, "wsl_supports_name", lambda: False)
    monkeypatch.setattr(windows, "finish_first_run", lambda r: None)
    monkeypatch.setattr(windows, "read_line", lambda prompt: None)  # nobody answers menus in tests
    monkeypatch.setattr(windows, "DISTRO", windows.DISTRO)


def _fresh_args(**kw):
    import argparse
    base = dict(tier="auto", model=None, yes=True, dry_run=False, 
                source=None, from_windows=False, fresh=True)
    return argparse.Namespace(**{**base, **kw})


def _fresh_env(monkeypatch, os_name="linux", offline_on=False, rc=0):
    from mentat import cli
    log = []
    monkeypatch.setattr(cli, "fresh_reset", lambda r, model: log.append(("reset", model)) or offline_on)
    monkeypatch.setattr(cli, "setup_linux", lambda *a, **k: log.append("setup") or rc)
    monkeypatch.setattr(cli.offline, "turn_on", lambda r: log.append("offline-on"))
    monkeypatch.setattr(cli, "detect", lambda: type("M", (), {"os": os_name, "vram_gb": 16, "ram_gb": 32, "gpu_name": "x"})())
    return cli, log


def test_fresh_needs_the_word_typed_and_yes_does_not_cover_it(monkeypatch):
    cli, log = _fresh_env(monkeypatch)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: False, raising=False)
    assert cli.cmd_setup(_fresh_args()) == 1 and log == []  # --yes, no terminal: refused
    assert cli.cmd_setup(_fresh_args(from_windows=True)) == 1 and log == []  # --from-windows is no shortcut
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda *_: "no")
    assert cli.cmd_setup(_fresh_args()) == 1 and log == []
    monkeypatch.setattr("builtins.input", lambda *_: "fresh")
    assert cli.cmd_setup(_fresh_args()) == 0 and log[0][0] == "reset" and "setup" in log


def test_fresh_restores_offline_mode_and_reports_a_failed_setup(monkeypatch, capsys):
    cli, log = _fresh_env(monkeypatch, offline_on=True)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda *_: "fresh")
    assert cli.cmd_setup(_fresh_args()) == 0 and log[-1] == "offline-on"
    cli, log = _fresh_env(monkeypatch, offline_on=True, rc=1)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True, raising=False)
    assert cli.cmd_setup(_fresh_args()) == 1 and "offline-on" not in log
    cap = capsys.readouterr()
    assert "without --fresh" in cap.out + cap.err


def test_windows_side_only_forwards_fresh(monkeypatch):
    cli, log = _fresh_env(monkeypatch, os_name="windows")
    got = []
    monkeypatch.setattr(cli.windows, "setup", lambda r, source, forward, **kw: got.append(forward) or 0)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda *_: "y")
    assert cli.cmd_setup(_fresh_args()) == 0
    assert "--fresh" in got[0] and log == []  # nothing removed on the Windows side


@pytest.mark.parametrize("rc, no_password, says", [(0, 0, False), (3, 0, True), (0, 1, False)])
def test_the_missing_tools_install_quietly_and_a_failure_shows_all(tmp_path, rc, no_password, says):
    """The script that setup runs in a fresh Linux without git, with stand-ins for its programs."""
    for name, text in {"apt-get": f'echo "Unpacking $*"; exit {rc}', "sudo": 'exec "$@"', "sh": 'exec /bin/sh "$@"', "true": f"exit {no_password}", "rm": "exec /bin/rm \"$@\"", "cat": "exec /bin/cat \"$@\"", "mktemp": "exec /usr/bin/mktemp"}.items():
        (tmp_path / name).write_text(f"#!/bin/sh\n{text}\n")
        (tmp_path / name).chmod(0o755)
    p = subprocess.run(["/bin/bash", "-c", "set -e; " + windows.git_install() + "echo went on"], env={"PATH": str(tmp_path), "MENTAT_YES": "1"},
                       capture_output=True, text=True, timeout=30)
    assert ("Unpacking" in p.stdout) == says and ("went on" in p.stdout) == (not rc and not no_password) and ("Could not install git" in p.stdout) == bool(rc or no_password), p


def test_git_install_script_is_valid_and_handles_apt_and_dnf():
    import subprocess
    script = windows.git_install() + "echo done"
    assert subprocess.run(["bash", "-n"], input=script, text=True, capture_output=True).returncode == 0
    assert "apt-get install -y git tar curl" in script and "dnf install -y git-core tar curl" in script


def test_pick_distro_reuses_a_red_hat_family_distro_after_ubuntu():
    pick = windows.pick_distro
    assert pick([("AlmaLinux-10", False, 2)]) == "AlmaLinux-10"
    assert pick([("AlmaLinux-9", False, 2), ("AlmaLinux-10", False, 2)]) == "AlmaLinux-10"
    assert pick([("RHEL", False, 2), ("docker-desktop", True, 2)]) == "RHEL"
    assert pick([("AlmaLinux-10", True, 2), ("Ubuntu", False, 2)]) == "Ubuntu"  # Ubuntu first, even if Alma is the default
    assert pick([("OracleLinux_9_5", False, 2)]) == "OracleLinux_9_5"
    assert pick([("Debian", True, 2)]) == "Ubuntu"  # not in the plan: install Ubuntu


def test_new_user_group_is_sudo_or_wheel(monkeypatch):
    monkeypatch.setenv("USERNAME", "Alice")
    for group, want in (("sudo:x:27:", "sudo"), ("", "wheel")):
        r, calls = _fake_wsl(monkeypatch, [["Ubuntu"]], [""], group=group)
        windows.create_user(r)
        add = next(c for c in calls if "useradd" in c)
        assert add[add.index("-G") + 1] == want
        assert not any("$" in " ".join(c) for c in calls)  # nothing for an outer shell to expand


def test_new_user_gets_uid_1000_and_the_first_run_is_done_quietly(monkeypatch, capsys):
    import subprocess
    monkeypatch.setenv("USERNAME", "Alice")
    first = []
    monkeypatch.setattr(windows, "finish_first_run", lambda r: first.append(windows.DISTRO))
    monkeypatch.setattr(windows, "DISTRO", "almalinux10-rhel")

    def useradd(calls):
        add = next(c for c in calls if "useradd" in c)
        return add[add.index("useradd"):]  # after `wsl.exe -d X -u root --`

    r, calls = _fake_wsl(monkeypatch, [["almalinux10-rhel"]], ["alice\n"], group="")  # UID 1000 free
    assert windows.create_user(r) is True
    add = useradd(calls)
    assert add[add.index("-u") + 1] == "1000" and add[-2:] == ["--", "alice"]
    assert first == ["almalinux10-rhel"]
    # UID 1000 taken by another account: useradd picks the UID itself
    r, calls = _fake_wsl(monkeypatch, [["almalinux10-rhel"]], ["alice\n"], group="", uid1000="bob:x:1000:1000::/home/bob:/bin/bash")
    assert windows.create_user(r) is True and "-u" not in useradd(calls)
    # user not confirmed after the restart: no first launch
    first.clear()
    r, _ = _fake_wsl(monkeypatch, [["almalinux10-rhel"]], [""], group="")
    assert windows.create_user(r) is False and first == []

    # the quiet first launch: a plain `wsl -d X` (only that runs the OOBE), empty stdin, only when UID 1000 exists
    ran = []
    monkeypatch.setattr(windows.subprocess, "run", lambda cmd, **kw: ran.append((cmd, kw)) or subprocess.CompletedProcess(cmd, 0, b"", b""))
    monkeypatch.setattr(windows, "_wsl", lambda *a, **k: type("O", (), {"stdout": "alice:x:1000:1000::/home/alice:/bin/bash\n"}))
    REAL_FINISH_FIRST_RUN(Runner())
    assert ran[0][0] == ["wsl.exe", "-d", "almalinux10-rhel"]
    assert ran[0][1]["stdin"] == subprocess.DEVNULL and ran[0][1]["timeout"]
    ran.clear()
    monkeypatch.setattr(windows, "_wsl", lambda *a, **k: type("O", (), {"stdout": ""}))
    REAL_FINISH_FIRST_RUN(Runner())
    assert ran == []  # no UID 1000: never start the OOBE, it would ask for a user
    # dry run only prints; a hang or a missing wsl.exe never stops setup
    monkeypatch.setattr(windows, "_wsl", lambda *a, **k: (_ for _ in ()).throw(AssertionError("dry run must not probe")))
    REAL_FINISH_FIRST_RUN(Runner(dry_run=True))
    assert ran == [] and "$ wsl.exe -d almalinux10-rhel" in capsys.readouterr().out
    monkeypatch.setattr(windows, "_wsl", lambda *a, **k: type("O", (), {"stdout": "alice:x:1000:1000::/home/alice:/bin/bash\n"}))
    for err in (subprocess.TimeoutExpired("wsl.exe", 30), OSError("no wsl.exe")):
        monkeypatch.setattr(windows.subprocess, "run", lambda cmd, err=err, **kw: (_ for _ in ()).throw(err))
        REAL_FINISH_FIRST_RUN(Runner())
    assert "took over 30 s" in capsys.readouterr().out


def test_existing_normal_user_is_reused_and_system_account_is_not(monkeypatch):
    monkeypatch.setenv("USERNAME", "Alice")
    r, calls = _fake_wsl(monkeypatch, [["Ubuntu"]], [""], uids=("1001",))
    windows.create_user(r)
    assert any("usermod" in c for c in calls) and not any("useradd" in c for c in calls)
    r, calls = _fake_wsl(monkeypatch, [["Ubuntu"]], [""], uids=("0",))
    assert windows.create_user(r) is False and not any("passwd" in c for c in calls)


def test_inner_setup_runs_with_exec_so_no_outer_shell_expands_the_script(monkeypatch):
    calls = []
    class R(Runner):
        def run(self, cmd, **kw):
            import subprocess
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, "", "")
    windows.run_inside(R(dry_run=True), "git+https://example/x", ["--yes"])
    cmd = calls[-1]
    assert cmd[cmd.index("--exec") + 1:cmd.index("--exec") + 3] == ["bash", "-lc"] and "--" not in cmd[:cmd.index("--exec")]


def test_install_menu_defaults_to_ubuntu_and_offers_alma(monkeypatch, capsys):
    monkeypatch.delenv("MENTAT_DISTRO", raising=False)
    monkeypatch.setattr(windows, "read_line", lambda p: "")  # Enter
    assert windows.choose_install(False) == "Ubuntu"
    assert "AlmaLinux 10" in capsys.readouterr().out
    monkeypatch.setattr(windows, "read_line", lambda p: "2")
    assert windows.choose_install(False) == "AlmaLinux-10"
    monkeypatch.setattr(windows, "read_line", lambda p: None)  # nobody can answer
    assert windows.choose_install(False) == "Ubuntu"
    capsys.readouterr()
    monkeypatch.setattr(windows, "read_line", lambda p: (_ for _ in ()).throw(AssertionError("must not ask")))
    monkeypatch.setattr(windows.sys, "stdin", io.StringIO(""))  # --yes with nobody there (CI, pipes): Ubuntu, and it says why
    assert windows.choose_install(True) == "Ubuntu" and "not asking" in capsys.readouterr().out
    assert windows.choose_install(True, dry_run=True) == "Ubuntu"
    monkeypatch.setenv("MENTAT_DISTRO", "almalinux-10")
    assert windows.choose_install(False) == "AlmaLinux-10"


def test_yes_still_shows_the_menu_when_a_person_is_at_the_terminal(monkeypatch, capsys):
    """A leftover MENTAT_YES=1 in the PowerShell window must not hide the menu."""
    class Tty(io.StringIO):
        def isatty(self):
            return True
    monkeypatch.delenv("MENTAT_DISTRO", raising=False)
    monkeypatch.setattr(windows.sys, "stdin", Tty(""))
    monkeypatch.setattr(windows, "read_line", lambda p: "2")
    assert windows.choose_install(True) == "AlmaLinux-10"
    assert "Which one should it install?" in capsys.readouterr().out
    monkeypatch.setattr(windows, "read_line", lambda p: None)  # the terminal went away mid-question
    assert windows.choose_install(True) == "Ubuntu" and "Nobody could answer" in capsys.readouterr().out
    monkeypatch.setenv("MENTAT_DISTRO", "ubuntu")
    monkeypatch.setattr(windows, "read_line", lambda p: (_ for _ in ()).throw(AssertionError("must not ask")))
    assert windows.choose_install(False) == "Ubuntu" and "MENTAT_DISTRO is set" in capsys.readouterr().out


def test_alma_install_updates_wsl_once_and_retries_only_when_wsl_works(monkeypatch, capsys):
    monkeypatch.setattr(windows, "DISTRO", "Ubuntu")
    monkeypatch.setattr(windows, "choose_install", lambda *a: "AlmaLinux-10")
    monkeypatch.setattr(windows, "wsl_supports_name", lambda: False)
    monkeypatch.setattr(windows, "wsl_list", lambda: [("Debian", True, 2)])  # WSL itself works
    r, calls = _fake_wsl(monkeypatch, [[], [], ["AlmaLinux-10"]], ["alice\n"], rc=1)
    assert windows.ensure_wsl(r) is True
    assert windows.DISTRO == "AlmaLinux-10"
    assert ["wsl.exe", "--update"] in calls
    assert calls.count(["wsl.exe", "--install", "-d", "AlmaLinux-10", "--no-launch"]) == 2
    # WSL not working yet (just enabled, restart needed): no update, and the Alma-specific message, not the policy text
    monkeypatch.setattr(windows, "DISTRO", "Ubuntu")
    monkeypatch.setattr(windows, "wsl_list", lambda: [])
    r, calls = _fake_wsl(monkeypatch, [[]], [""], rc=1)
    assert windows.ensure_wsl(r) is False
    assert ["wsl.exe", "--update"] not in calls
    out = capsys.readouterr().out
    assert "Could not install AlmaLinux-10" in out and "company policy" not in out


def test_before_a_restart_setup_shows_the_line_to_paste_with_your_choice_in_it(monkeypatch, capsys):
    monkeypatch.setattr(windows, "DISTRO", "Ubuntu")
    monkeypatch.setattr(windows, "wsl_supports_name", lambda: True)
    monkeypatch.setattr(windows, "wsl_list", lambda: [])
    monkeypatch.setattr(windows, "read_line", lambda p: "2")
    for name in ("MENTAT_DISTRO", "MENTAT_YES", "MENTAT_REF"):
        monkeypatch.delenv(name, raising=False)
    r, _ = _fake_wsl(monkeypatch, [[]], [""], rc=0)
    assert windows.ensure_wsl(r) is False
    out = capsys.readouterr().out
    assert "is installed" not in out and "needs a restart before it can install almalinux10-rhel" in out
    assert "\n    $env:MENTAT_DISTRO='AlmaLinux-10'; irm https://github.com/mentat-hq/mentat/releases/latest/download/install.ps1 | iex\n" in out
    monkeypatch.setenv("MENTAT_DISTRO", "AlmaLinux-10")  # what the line sets: no question the second time
    monkeypatch.setattr(windows, "read_line", lambda p: (_ for _ in ()).throw(AssertionError("must not ask")))
    assert windows.choose_install(False) == "AlmaLinux-10"
    monkeypatch.setenv("MENTAT_REF", "it's")
    assert "$env:MENTAT_REF='it''s'; irm " in windows.paste_again()


def test_a_linux_that_does_not_start_is_said_in_wsls_own_words_and_never_taken_for_a_user(monkeypatch, capsys):
    monkeypatch.setattr(windows, "DISTRO", "almalinux10-rhel")
    monkeypatch.setattr(windows, "choose_distro", lambda *a: ("almalinux10-rhel", False))
    r, calls = _fake_wsl(monkeypatch, [["almalinux10-rhel"]], [""])
    says = "Catastrophic failure\nError code: Wsl/Service/E_UNEXPECTED\n"
    monkeypatch.setattr(windows, "_wsl", lambda *a, **k: subprocess.CompletedProcess(a, 1, says, ""))
    monkeypatch.setattr(windows, "ensure_network", lambda r: pytest.fail("the network isn't the reason"))
    assert windows.setup(r, None, []) == 0
    out = capsys.readouterr().out
    assert "almalinux10-rhel doesn't start. WSL says:\n\n    Catastrophic failure\n    Error code: Wsl/Service/E_UNEXPECTED\n" in out
    assert "needs a processor with AVX2" in out and "proxy" not in out and not calls
    assert windows.whoami() == ""
    for name, user in (("alice", "alice"), ("-u", ""), ("two words", ""), ("root", "root")):
        monkeypatch.setattr(windows, "_wsl", lambda *a, name=name, **k: subprocess.CompletedProcess(a, 0, name + "\n", ""))
        assert windows.whoami() == user


def test_an_old_processor_gets_no_almalinux_10(monkeypatch, capsys):
    monkeypatch.setattr(windows, "DISTRO", "Ubuntu")
    monkeypatch.setattr(windows, "choose_install", lambda *a: "AlmaLinux-10")
    monkeypatch.setattr(windows, "has_avx2", lambda: False)
    r, calls = _fake_wsl(monkeypatch, [[]], [""])
    assert windows.ensure_wsl(r) is False and not calls
    out = capsys.readouterr().out
    assert "too old for AlmaLinux 10, take Ubuntu" in out and "$env:MENTAT_DISTRO='Ubuntu'; irm " in out


def test_a_processor_that_cannot_run_the_engine_is_said_plainly(tmp_path):
    from mentat import enginebuild
    server = tmp_path / "llama-server"
    server.write_text("#!/bin/sh\nkill -ILL $$\n")
    server.chmod(0o755)
    assert enginebuild._runs(server, "cpu") == "this computer's processor can't run the model engine"


def test_menu_reprompts_on_unknown_answers_and_env_accepts_aliases(monkeypatch, capsys):
    monkeypatch.delenv("MENTAT_DISTRO", raising=False)
    answers = iter(["q", "alma"])
    monkeypatch.setattr(windows, "read_line", lambda p: next(answers))
    assert windows.choose_install(False) == "AlmaLinux-10"
    assert "Type 1 for Ubuntu or 2" in capsys.readouterr().out
    monkeypatch.setenv("MENTAT_DISTRO", "AlmaLinux 10")
    assert windows.choose_install(True) == "AlmaLinux-10"
    monkeypatch.setenv("MENTAT_DISTRO", "debian")
    assert windows.choose_install(True) == "Ubuntu" and "not recognised" in capsys.readouterr().out


def test_wsl_supports_name_decoding_and_errors(monkeypatch):
    import subprocess
    new_help = (
        "    --install [Distro] [Options...]\n"
        "        Options:\n"
        "            --no-launch, -n\n"
        "            --name <Name>\n"
        "    --mount <Disk>\n"
        "            --name <Name>\n"
    ).encode("utf-16-le")
    old_help = (
        "    --install [Distro] [Options...]\n"
        "        Options:\n"
        "            --no-launch, -n\n"
        "            --web-download\n"
        "    --mount <Disk>\n"
        "            --name <Name>\n"
    ).encode("utf-16-le")
    monkeypatch.setattr(windows.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a[0], 0, new_help, b""))
    assert REAL_WSL_SUPPORTS_NAME() is True
    monkeypatch.setattr(windows.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a[0], 0, old_help, b""))
    assert REAL_WSL_SUPPORTS_NAME() is False
    def fail(*a, **k):
        raise OSError("missing")
    monkeypatch.setattr(windows.subprocess, "run", fail)
    assert REAL_WSL_SUPPORTS_NAME() is False


def test_alma_install_uses_almalinux10_rhel_name_when_supported(monkeypatch):
    monkeypatch.setattr(windows, "DISTRO", "Ubuntu")
    monkeypatch.setattr(windows, "choose_install", lambda *a: "AlmaLinux-10")
    monkeypatch.setattr(windows, "wsl_supports_name", lambda: True)
    r, calls = _fake_wsl(monkeypatch, [[], ["almalinux10-rhel"]], ["alice\n"])
    assert windows.ensure_wsl(r) is True
    assert windows.DISTRO == "almalinux10-rhel"
    assert ["wsl.exe", "--install", "-d", "AlmaLinux-10", "--name", "almalinux10-rhel", "--no-launch"] in calls
    # Re-checks wsl_supports_name() after wsl --update retry
    monkeypatch.setattr(windows, "DISTRO", "Ubuntu")
    monkeypatch.setattr(windows, "wsl_list", lambda: [("Debian", True, 2)])
    support = iter([False, True])
    monkeypatch.setattr(windows, "wsl_supports_name", lambda: next(support))
    r, calls = _fake_wsl(monkeypatch, [[], [], ["almalinux10-rhel"]], ["alice\n"], rc=1)
    assert windows.ensure_wsl(r) is True
    assert windows.DISTRO == "almalinux10-rhel"
    assert ["wsl.exe", "--install", "-d", "AlmaLinux-10", "--no-launch"] in calls
    assert ["wsl.exe", "--install", "-d", "AlmaLinux-10", "--name", "almalinux10-rhel", "--no-launch"] in calls


def test_pick_distro_and_setup_note_for_almalinux10_rhel(monkeypatch, capsys):
    assert windows.pick_distro([("almalinux10-rhel", False, 2)]) == "almalinux10-rhel"
    monkeypatch.setattr(windows, "DISTRO", "almalinux10-rhel")
    monkeypatch.setattr(windows, "select_distro", lambda: "almalinux10-rhel")
    monkeypatch.setattr(windows, "ensure_wsl", lambda *a: True)
    monkeypatch.setattr(windows, "ensure_network", lambda *a: None)
    monkeypatch.setattr(windows, "run_inside", lambda *a: 0)
    assert windows.setup(Runner(dry_run=True), None, []) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[-1] == windows.ALMA_NOTE



def test_wsl1_guard_also_covers_a_freshly_installed_distro(monkeypatch, capsys):
    monkeypatch.setattr(windows, "DISTRO", "Ubuntu")
    monkeypatch.setattr(windows, "choose_install", lambda *a: "Ubuntu")
    monkeypatch.setattr(windows, "wsl_list", lambda: [("Ubuntu", True, 1)])
    r, _ = _fake_wsl(monkeypatch, [[], ["Ubuntu"]], ["alice\n"])
    assert windows.ensure_wsl(r) is False and "wsl --set-version Ubuntu 2" in capsys.readouterr().out


def test_install_ps1_isolates_uv_config_and_uses_system_certs():
    import re
    ps1 = (Path(__file__).resolve().parents[1] / "install.ps1").read_text(encoding="utf-8")
    assert "Get-Command uvx" in ps1 and '"tool", "run"' in ps1
    assert "$env:UV_CONFIG_FILE" in ps1 and "$env:UV_NO_CONFIG" in ps1
    assert "$env:UV_SYSTEM_CERTS" in ps1 and "$env:UV_NATIVE_TLS" in ps1
    # Never leak UV_* overrides into the caller's PowerShell session.
    assert "$env:UV_NO_CONFIG =" not in ps1
    assert "$env:UV_SYSTEM_CERTS =" not in ps1
    assert "$env:UV_NATIVE_TLS =" not in ps1
    assert "& $uvCmd @uvHelpArgs" in ps1
    assert "& $uvCmd @uvArgs" in ps1
    patterns = re.findall(r"\$uvHelp\s+-match\s+'([^']+)'", ps1)
    assert len(patterns) == 3
    modern_help = "      --system-certs\n      --no-config\n"
    legacy_help = "      --native-tls\n      --no-config\n"
    false_help = "      --no-config-file\n      --no-system-certs\n      --system-certs-dir\n      --native-tls-strict\n"
    no_cfg, sys_certs, native_tls = patterns
    assert re.search(no_cfg, modern_help) and re.search(no_cfg, legacy_help) and not re.search(no_cfg, false_help)
    assert re.search(sys_certs, modern_help) and not re.search(sys_certs, legacy_help) and not re.search(sys_certs, false_help)
    assert re.search(native_tls, legacy_help) and not re.search(native_tls, modern_help) and not re.search(native_tls, false_help)


def test_a_releases_install_ps1_is_fixed_to_its_own_wheel(tmp_path):
    import hashlib
    import runpy
    bundle = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts" / "build_offline_bundle.py"))
    whl = tmp_path / "mentat-0.2.9-py3-none-any.whl"
    whl.write_bytes(b"wheel")
    text = bundle["pinned_installer"](whl)
    assert f'$pinnedWheel = "{windows.RELEASES}v0.2.9/{whl.name}"' in text  # the URL Linux is told to install from
    assert f'$pinnedSha256 = "{hashlib.sha256(b"wheel").hexdigest()}"' in text
    assert text.isascii() and text.endswith("}\nInstall-Mentat @args\n")  # called on the last line: a cut-off copy runs nothing


def test_choose_distro_always_prompts_defaults_to_existing_and_allows_adding_rhel(monkeypatch, capsys):
    monkeypatch.delenv("MENTAT_DISTRO", raising=False)
    ubuntu_only = [("Ubuntu", True, 2)]
    # Enter keeps existing Ubuntu
    monkeypatch.setattr(windows, "read_line", lambda p: "")
    assert windows.choose_distro(ubuntu_only, False) == ("Ubuntu", False)
    out = capsys.readouterr().out
    assert "1) Ubuntu (installed, default)" in out
    assert "2) Install RHEL (AlmaLinux 10, free and compatible)" in out
    # Choosing 2 or typing rhel installs AlmaLinux-10 even when Ubuntu exists
    monkeypatch.setattr(windows, "read_line", lambda p: "2")
    assert windows.choose_distro(ubuntu_only, False) == ("AlmaLinux-10", True)
    monkeypatch.setattr(windows, "read_line", lambda p: "rhel")
    assert windows.choose_distro(ubuntu_only, False) == ("AlmaLinux-10", True)
    # Existing RHEL-only defaults to it and offers Install Ubuntu
    rhel_only = [("almalinux10-rhel", True, 2)]
    monkeypatch.setattr(windows, "read_line", lambda p: "")
    assert windows.choose_distro(rhel_only, False) == ("almalinux10-rhel", False)
    out = capsys.readouterr().out
    assert "1) almalinux10-rhel (installed, default)" in out and "2) Install Ubuntu" in out
    monkeypatch.setattr(windows, "read_line", lambda p: "2")
    assert windows.choose_distro(rhel_only, False) == ("Ubuntu", True)
    capsys.readouterr()
    # Both installed: lists both, no duplicate install options
    both = [("Ubuntu", True, 2), ("almalinux10-rhel", False, 2)]
    monkeypatch.setattr(windows, "read_line", lambda p: "2")
    assert windows.choose_distro(both, False) == ("almalinux10-rhel", False)
    out = capsys.readouterr().out
    assert "1) Ubuntu (installed, default)" in out and "2) almalinux10-rhel (installed)" in out
    assert "Install " not in out


def test_choose_distro_env_override_and_non_interactive_fallbacks(monkeypatch, capsys):
    ubuntu_only = [("Ubuntu", True, 2)]
    # MENTAT_DISTRO=AlmaLinux-10 installs RHEL even when Ubuntu is present
    monkeypatch.setenv("MENTAT_DISTRO", "AlmaLinux-10")
    monkeypatch.setattr(windows, "read_line", lambda p: (_ for _ in ()).throw(AssertionError("must not ask")))
    assert windows.choose_distro(ubuntu_only, False) == ("AlmaLinux-10", True)
    assert "installing AlmaLinux-10" in capsys.readouterr().out
    # MENTAT_DISTRO matching an installed distro picks it without asking
    both = [("Ubuntu", True, 2), ("Ubuntu-24.04", False, 2)]
    monkeypatch.setenv("MENTAT_DISTRO", "Ubuntu-24.04")
    assert windows.choose_distro(both, False) == ("Ubuntu-24.04", False)
    assert "using Ubuntu-24.04" in capsys.readouterr().out
    # --yes with a tty still asks; --yes without a tty keeps the existing default
    monkeypatch.delenv("MENTAT_DISTRO", raising=False)
    class Tty(io.StringIO):
        def isatty(self):
            return True
    monkeypatch.setattr(windows.sys, "stdin", Tty(""))
    monkeypatch.setattr(windows, "read_line", lambda p: "2")
    assert windows.choose_distro(ubuntu_only, True) == ("AlmaLinux-10", True)
    monkeypatch.setattr(windows.sys, "stdin", io.StringIO(""))
    monkeypatch.setattr(windows, "read_line", lambda p: (_ for _ in ()).throw(AssertionError("must not ask")))
    assert windows.choose_distro(ubuntu_only, True) == ("Ubuntu", False)
    assert "not asking" in capsys.readouterr().out
    assert windows.choose_distro(ubuntu_only, True, dry_run=True) == ("Ubuntu", False)


def test_ensure_wsl_installs_rhel_when_user_picks_it_over_existing_ubuntu(monkeypatch):
    monkeypatch.delenv("MENTAT_DISTRO", raising=False)
    monkeypatch.setattr(windows, "DISTRO", "Ubuntu")
    monkeypatch.setattr(windows, "wsl_supports_name", lambda: True)
    monkeypatch.setattr(windows, "wsl_list", lambda: [("Ubuntu", True, 2)])
    monkeypatch.setattr(windows, "read_line", lambda p: "2")
    r, calls = _fake_wsl(monkeypatch, [["Ubuntu"], ["Ubuntu", "almalinux10-rhel"]], ["alice\n"])
    assert windows.ensure_wsl(r) is True
    assert windows.DISTRO == "almalinux10-rhel"
    assert ["wsl.exe", "--install", "-d", "AlmaLinux-10", "--name", "almalinux10-rhel", "--no-launch"] in calls


def test_choose_distro_rhel_variants_and_reprompt_fallbacks(monkeypatch, capsys):
    rocky = [("Rocky-9", True, 2)]
    monkeypatch.setenv("MENTAT_DISTRO", "rhel")
    assert windows.choose_distro(rocky, False) == ("Rocky-9", False)
    monkeypatch.setenv("MENTAT_DISTRO", "AlmaLinux-10")
    assert windows.choose_distro(rocky, False) == ("AlmaLinux-10", True)
    alma9 = [("AlmaLinux-9", True, 2)]
    monkeypatch.setenv("MENTAT_DISTRO", "almalinux")
    assert windows.choose_distro(alma9, False) == ("AlmaLinux-9", False)
    monkeypatch.delenv("MENTAT_DISTRO", raising=False)
    ubuntu_only = [("Ubuntu", True, 2)]
    monkeypatch.setattr(windows, "read_line", lambda p: None)
    assert windows.choose_distro(ubuntu_only, False) == ("Ubuntu", False)
    assert "Nobody could answer" in capsys.readouterr().out
    bad = iter(["x", "y", "z"])
    monkeypatch.setattr(windows, "read_line", lambda p: next(bad))
    assert windows.choose_distro(ubuntu_only, False) == ("Ubuntu", False)
    assert "No valid choice after three tries" in capsys.readouterr().out


def test_ensure_wsl_handles_wsl1_ubuntu_switch_to_rhel_and_stale_distro(monkeypatch, capsys):
    monkeypatch.delenv("MENTAT_DISTRO", raising=False)
    # Existing Ubuntu on WSL 1: picking 2 installs RHEL on WSL 2 and succeeds
    monkeypatch.setattr(windows, "DISTRO", "Ubuntu")
    monkeypatch.setattr(windows, "wsl_supports_name", lambda: True)
    monkeypatch.setattr(windows, "wsl_list", lambda: [("Ubuntu", True, 1)])
    monkeypatch.setattr(windows, "read_line", lambda p: "2")
    r, calls = _fake_wsl(monkeypatch, [["Ubuntu"], ["Ubuntu", "almalinux10-rhel"]], ["alice\n"])
    assert windows.ensure_wsl(r) is True
    assert windows.DISTRO == "almalinux10-rhel"
    # Picking Enter keeps WSL 1 Ubuntu and hits the WSL 1 guard
    monkeypatch.setattr(windows, "DISTRO", "Ubuntu")
    monkeypatch.setattr(windows, "read_line", lambda p: "")
    r, _ = _fake_wsl(monkeypatch, [["Ubuntu"]], ["alice\n"])
    assert windows.ensure_wsl(r) is False
    assert "wsl --set-version Ubuntu 2" in capsys.readouterr().out
    # Stale DISTRO="Ubuntu" when only Ubuntu-24.04 is installed still finds Ubuntu-24.04 via choose_distro
    monkeypatch.setattr(windows, "DISTRO", "Ubuntu")
    monkeypatch.setattr(windows, "wsl_list", lambda: [("Ubuntu-24.04", True, 2)])
    monkeypatch.setattr(windows, "read_line", lambda p: "")
    r, calls = _fake_wsl(monkeypatch, [["Ubuntu-24.04"]], ["alice\n"])
    assert windows.ensure_wsl(r) is True
    assert windows.DISTRO == "Ubuntu-24.04"
    assert not any("--install" in c for c in calls)
    # Both Ubuntu and almalinux10-rhel installed: picking 2 switches DISTRO without reinstalling
    monkeypatch.setattr(windows, "DISTRO", "Ubuntu")
    monkeypatch.setattr(windows, "wsl_list", lambda: [("Ubuntu", True, 2), ("almalinux10-rhel", False, 2)])
    monkeypatch.setattr(windows, "read_line", lambda p: "2")
    r, calls = _fake_wsl(monkeypatch, [["Ubuntu", "almalinux10-rhel"]], ["alice\n"])
    assert windows.ensure_wsl(r) is True
    assert windows.DISTRO == "almalinux10-rhel"
    assert not any("--install" in c for c in calls)
