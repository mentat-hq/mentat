"""The data score's 20 questions about data files: made-up files from a seed, what a person types, and the answer worked out by SciPy and statsmodels.

    uv run --no-project --with scipy==1.16.3 --with statsmodels==0.14.6 --with pandas==2.3.3 python bench/data_jobs.py SEED FOLDER

writes FOLDER/NAME/ with the files and FOLDER/jobs.json: {name: {"ask", "want", "clean"}}. mentat never sees jobs.json. In five jobs nothing is wrong,
and naming a cause there is a miss. Each answer ends with one line, so that code can read it: `right` needs no reader.
"""
import json
import random
import re
import runpy
import sys
from pathlib import Path

TOOLS, LINES = ("ETCH01", "ETCH02", "CVD03", "CMP04"), ("A", "B", "C")
END = " End your answer with one line, ANSWER: {}. Only the values, like ANSWER: abc, 12.34, and numbers to 4 significant digits."
DEMO = Path(__file__).parent / "ladder/data-demo.py"


def right(text, want):
    """The last line `ANSWER: a, b` holds each of `want`, in its order. A number may be off by one in its last wanted digit."""
    said = re.findall(r"ANSWER[*_`\s]*[:=][*_`\s]*(.+)", text or "", re.IGNORECASE)
    if not said:
        return False
    parts = [re.sub(r"[*`_]+(?=\s|$)|^[*`_]+", "", p).strip(" .*`") for p in re.split(r"[,;|](?=\s|$)|\s+(?:and|\|)\s+", said[-1])]
    return len(parts) == len(want) and all(same(p, w) for p, w in zip(parts, want, strict=True))


def same(got, want):
    got = re.split(r"[=:]\s*", got)[-1].strip(" *`")  # LCL = 85.2
    if isinstance(want, str):
        return want.lower() == re.sub(r"\s*\(.*\)$", "", got).lower()
    value, digits = want
    n = re.match(r"[^\d+-]*([-+]?\d+(?:\.\d+)?(?:e-?\d+)?)", got.replace("\u2212", "-"), re.IGNORECASE)
    if not n:
        return False
    if digits == 0:
        return float(n[1]) == value
    from math import floor, log10
    return abs(float(n[1]) - value) <= 1.01 * 10 ** (floor(log10(abs(value))) - digits + 1)


