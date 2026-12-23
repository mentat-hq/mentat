"""`mentat demo`: the shop (#731)."""
import subprocess
import sys

import pytest

from mentat import demo, hardware

@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(demo, "DEFAULT_PATH", tmp_path / "mentat-demo")
    monkeypatch.setenv("MENTAT_HW", "full")
    return tmp_path


def test_the_shops_own_tests_pass_on_the_buggy_code(home):
    demo.create(home / "d")
    assert subprocess.run([sys.executable, "-m", "unittest", "-q"], cwd=home / "d", check=False).returncode == 0


def test_create_keeps_work_and_reset_starts_over(home):
    p = home / "d"
    assert demo.create(p)
    (p / "cart.py").write_text("changed")
    assert not demo.create(p)
    assert (p / "cart.py").read_text() == "changed"
    (p / "calc.py").write_text("old demo")
    assert demo.create(p, reset=True)
    assert "class Cart" in (p / "cart.py").read_text() and not (p / "calc.py").exists()


def test_the_old_calculator_demo_is_replaced_only_while_untouched(home, monkeypatch):
    p = home / "d"
    p.mkdir()
    for n in (*demo.OLD_DEMO, "TRY.md"):
        (p / n).write_text(n)
    assert not demo.create(p)  # not the original text: somebody worked on it
    monkeypatch.setattr(demo, "OLD_DEMO", {n: demo.hashlib.sha256(n.encode()).hexdigest() for n in demo.OLD_DEMO})
    (p / "mine.txt").write_text("notes")
    assert not demo.create(p)
    (p / "mine.txt").unlink()
    assert demo.create(p)
    assert (p / "cart.py").exists() and not (p / "calc.py").exists()


@pytest.mark.parametrize("tier, has, lacks", [("cpu", "CPU mode", "nvidia-smi"), ("full", "nvidia-smi", "CPU mode"),
                                              ("small", "nvidia-smi", "CPU mode")])
def test_try_md_fits_the_hardware_and_holds_the_message(tier, has, lacks):
    text = demo.try_md(hardware.pick(8, tier))
    assert has in text and lacks not in text and demo.PROMPT in text
