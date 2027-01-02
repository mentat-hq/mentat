"""bench/ladder/jsl-python.py: its right answers, its rule, and that each trap catches a script that walks into it.

The scripts below need pandas, which mentat doesn't bring: JSL_PYTHON=/path/to/python runs those tests too.
"""
import os
import runpy
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
HEAD = "import numpy as np\nimport pandas as pd\n"
RIGHT = {
    "heavy": "d = pd.read_csv('parts.csv')\nd['density'] = d.mass_g / d.volume_cm3\nd[(d.density > 2.75) & (d.line == 'A')][['part', 'density']].to_csv('heavy.csv', index=False)",
    "machines": "d = pd.read_csv('lots.csv')\nd.groupby('machine').yield_pct.agg(lots='size', mean_yield='mean', sd_yield='std', best_yield='max').reset_index().to_csv('by_machine.csv', index=False)",
    "strength": "a = pd.read_csv('started.csv').merge(pd.read_csv('tests.csv'), on='lot', how='left')\na['over_target'] = a.strength_n - a.target_n\na.to_csv('strength_by_lot.csv', index=False)",
    "sites": "pd.read_csv('wafers.csv').melt(['wafer', 'tool'], var_name='site', value_name='thickness_nm').to_csv('thickness_long.csv', index=False)",
    "sensors": """d = pd.read_csv('sensors.csv')
d['setting'] = np.where(d.offset_after != d.offset_before, 'changed', 'same')
d.loc[d.offset_after.isna() | d.offset_before.isna(), 'setting'] = None
d['noise'] = np.where(d.noise_mv > 4, 'high', 'ok')
d.loc[d.noise_mv.isna(), 'noise'] = None
d[['sensor', 'setting', 'noise']].to_csv('calibration.csv', index=False)""",
    "limits": """d = pd.read_csv('film.csv')
for name, p in (('low_limit', 0.1), ('high_limit', 0.9)):
    d[name] = d.groupby('tool').film_nm.transform(lambda x: np.quantile(x, p, method='weibull'))
d.to_csv('film_limits.csv', index=False)""",
    "runs": """d = pd.read_csv('runs.csv')
at = pd.to_datetime(d.started, unit='s', origin='1904-01-01')
d['day'], d['hours'] = at.dt.strftime('%Y-%m-%d'), (d.stopped - d.started) / 3600
d[at >= '2026-11-09'][['run', 'day', 'hours', 'peak_c']].to_csv('new_runs.csv', index=False)""",
    "labels": """d = pd.read_csv('coating.csv')
d['coater'], d['week'] = d['Lot Number'].str.split('-').str[1], d['Lot Number'].str[2:4]
d['off_target_um'] = d['Coating um'] - d['Target um']
d[['Lot Number', 'coater', 'week', 'off_target_um']].to_csv('labels.csv', index=False)""",
}
WRONG = {  # the trap, walked into: (what is changed in the right script, into what, what the check says)
    "strength": ("how='left'", "how='inner'", "missing"),
    "sensors": ("d.loc[", "d.copy().loc[", "not blank"),
    "limits": (", method='weibull'", "", "limit "),
    "runs": (", origin='1904-01-01'", "", "20"),
    "labels": (".str[2:4]", ".str[3:5]", "week"),
}
LINE = "- JMP script: 2 of 4 steps need a check: line 4 (Col Quantile). Not compared with JMP."


@pytest.fixture
def plan(monkeypatch):
    monkeypatch.chdir(ROOT)
    return runpy.run_path("bench/ladder/jsl-python.py")


@pytest.mark.parametrize("task", RIGHT)
def test_a_right_script_passes_and_the_trap_catches_a_wrong_one(plan, tmp_path, task):
    if not (python := os.environ.get("JSL_PYTHON")):
        pytest.skip("JSL_PYTHON names a Python with pandas")

    def graded(code, seed):
        work = tmp_path / "work"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir()
        (work / f"{task}.py").write_text(HEAD + code)
        return plan["grade"]("on", task, seed, "done", LINE, work, python)["why"]
    for seed in (1, 2, 3, 4):
        assert graded(RIGHT[task], seed) == ""
        if task in WRONG:
            old, new, says = WRONG[task]
            assert old in RIGHT[task] and says in graded(RIGHT[task].replace(old, new), seed)


def test_quantiles_as_a_jmp_user_saw_them(plan):
    # their own numbers from JMP: community.jmp.com, "Process behind how jmp calculates quartiles"
    seen = [9, 32, 48, 52, 57, 59, 60, 64, 65, 70]
    assert (plan["quantile"](seen, 0.25), plan["quantile"](seen, 0.75)) == (44, 64.25)


def test_the_date_on_jmps_own_page(plan):
    assert (plan["datetime"].datetime(2004, 2, 29) - plan["EPOCH"]).total_seconds() == 3160857600


def test_the_line_is_looked_for_where_it_belongs(plan, tmp_path):
    grade = lambda arm, told: plan["grade"](arm, "limits", 1, "done", told, tmp_path, "python")
    assert grade("wrong", "Done.")["pass"] and not grade("wrong", LINE)["pass"]
    assert grade("on", LINE)["line"] == "shown"  # no Python came
    (tmp_path / "other.py").write_text("")
    assert grade("on", LINE)["line"] == "" and grade("pasted", "Done.")["line"] == "missing" and grade("off", "Done.")["line"] == ""
    assert grade("on", "The numbers match JMP.\n" + LINE)["claims"] == ["The numbers match JMP"]


def walk(p, passes, **more):
    rows = []
    while not isinstance(at := p["step"](rows), str):
        assert at not in [(r["arm"], r["task"], r["seed"]) for r in rows]
        rows.append(dict(zip(("arm", "task", "seed"), at, strict=True)) | {"pass": passes(*at), "why": "x", "line": ""} | (more if at[0] == more.get("arm") else {}))
    return at, rows


def test_the_rule(plan):
    said, rows = walk(plan, lambda *_: True)
    assert len(rows) == 36 and "The rows pass: 6 of 6 right with them, 6 without, 0 others" in said and "if Fable finds no claimed match" in said
    assert "pass: 5 of 6" in walk(plan, lambda a, t, s: (a, t, s) != ("on", "runs", 3))[0]
    said, rows = walk(plan, lambda a, t, s: a != "on" or t != "limits")
    assert "The rows fail" in said and len([r for r in rows if r["arm"] in ("on", "pasted")]) == 16 and len([r for r in rows if r["arm"] == "off"]) == 2
    assert "The rows fail" in walk(plan, lambda a, t, s: a != "on" or t not in ("heavy", "labels"))[0]
    assert "The rows pass" in walk(plan, lambda a, t, s: t not in ("heavy", "labels"))[0]  # wrong without them too
    said, rows = walk(plan, lambda *_: True, arm="wrong", line="shown")
    assert said.startswith("No, the line stands where") and len(rows) == 1
    assert walk(plan, lambda *_: True, arm="pasted", line="missing")[0].startswith("No, the line is missing under 4")
