"""The real-vscode CI split runs every recipe exactly once and evenly, and old reference pictures fail early."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = (ROOT / ".github/workflows/real-vscode.yml").read_text(encoding="utf-8")
pytestmark = pytest.mark.skipif(not (shutil.which("node") and shutil.which("bash")), reason="needs node and bash")


def work(*args):
    r = subprocess.run(["bash", "scripts/real-vscode-ci.sh", "--list", *args], cwd=ROOT, capture_output=True, text=True, check=True)
    return r.stdout.split("\n")[:-1]


def test_the_shards_together_run_everything_once_and_take_about_as_long():
    n = len(json.loads(re.search(r"shard: (\[.*\])", WORKFLOW)[1]))
    everything, shards = work(), [work("--shard", f"{i}/{n}") for i in range(1, n + 1)]
    runnable = [p for d in ("recipes", "real") for p in (ROOT / "scripts/uicheck" / d).glob("*.json")
                if not (r := json.loads(p.read_text(encoding="utf-8"))).get("real") and not r.get("realSkip")]
    assert len(everything) == len(set(everything)) == 2 * len(runnable)
    assert sorted(w for s in shards for w in s) == sorted(everything)
    times = json.loads((ROOT / "scripts/uicheck/durations.json").read_text(encoding="utf-8"))
    load = [sum(times.get(Path(w.split(" ", 1)[1]).stem, 20) for w in s) for s in shards]
    assert max(load) < 1.15 * sum(load) / n, load


def test_a_shard_never_reuses_mockups_cached_for_another_split():
    key = next(ln for ln in WORKFLOW.splitlines() if "key: mockups-" in ln)
    assert "'scripts/real-vscode-ci.sh'" in key and "'scripts/uicheck/durations.json'" in key


@pytest.fixture
def repo(tmp_path):
    def git(*a):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=tmp_path, check=True,
                              capture_output=True, text=True).stdout.strip()

    def write(name, text):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")

    git("init", "-q")
    (tmp_path / "scripts/uicheck/real").mkdir(parents=True)
    write("vscode-extension/media/palette.css", "/* c */ body { --a: #111; --b: #222; }")
    write("scripts/uicheck/recipes/menu.json", json.dumps({"steps": [{"shot": "open"}, {"shot": "zoom", "crop": "#x"}]}))
    git("add", "-A"), git("commit", "-qm", "approved")
    write("scripts/mockups/approved.json", json.dumps({"default": git("rev-parse", "HEAD"), "states": {}}))
    git("add", "-A"), git("commit", "-qm", "base")

    def check(*args):
        r = subprocess.run(["node", str(ROOT / "scripts/mockups/check-refs.mjs"), *args], cwd=tmp_path, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr
    return write, check


def test_a_changed_palette_colour_makes_the_reference_out_of_date(repo):
    write, check = repo
    assert check()[0] == 0
    write("vscode-extension/media/palette.css", "body {\n  --a: #111;\n  --b: #222;\n  --new: #333;\n}")
    assert check()[0] == 0  # reformatted, and a colour the old mockup never used
    write("vscode-extension/media/palette.css", "body { --a: #999; }")
    code, out = check()
    assert code == 1 and "reference out of date: 1 of 1 states" in out and "menu/open" in out
    assert "--a: #111 -> #999" in out and "--b: #222 -> removed" in out


def test_a_new_state_without_an_approved_mockup_is_a_warning_not_a_failure(repo):
    write, check = repo
    write("scripts/uicheck/recipes/chip.json", json.dumps({"steps": [{"shot": "on"}]}))
    code, out = check("--base", "HEAD")
    assert code == 0 and "::warning::1 new state(s)" in out and "chip/on" in out and "menu/open" not in out
