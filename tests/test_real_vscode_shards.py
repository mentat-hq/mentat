"""The real-vscode CI split runs every recipe exactly once, and evenly."""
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
    assert max(load) < 1.15 * max(sum(load) / n, *times.values()), load  # one recipe can't be split


def test_a_rerun_job_replaces_its_failed_trys_pictures():
    # Of two artifacts with one name, download-artifact takes the highest id, and GitHub's ids are not in time order:
    # the scoring job may get the failed try's pictures, and every state in them scores 0.
    upload = WORKFLOW[WORKFLOW.index("name: shard-${{ matrix.shard }}"):].split("- name:", 1)[0]
    assert "overwrite: true" in upload
