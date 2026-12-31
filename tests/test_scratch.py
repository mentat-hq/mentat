"""bench/selfhost/scratch.py: temporary folders on disk, and none left behind by a killed run."""

import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

CODE = Path(__file__).resolve().parents[1] / "bench" / "selfhost"
sys.path.insert(0, str(CODE))
import scratch  # noqa: E402


@pytest.mark.parametrize("line, disk", [("tmpfs {} tmpfs rw 0 0", True), ("/dev/sda1 {} ext4 rw 0 0", False), ("tmpfs /run tmpfs rw 0 0", False)])
def test_disk_when_the_temporary_folder_is_memory(tmp_path: Path, monkeypatch, line, disk):
    usual, other, mounts = tmp_path / "usual", tmp_path / "disk", tmp_path / "mounts"
    usual.mkdir(), other.mkdir()
    mounts.write_text(line.format(usual) + "\n")
    monkeypatch.setattr(tempfile, "tempdir", str(usual))
    monkeypatch.delenv("TMPDIR")
    assert scratch.base(mounts, other) == (other if disk else usual)
    assert scratch.base(mounts, tmp_path / "none") == scratch.base(tmp_path / "none", other) == usual
    monkeypatch.setenv("TMPDIR", str(usual))
    assert scratch.base(mounts, other) == usual


@pytest.mark.skipif(os.name == "nt", reason="no locks there")
def test_a_killed_runs_folder_goes_and_one_in_use_stays(tmp_path: Path):
    start = [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(CODE)!r}); import scratch, pathlib\n"
             f"print(scratch.folder('t-', pathlib.Path({str(tmp_path)!r})), flush=True); input()"]
    runs = [subprocess.Popen(start, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) for _ in range(3)]
    killed, used, ended = (Path(r.stdout.readline().strip()) for r in runs)
    runs[0].send_signal(signal.SIGKILL), runs[0].wait()
    runs[2].communicate("\n")
    assert killed.is_dir() and used.is_dir() and not ended.exists()
    (killed / "closed/in").mkdir(parents=True), (killed / "closed").chmod(0o500)
    others = {"other", "t-saved-results"}  # not made by folder()
    for name in others:
        (tmp_path / name).mkdir()
    for at in (killed, used, *(tmp_path / n for n in others)):
        os.utime(at, (1, 1))
    mine = scratch.folder("t-", tmp_path)
    assert {p.name for p in tmp_path.iterdir()} == {mine.name, used.name, *others}
    runs[1].communicate("\n")
