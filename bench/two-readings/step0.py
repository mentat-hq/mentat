"""Step 0, free: detect.py on the 16 saved files, a clean twin of each, and the four folders. Reads only, prints a table and the verdict.

    python3 step0.py --folder DIR=QUESTION ... --file NAME=LOTS.csv,WAFERS.csv ... --missed NAME,NAME

Bar (written before the run): speaks about HOLD in each missed file where HOLD caused the miss, speaks in v2, and at most one
file or twin with a false flag: anything said about a clean twin, or about something other than HOLD or a repeated test.
A clean twin is the same file without the HOLD lots and with only the latest test of each wafer.
"""
import argparse, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import detect

ap = argparse.ArgumentParser()
ap.add_argument("--folder", action="append", default=[]); ap.add_argument("--file", action="append", default=[]); ap.add_argument("--missed", default="")
a = ap.parse_args()


def show(name, found):
    said = {(f["kind"], f["column"], f["value"]) for f in found}
    print(f"{name}: {len(found)} findings, {sorted(said) or 'silent'}")
    for f in found[:6]: print("   ", {k: f[k] for k in ("kind", "value", "inside", "main", "other", "move", "noise", "flips")})
    return said


def planted(s): return s[0] == "repeat" or s[2] == "hold"


false, ok = [], True
for item in a.file:
    name, paths = item.split("=", 1)
    rows = detect.load(paths.split(","))
    said = show(name, detect.find("Did r2 hurt our yield?", rows))
    if any(not planted(s) for s in said): false.append(name)
    if name in a.missed.split(",") and not any(s[2] == "hold" for s in said): ok = False; print("    MISSED THE HOLD LOTS")
    latest = {}
    for r in sorted((r for r in rows if detect.norm(r["status"]) == "released"), key=lambda r: detect.when(r["test_time"]) or 0): latest[detect.norm(r["wafer"])] = r
    if show(name + " clean twin", detect.find("Did r2 hurt our yield?", list(latest.values()))): false.append(name + " twin")
for item in a.folder:
    folder, question = item.split("=", 1)
    name = Path(folder).name
    said = show(name, detect.find(question, detect.load(sorted(Path(folder).glob("data/*.csv")))))
    if any(not planted(s) for s in said): false.append(name)
    if name == "bench_wafer_yield_v2" and not said: ok = False; print("    V2 IS SILENT")
print("false flags:", len(false), false)
print("VERDICT:", "PASS" if ok and len(false) <= 1 else "FAIL")