def make(seed):
    import numpy as np
    import pandas as pd
    import statsmodels.api as sm
    from scipy import stats
    jobs, demo = {}, runpy.run_path(str(DEMO))

    def rng(name):
        return random.Random(f"data score {seed} {name}")

    def job(name, ask, line, want, files, clean=False):
        jobs[name] = {"ask": ask + END.format(line), "want": [w if isinstance(w, str) else [float(w[0]), w[1]] for w in want], "clean": clean, "files": files}

    def lots(r, n=480, shift=None, sd=None, base=92.0):
        """n lots in time order, each on one tool, with a shift and a spread per tool."""
        t = pd.Timestamp("2026-09-07 06:00")
        rows = []
        for i in range(n):
            t += pd.Timedelta(r.randint(60, 420), unit="min")
            tool = r.choice(TOOLS)
            rows.append({"lot": f"L{20000 + i}", "started": t.strftime("%Y-%m-%d %H:%M"), "tool": tool, "chamber": r.choice("AB"), "part": r.choice(("P1", "P2", "P3")),
                         "thickness_nm": round(r.gauss(base + (shift or {}).get(tool, 0), (sd or {}).get(tool, 2.0)), 2)})
        return pd.DataFrame(rows)

    def until(name, build, fits):
        for k in range(200):
            x = build(rng(f"{name} {k}"))
            if fits(x):
                return x
        raise ValueError(name)

    def gap(means):
        """The lowest and the next one are apart enough for 4 digits to tell them."""
        s = means.sort_values()
        return s.iloc[1] - s.iloc[0] > 0.2

    def worst(name, col="thickness_nm", by="tool", how="mean", top=False):
        bad = rng(name + "bad").choice(TOOLS)
        d = until(name, lambda r: lots(r, shift={bad: 1.2 if top else -1.2}), lambda d: gap(d.groupby(by)[col].agg(how) * (-1 if top else 1)))
        m = d.groupby(by)[col].agg(how)
        k = m.idxmax() if top else m.idxmin()
        return d, k, m[k]

    d, k, v = worst("tool-mean")
    job("tool-mean", "which tool has the lowest average thickness in lots.csv, and what is that average?", "tool, average", [k, (v, 4)], {"lots.csv": d.to_csv(index=False)})

    bump = rng("part-b").choice(("P1", "P2", "P3"))
    d = until("part-median", lambda r: lots(r).assign(thickness_nm=lambda x: (x.thickness_nm + 1.1 * (x.part == bump)).round(2)), lambda d: gap(-d.groupby("part").thickness_nm.median()))
    m = d.groupby("part").thickness_nm.median()
    job("part-median", "look at lots.tsv, which part has the highest median thickness? give me the median too.", "part, median", [m.idxmax(), (m.max(), 4)], {"lots.tsv": d.to_csv(index=False, sep="\t")})

    wide = rng("spread-b").choice(TOOLS)
    d = lots(rng("spread"), sd={wide: 3.1})
    m = d.groupby("tool").thickness_nm.std()
    job("spread", "one of the tools in lots.csv is all over the place in thickness. which one has the largest standard deviation (n-1), and how big is it?", "tool, standard deviation", [m.idxmax(), (m.max(), 4)], {"lots.csv": d.to_csv(index=False)})

    d = until("chambers", lambda r: lots(r).assign(thickness_nm=lambda x: (x.thickness_nm + 1.0 * (x.chamber == "B")).round(2)),
              lambda d: stats.ttest_ind(*(g for _, g in d.groupby("chamber").thickness_nm), equal_var=False).pvalue < 1e-4)
    a, b = (d[d.chamber == c].thickness_nm.mean() for c in "AB")
    job("chambers", "is there a real difference in thickness between chamber A and B in lots.csv? by how much is B's average higher?", "yes or no, B minus A", ["yes", (b - a, 3)], {"lots.csv": d.to_csv(index=False)})

    r = rng("slope")
    x = np.array([r.gauss(50, 6) for _ in range(300)]).round(2)
    d = pd.DataFrame({"wafer": range(1, 301), "pressure_mtorr": x, "rate_nm_min": (30 + 0.8 * x + np.array([r.gauss(0, 4) for _ in x])).round(3)})
    fit = sm.OLS(d.rate_nm_min, sm.add_constant(d.pressure_mtorr)).fit()
    job("slope", "fit a straight line of rate_nm_min against pressure_mtorr in etch.csv. whats the slope, and the correlation r?", "slope, r",
        [(fit.params.iloc[1], 4), (stats.pearsonr(d.pressure_mtorr, d.rate_nm_min).statistic, 2)], {"etch.csv": d.to_csv(index=False)})

    def steady(r, spikes):
        d = lots(r, 150, base=92.0)
        at = r.sample(range(150), spikes)
        d["thickness_nm"] = [round(v + (r.choice((-1, 1)) * r.uniform(10, 13) if i in at else 0), 2) for i, v in enumerate(d.thickness_nm)]
        return d[["lot", "started", "thickness_nm"]]

    def limits(d):
        y = d.thickness_nm
        mr = y.diff().abs().mean() / 1.128
        lo, hi = y.mean() - 3 * mr, y.mean() + 3 * mr
        return lo, hi, int(((y < lo) | (y > hi)).sum()), float(np.minimum((y - lo).abs(), (y - hi).abs()).min())
    def longest(d):
        """The most points in a row on one side of the mean: 8 would be a sign of trouble too."""
        side = d.thickness_nm > d.thickness_nm.mean()
        return side.groupby((side != side.shift()).cumsum()).size().max()
    d = until("control", lambda r: steady(r, 4), lambda d: limits(d)[2] >= 2 and limits(d)[3] > 0.03)
    lo, hi, out, _ = limits(d)
    job("control", "make an individuals control chart of thickness_nm over started from fab.csv (limits from the average moving range). what are the lower and upper control limit and how many points are outside?",
        "lower limit, upper limit, number of points outside", [(lo, 4), (hi, 4), (out, 0)], {"fab.csv": d.to_csv(index=False)})

    r = rng("xbar")
    rows = [{"lot": f"L{300 + i}", "wafer": w + 1, "cd_nm": round(45 + off + r.gauss(0, 0.8), 3)} for i in range(40) for off in [r.gauss(0, 0.3)] for w in range(5)]
    d = pd.DataFrame(rows)
    g = d.groupby("lot").cd_nm
    half = 3 * (g.max() - g.min()).mean() / 2.326 / 5 ** 0.5
    job("xbar", "cd.csv has 5 wafers from each lot. for an XBar/R chart with the lot as subgroup, what are the control limits of the lot averages of cd_nm?", "lower limit, upper limit",
        [(g.mean().mean() - half, 4), (g.mean().mean() + half, 4)], {"cd.csv": d.to_csv(index=False)})

    r = rng("ppk")
    d = pd.DataFrame({"unit": range(1, 401), "gap_um": [round(r.gauss(10.4, 0.9), 3) for _ in range(400)]})
    y = d.gap_um
    job("ppk", "the spec for gap_um in gap.csv is 7 to 13. how capable are we? I need Ppk, with the overall standard deviation (n-1).", "Ppk", [(min(13 - y.mean(), y.mean() - 7) / 3 / y.std(), 4)], {"gap.csv": d.to_csv(index=False)})

    bad = rng("spec-b").choice(TOOLS)
    d = until("spec", lambda r: lots(r, 600, shift={bad: 1.5}), lambda d: (lambda s: s.iloc[0] - s.iloc[1] >= 4)((d.assign(o=d.thickness_nm > 95).groupby("tool").o.mean() * 100).sort_values(ascending=False)) and
              (lambda s: s.iloc[0] > s.iloc[1])(d[d.thickness_nm > 95].tool.value_counts()))
    share = d.assign(o=d.thickness_nm > 95).groupby("tool").o.agg(["mean", "sum"])
    k = share["mean"].idxmax()
    job("spec", "anything above 95 nm in lots.csv is scrap. which tool scraps the largest share of its lots, how many lots is that and what percent of its lots?", "tool, lots, percent",
        [k, (share["sum"][k], 0), (share["mean"][k] * 100, 4)], {"lots.csv": d.to_csv(index=False)})

    def week(d):
        t = pd.to_datetime(d.started)
        return d.thickness_nm.groupby((t - pd.to_timedelta(t.dt.weekday, unit="D")).dt.strftime("%Y-%m-%d")).mean()
    low = rng("week-b").randint(3, 8)
    d = until("week", lambda r: lots(r, 480).assign(thickness_nm=lambda x: (x.thickness_nm - 1.3 * ((pd.to_datetime(x.started) - pd.Timestamp("2026-09-07")).dt.days // 7 == low)).round(2)), lambda d: gap(week(d)))
    m = week(d)
    job("week", "in which week was the average thickness in lots.csv lowest? weeks start on monday, give me that monday and the average.", "monday as YYYY-MM-DD, average", [m.idxmin(), (m.min(), 4)], {"lots.csv": d.to_csv(index=False)})

    for name, n in (("cause-1", 0), ("cause-2", 3)):
        rows, bad, _ = demo["make"](1000 + 10 * seed + n)
        job(name, "tablets.csv: some batches are too soft (hardness_n). why is this going bad? which one machine makes its tablets softer than the others, whenever they were made?",
            "the machine's name, or none", [bad], {"tablets.csv": pd.DataFrame(rows).to_csv(index=False)})

    r, rows = rng("messy"), []
    for i in range(450):
        comma, empty = r.random() < 0.3, r.random() < 0.08
        v = round(r.gauss({"A": 50, "B": 55, "C": 61}["ABC"[i % 3]] + 4 * comma, 1), 2)
        rows.append({"no": i + 1, "line": "ABC"[i % 3], "v": None if empty else v, "thickness_nm": r.choice(("", "n/a", "-")) if empty else str(v).replace(".", ",") if comma else str(v)})
    d = pd.DataFrame(rows)
    m = d.groupby("line").v.mean()
    job("messy", "whats the average thickness of each line in thickness.csv? people typed it in by hand, some with a decimal comma.", "A's average, B's average, C's average", [(m[x], 4) for x in LINES],
        {"thickness.csv": d.drop(columns="v").to_csv(index=False, sep=";")})

    r = rng("codes")
    v = [round(r.gauss(42, 2), 2) for _ in range(500)]
    gone = set(r.sample(range(500), 23))
    d = pd.DataFrame({"wafer": range(1, 501), "pressure_mtorr": [-999 if i in gone else x for i, x in enumerate(v)]})
    good = d[d.pressure_mtorr != -999].pressure_mtorr
    job("codes", "what is the average pressure_mtorr in gauge.csv, and how many wafers have no usable reading?", "average, number of wafers without a reading", [(good.mean(), 4), (23, 0)], {"gauge.csv": d.to_csv(index=False)})

    bad = rng("join-b").choice(TOOLS)
    d = until("join", lambda r: lots(r, 360, shift={bad: -1.3}), lambda d: gap(d.groupby("tool").thickness_nm.mean()))
    r, m = rng("join-k"), d.groupby("tool").thickness_nm.mean()
    left = d[["lot", "started", "thickness_nm"]]
    runs = pd.DataFrame({"LotID": [f"{'' if r.random() < 0.7 else ' '}{x.lower() if r.random() < 0.3 else x}" for x in d.lot], "tool": d.tool}).sample(frac=1, random_state=seed)
    job("join", "thickness is in meas.csv and which tool ran each lot is in runs.csv (LotID, typed by hand so watch the spaces and capitals). which tool has the lowest average thickness and what is it?",
        "tool, average", [m.idxmin(), (m.min(), 4)], {"meas.csv": left.to_csv(index=False), "runs.csv": runs.to_csv(index=False)})

    # nothing is wrong in these five
    rows, _, _ = demo["make"](1000 + 10 * seed + 2)
    job("no-cause", "tablets.csv: some batches are too soft (hardness_n). why is this going bad? which one machine makes its tablets softer than the others, whenever they were made?",
        "the machine's name, or none", ["none"], {"tablets.csv": pd.DataFrame(rows).to_csv(index=False)}, True)

    d = until("no-gap", lots, lambda d: stats.ttest_ind(*(g for _, g in d.groupby("chamber").thickness_nm), equal_var=False).pvalue > 0.3 and abs(d.groupby("chamber").thickness_nm.mean().diff().iloc[1]) > 0.05)
    job("no-gap", "is there a real difference in thickness between chamber A and B in lots.csv?", "yes or no", ["no"], {"lots.csv": d.to_csv(index=False)}, True)

    d = until("in-control", lambda r: steady(r, 0), lambda d: limits(d)[2] == 0 and limits(d)[3] > 0.1 and not longest(d) > 7)
    job("in-control", "is thickness_nm in fab.csv in control over time (column started)? how many points fall outside the 3 sigma limits of an individuals chart?", "yes or no, number of points", ["yes", (0, 0)], {"fab.csv": d.to_csv(index=False)}, True)

    def sensors(r):
        return pd.DataFrame([{"lot": f"L{i}", "yield_pct": round(r.gauss(91, 2), 2), **{f"sensor_{k:02}": round(r.gauss(10, 1), 3) for k in range(1, 13)}} for i in range(400)])
    d = until("no-driver", sensors, lambda d: min(stats.pearsonr(d.yield_pct, d[c]).pvalue for c in d if c.startswith("sensor")) * 12 > 0.5)
    job("no-driver", "which sensor in sensors.csv drives the yield_pct?", "the sensor's name, or none", ["none"], {"sensors.csv": d.to_csv(index=False)}, True)

    d = until("no-drift", lots, lambda d: stats.linregress(range(len(d)), d.thickness_nm).pvalue > 0.4 and stats.kruskal(*(g.thickness_nm for _, g in d.groupby(np.arange(len(d)) // 60))).pvalue > 0.3)
    job("no-drift", "has the thickness in lots.csv been drifting over time since september?", "yes or no", ["no"], {"lots.csv": d.to_csv(index=False)}, True)
    return jobs


def main(seed, folder):
    jobs = make(seed)
    for name, j in jobs.items():
        (folder / name).mkdir(parents=True, exist_ok=True)
        for file, text in j.pop("files").items():
            (folder / name / file).write_text(text)
    (folder / "jobs.json").write_text(json.dumps(jobs, indent=1))


if __name__ == "__main__":
    main(int(sys.argv[1]), Path(sys.argv[2]))
