"""scripts/bench_backup.sh against a real restic (skipped where it isn't installed)."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "bench_backup.sh"
needs_restic = pytest.mark.skipif(not shutil.which("restic"), reason="needs restic")
# restic gives a restored folder back to its owner. In mentat's write sandbox root has no number to give it to.
needs_owners = pytest.mark.skipif(os.name != "nt" and os.stat("/").st_uid == 65534, reason="can't restore owners in a sandbox")


def _run(home: Path, *args: str, same_disk: str = "1") -> subprocess.CompletedProcess:
    env = {"HOME": str(home), "TMPDIR": str(home), "PATH": os.environ["PATH"], "BENCH_BACKUP_SAME_DISK": same_disk}
    return subprocess.run(["bash", str(SCRIPT), *args], check=False, env=env, capture_output=True, text=True, timeout=120)


def _home(tmp_path: Path) -> Path:
    run = tmp_path / "home/.cache/mentat-bench/results/a run"
    (run / "pr1").mkdir(parents=True)
    (run / "summary.json").write_text('{"results": [], "finished": "now"}')
    (run / "pr1" / "events.jsonl").write_text("{}\n" * 500)
    os.utime(run / "summary.json", (1, 1))  # finished long ago
    src = tmp_path / "home/.cache/mentat-bench/evals-src"
    src.mkdir()
    (src / ".git").write_text("gitdir: x")
    (src / "code.py").write_text("x")
    return tmp_path / "home"


def _files(home: Path, place: Path) -> str:
    key = home / ".config/mentat/bench-backup.key"
    return subprocess.run(["restic", "-r", str(place), "-p", str(key), "ls", "latest"], check=False, capture_output=True, text=True,
                          env={"HOME": str(home), "TMPDIR": str(home), "PATH": os.environ["PATH"]}).stdout


def test_without_restic_it_says_what_to_install(tmp_path):
    (tmp_path / "bin").mkdir()
    r = subprocess.run([shutil.which("bash"), str(SCRIPT)], check=False, env={"HOME": str(tmp_path), "PATH": str(tmp_path / "bin")},
                       capture_output=True, text=True)
    assert r.returncode == 1 and "restic is not installed" in r.stderr


@needs_restic
@needs_owners
def test_copy_check_restore_and_the_password_stays_private(tmp_path):
    home, disk = _home(tmp_path), tmp_path / "disk"
    disk.mkdir()
    r = _run(home, "--to", str(disk / "bench"))
    key = home / ".config/mentat/bench-backup.key"
    assert r.returncode == 0 and "a run restored" in r.stdout, r.stderr
    assert key.stat().st_mode & 0o077 == 0 and key.read_text().strip() not in r.stdout + r.stderr
    listed = _files(home, disk / "bench")
    assert "events.jsonl" in listed and "code.py" not in listed
    (home / ".cache/mentat-bench/results/a run/pr1/check.log").write_text("ok")
    assert _run(home).returncode == 0
    assert "check.log" in _files(home, disk / "bench")


@needs_restic
@needs_owners
def test_damaged_or_missing_copy_fails(tmp_path):
    home, disk = _home(tmp_path), tmp_path / "disk"
    r = _run(home, "--to", str(disk / "bench"))
    assert r.returncode == 1 and "plugged in" in r.stderr and not disk.exists()
    disk.mkdir()
    assert _run(home, "--to", str(disk / "bench")).returncode == 0
    pack = max((disk / "bench/data").rglob("*"), key=lambda p: p.stat().st_size if p.is_file() else 0)
    data = bytearray(pack.read_bytes())
    data[10] ^= 0xFF
    pack.chmod(0o600)
    pack.write_bytes(data)
    r = _run(home, "--to", str(disk / "bench"))  # reads all of it back
    assert r.returncode == 1 and "damaged" in r.stderr
    disk.rename(tmp_path / "unplugged")
    r = _run(home)
    assert r.returncode == 1 and "plugged in" in r.stderr and not disk.exists()


@needs_restic
def test_a_folder_on_the_same_disk_is_refused(tmp_path):
    home, mount = _home(tmp_path), tmp_path / "mnt"  # what an unplugged disk leaves behind
    mount.mkdir()
    r = _run(home, "--to", str(mount / "bench"), same_disk="")
    assert r.returncode == 1 and "same disk" in r.stderr and not list(mount.iterdir())
    assert not (home / ".config/mentat/bench-backup.key").exists()


@needs_restic
@needs_owners
def test_a_file_restic_cannot_read_is_named_and_the_rest_is_saved(tmp_path):
    home, disk, real = _home(tmp_path), tmp_path / "disk", shutil.which("restic")
    disk.mkdir()
    (tmp_path / "bin").mkdir()
    fake = tmp_path / "bin/restic"  # a real copy, with the exit code of a file that vanished
    fake.write_text(f'#!/bin/sh\n{real} "$@" || exit $?\n[ "$1" != backup ] || exit 3\n')
    fake.chmod(0o755)
    env = {"HOME": str(home), "TMPDIR": str(home), "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "BENCH_BACKUP_SAME_DISK": "1"}
    r = subprocess.run(["bash", str(SCRIPT), "--to", str(disk / "bench")], check=False, env=env, capture_output=True, text=True)
    assert r.returncode == 0 and "a run restored, but some files" in r.stdout, r.stderr
