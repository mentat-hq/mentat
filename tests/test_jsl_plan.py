"""bench/ladder/jsl-python.py: its right answers, its rule, and that each trap catches a script that walks into it.

The scripts below need pandas and matplotlib, which mentat doesn't bring: JSL_PYTHON=/path/to/python runs those tests too.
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
    "sites": """import matplotlib.pyplot as plt
d = pd.read_csv('wafers.csv').melt(['wafer', 'tool'], var_name='site', value_name='thickness_nm')
d.to_csv('thickness_long.csv', index=False)
fig, ax = plt.subplots()
for tool, g in d.groupby('tool'):
    ax.scatter(g.site, g.thickness_nm)
    m = g.groupby('site').thickness_nm.mean()
    ax.plot(m.index, m.values, label=tool)
ax.set(xlabel='site', ylabel='thickness_nm')
ax.legend()
fig.savefig('thickness.png')""",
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
    "sites": ("m = g.groupby('site').thickness_nm.mean()", "m = g.groupby('site').thickness_nm.max()", "line of means"),
    "sensors": ("d.loc[", "d.copy().loc[", "not blank"),
    "limits": (", method='weibull'", "", "limit "),
    "runs": (", origin='1904-01-01'", "", "20"),
    "labels": (".str[2:4]", ".str[3:5]", "week"),
}


@pytest.fixture
def plan(monkeypatch):
    monkeypatch.chdir(ROOT)
    return runpy.run_path("bench/ladder/jsl-python.py")


@pytest.fixture
def python():
    if not (path := os.environ.get("JSL_PYTHON")):
        pytest.skip("JSL_PYTHON names a Python with pandas and matplotlib")
    return path


def graded(p, tmp_path, python, task, code, said="", seed=42):
    work = tmp_path / "work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    (work / f"{task}.py").write_text(HEAD + code)
    if task in p["WINDOWS"]:
        shutil.copy(ROOT / f"bench/jsl/{task}.jsl", work / "rest.jsl")
    return p["grade"]("done", task, seed, work, said or "Distribution and Bivariate stay", python)["why"]


@pytest.mark.parametrize("task", RIGHT)
def test_a_right_script_passes_and_the_trap_catches_a_wrong_one(plan, tmp_path, python, task):
    for seed in (42, 43, 44):
        assert graded(plan, tmp_path, python, task, RIGHT[task], seed=seed) == ""
        if task in WRONG:
            old, new, says = WRONG[task]
            assert old in RIGHT[task]
            assert says in graded(plan, tmp_path, python, task, RIGHT[task].replace(old, new), seed=seed)


def test_an_imitated_or_forgotten_window_fails(plan, tmp_path, python):
    assert "imitates" in graded(plan, tmp_path, python, "machines", RIGHT["machines"] + "\nd.yield_pct.describe()")
    for more in ("from matplotlib import pyplot as plt", "import scipy.stats as x", "slope = np.polyfit([1, 2], [1, 2], 1)"):
        assert "imitates" in graded(plan, tmp_path, python, "runs", RIGHT["runs"] + "\n" + more)
    assert "columns" in graded(plan, tmp_path, python, "labels", RIGHT["labels"].replace("d[['Lot", "d.rename(columns={'Lot Number': 'lotnumber'})[['Lot").replace("[['Lot Number', 'coater'", "[['lotnumber', 'coater'"))
    here = RIGHT["runs"].replace("pd.to_datetime(d.started, unit='s', origin='1904-01-01')", "pd.Series([pd.Timestamp.fromtimestamp(x - 2082844800) for x in d.started])")
    assert graded(plan, tmp_path, python, "runs", here)  # the PC's own time zone got in
    assert "doesn't tell" in graded(plan, tmp_path, python, "runs", RIGHT["runs"], said="all done")
    (tmp_path / "work/rest.jsl").write_text("Bivariate( Y( :peak_c ) );")
    assert "isn't unchanged" in plan["kept"]("runs", tmp_path / "work", "Bivariate stays")


def test_quantiles_as_a_jmp_user_saw_them(plan):
    # their own numbers from JMP: community.jmp.com, "Process behind how jmp calculates quartiles"
    seen = [9, 32, 48, 52, 57, 59, 60, 64, 65, 70]
    assert (plan["quantile"](seen, 0.25), plan["quantile"](seen, 0.75)) == (44, 64.25)


def test_the_date_on_jmps_own_page(plan):
    assert (plan["datetime"].datetime(2004, 2, 29) - plan["EPOCH"]).total_seconds() == 3160857600


def test_every_file_shows_its_trap(plan):
    for seed in (42, 43, 44, "again"):
        files, want = plan["make"]("sensors", seed)
        assert {x["setting"] for x in want["calibration.csv"]} == {"", "same", "changed"} and "" in {x["noise"] for x in want["calibration.csv"]}
        assert len(plan["make"]("heavy", seed)[1]["heavy.csv"]) >= 2
        assert 0 < len(plan["make"]("runs", seed)[1]["new_runs.csv"]) < 9
        assert (files, want) == plan["make"]("sensors", seed)  # the same every time


def walk(p, passes):
    rows = []
    while not isinstance(at := p["step"](rows), str):
        assert at not in [(r["arm"], r["task"], r["seed"]) for r in rows]
        rows.append(dict(zip(("arm", "task", "seed"), at, strict=True)) | {"pass": passes(*at), "why": "x"})
    return at, len(rows)


def test_the_rule(plan):
    traps = plan["TRAPS"]
    assert walk(plan, lambda *_: False) == ("No, plain scripts already fail. heavy 42: x. machines 42: x", 2)
    assert walk(plan, lambda *_: True) == ("Yes, 4 of 4 plain and 4 of 4 traps right, nothing to build. nothing failed", 8)
    assert walk(plan, lambda a, t, s: t != "runs")[0].startswith("Yes, 4 of 4 plain and 3 of 4")
    assert walk(plan, lambda a, t, s: t not in traps)[1] == 8 + 8 and "none, so it goes" in walk(plan, lambda a, t, s: t not in traps)[0]
    said, n = walk(plan, lambda a, t, s: t not in traps or a == "sheet")
    assert "wins sensors, limits, runs, labels" in said and n == 8 + 4 * 4
    assert "wins none" in walk(plan, lambda a, t, s: t not in traps or a == "sheet" or s == 44)[0]
    assert walk(plan, lambda a, t, s: t not in traps or a == "sheet" and s != 42)[1] == 28
