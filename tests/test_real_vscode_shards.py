"""The real-vscode CI split runs every recipe exactly once, and evenly."""
import json
import os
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


def run(tmp_path, checker, *args):
    """The script with a stand-in for the VS Code check, without the SSH hosts."""
    (tmp_path / "check.mjs").write_text("import fs from 'node:fs';\n" + checker, encoding="utf-8")
    env = os.environ | {"MENTAT_REAL_CHECK": str(tmp_path / "check.mjs"), "MENTAT_KEEP_SSH_HOSTS": "1"}
    return subprocess.run(["bash", "scripts/real-vscode-ci.sh", *args, "--out", str(tmp_path / "out")], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)


LOG = """
const a = process.argv.slice(2), out = a[a.indexOf('--out') + 1], theme = a[a.indexOf('--theme') + 1];
const recipes = a.filter((x) => x.endsWith('.json'));
fs.mkdirSync(out, { recursive: true });
fs.writeFileSync(out + '/report.json', '[]');
for (const r of recipes) console.log('RAN ' + theme + ' ' + r);
"""


def test_a_shard_runs_its_recipes_once_and_a_failing_one_turns_the_job_red(tmp_path):
    plans = {s: work("--shard", s) for s in (f"{i}/12" for i in range(1, 13))}
    shard, want = next((s, w) for s, w in plans.items() if not any("/ssh-" in x for x in w))  # SSH recipes start hosts
    ok = run(tmp_path, LOG, "--shard", shard)
    ran = [line[4:] for line in ok.stdout.splitlines() if line.startswith("RAN ")]
    assert ok.returncode == 0 and sorted(ran) == sorted(want), ok.stdout + ok.stderr
    for w in (want[0], want[-1]):  # its first and its last recipe
        theme, recipe = w.split(" ", 1)
        bad = run(tmp_path, LOG + f"if (theme === '{theme}' && recipes.includes('{recipe}')) process.exit(3);", "--shard", shard)
        assert bad.returncode == 1, w


def test_a_rerun_job_replaces_its_failed_trys_pictures():
    # Of two artifacts with one name, download-artifact takes the highest id, and GitHub's ids are not in time order:
    # the scoring job may get the failed try's pictures, and every state in them scores 0.
    upload = WORKFLOW[WORKFLOW.index("name: shard-${{ matrix.shard }}"):].split("- name:", 1)[0]
    assert "overwrite: true" in upload
