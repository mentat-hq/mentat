"""Regrade saved bench runs with the current grader (#699: PR 700 seed fix + PR 713 fail_to_pass deselect).

Run from a mentat checkout that has both fixes (branch claude/project-thread-vj9iag, 1b08997, or main once 713 merges):
    python3 regrade.py --out ~/.cache/mentat-bench/regraded --csv ~/.cache/mentat-bench/regrade.csv \
        [--tasks pr248,pr150] '<results glob>' ...
For each summary.json found (in a glob match or one level below), the chosen tasks' diff.patch is applied whole at the
task base and run.py's check() reruns. A corrected copy of summary.json goes to --out/<same path under results>/ with
task_ok, regression_ok, pass, pass_on_disk and category redone and everything else unchanged (other tasks copied as
they are). Originals are never touched. A run whose patch is empty or doesn't apply keeps its old grade (flagged).
pass still needs end == "done". Every regraded run is one CSV row.
"""
import argparse, csv, glob, json, os, re, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, "bench/selfhost")
import run as R  # noqa: E402
from tasks import ALL_TASKS  # noqa: E402

AFFECTED = "pr248,pr150,pr79,pr179,pr410"
for k in [k for k in os.environ if k.startswith("MENTAT_") and k not in R.KEEP_IN_GRADING]:
    os.environ.pop(k)
ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--csv", required=True)
ap.add_argument("--tasks", default=AFFECTED, help="task ids to regrade, or 'all'")
ap.add_argument("--root", default="~/.cache/mentat-bench/results", help="paths under --out mirror this folder")
ap.add_argument("globs", nargs="+")
a = ap.parse_args()
assert "fail_to_pass" in Path("bench/selfhost/run.py").read_text() and "grading_env" in Path("bench/selfhost/run.py").read_text(), \
    "run from a checkout with PR 700 and PR 713"
by_id = {t["id"]: t for t in ALL_TASKS}
want = set(by_id) if a.tasks == "all" else set(a.tasks.split(","))
root, out = Path(os.path.expanduser(a.root)).resolve(), Path(os.path.expanduser(a.out))
ref_cache: dict[str, set] = {}


def ref_fails(t):
    """Tests that fail on the reference fix on this machine (so a run failing only on them is flagged, not failed)."""
    if t["id"] not in ref_cache:
        with tempfile.TemporaryDirectory() as tmp:
            clone, rev = R.prepare(t, R.REPO, Path(tmp))
            if "reference_commit" in t:
                subprocess.run(["git", "checkout", "-q", t["reference_commit"], "--", *t["scope"]], cwd=clone, check=True)
            else:
                R.replace(clone, t["reference"])
            _, _, log = R.check(t, clone, rev)
        ref_cache[t["id"]] = set(re.findall(r"^FAILED (\S+)", log, re.M))
    return ref_cache[t["id"]]


rows = []
summaries = sorted({s for g in a.globs for d in glob.glob(os.path.expanduser(g))
                    for s in [Path(d) / "summary.json", *Path(d).glob("*/summary.json")] if s.is_file()})
for summ in summaries:
    meta = json.loads(summ.read_text())
    touched = False
    for r in meta.get("results", []):
        if r["id"] not in want or r["id"] not in by_id:
            continue
        t, tdir = by_id[r["id"]], summ.parent / r["id"]
        patch = (tdir / "diff.patch").read_text() if (tdir / "diff.patch").is_file() else ""
        old = {k: r.get(k) for k in ("task_ok", "regression_ok", "pass", "pass_on_disk", "category")}
        note, fails = "", []
        if not patch.strip():
            note = "empty patch: grade kept"
        else:
            with tempfile.TemporaryDirectory() as tmp:
                clone, rev = R.prepare(t, R.REPO, Path(tmp))
                res = subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=clone, input=patch, text=True,
                                     capture_output=True)
                if res.returncode:
                    note = "patch does not apply: grade kept"
                else:
                    ok, reg, log = R.check(t, clone, rev)
                    fails = sorted(set(re.findall(r"^FAILED (\S+)", log, re.M)))
                    if fails and set(fails) <= ref_fails(t):
                        note = "fails only tests that also fail on the reference fix here: " + " ".join(fails)
                    r["task_ok"], r["regression_ok"] = ok, reg
                    r["pass"] = ok and reg and r.get("end") == "done"
                    r["pass_on_disk"] = ok and reg and bool(r.get("changed"))
                    r["category"] = R.category(r)
                    touched = True
        rows.append({"folder": str(summ.parent), "task": r["id"], "seed": meta.get("seed", ""),
                     "end": r.get("end"), "old_pass": old["pass"], "new_pass": r.get("pass"),
                     "old_pass_on_disk": old["pass_on_disk"], "new_pass_on_disk": r.get("pass_on_disk"),
                     "new_task_ok": r.get("task_ok"), "new_regression_ok": r.get("regression_ok"),
                     "failed_tests": " ".join(fails), "flag": note})
        print(json.dumps(rows[-1]), flush=True)
    try:
        rel = summ.parent.resolve().relative_to(root)
    except ValueError:
        rel = Path(summ.parent.name)
    dest = out / rel / "summary.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(meta, indent=1))
Path(os.path.expanduser(a.csv)).parent.mkdir(parents=True, exist_ok=True)
with open(os.path.expanduser(a.csv), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["folder"])
    w.writeheader()
    w.writerows(rows)
print(f"\n{len(rows)} runs regraded; passes {sum(bool(x['old_pass']) for x in rows)} -> {sum(bool(x['new_pass']) for x in rows)};"
      f" flips: {[(x['folder'].split('/')[-1], x['task']) for x in rows if bool(x['old_pass']) != bool(x['new_pass'])]}")
