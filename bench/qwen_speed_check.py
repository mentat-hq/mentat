#!/usr/bin/env python3
"""TEMPORARY, never merged. Two free checks on saved Qwen runs (Fable's speed plan, steps 1 and 2). No model, no GPU.

    uv run python bench/qwen_speed_check.py time   [--root ~/.cache/mentat-bench/results]
    uv run python bench/qwen_speed_check.py finish [--root ...]

Pass rules, written before the run:
  time:   reading or thinking above 40% of all run time = fix that first.
  finish: "finish once the tests that cover the change pass" (rule A = src/mentat/focused.py as it is: the changed files'
          test files pass AND one failed before or was edited). DROP if A fires on fewer than 3 of the timed-out runs with a
          correct fix, or on any run whose final fix is wrong. B (tests pass, no sign of progress needed) and C (the model's
          own pytest passed after its last edit) are printed for information only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "bench/selfhost"), str(REPO / "src")]
SUMMARY = re.compile(r"^[= ]*((?:\d+ \w+(?:, )?)+ in [\d.]+s\b)", re.M)
EDITS = {"replace_in_file", "replace_lines", "write_file", "append_file"}
PHASES = ["reading", "loading", "thinking", "writing", "drafting", "tests", "checks", "review", "other tools", "other"]


def load(root: Path):
    """(group, run folder, result) for every saved qwen3.8 27B run that has an event file."""
    for pat, group in (("mt-qwen*", "test"), ("fix733b*", "fix733b"), ("fix734c*", "fix734c")):
        for s in sorted({*root.glob(f"{pat}/summary.json"), *root.glob(f"{pat}/*/summary.json")}):
            meta = json.loads(s.read_text())
            if "qwen3.8" not in str(meta.get("model")):
                continue
            for r in meta["results"]:
                if (s.parent / r["id"] / "events.jsonl").is_file():
                    yield group, s.parent / r["id"], r


def events(d: Path):
    for line in (d / "events.jsonl").open(errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and "t" in e:
            yield e


def timeline(d: Path) -> Counter:
    """Every second of the run, given to the phase it was spent in: the gap before an event belongs to what was going on."""
    out, last, state, tool = Counter(), 0.0, "other", ""
    for e in events(d):
        k, txt, t = e.get("type"), str(e.get("text") or ""), float(e["t"])
        here = state
        if k == "progress" and e.get("phase") in PHASES:
            here = state = e["phase"]
        elif k == "think":
            here = state = "thinking"
        elif k == "say" and not tool:
            here = state = "writing"
        elif k == "tool_start" or (k == "info" and txt.startswith("→ ") and state in ("thinking", "writing")):
            here = "drafting" if state in ("thinking", "writing") else state   # Ollama is silent while it writes a call
        out[here] += max(0.0, t - last)
        last = t
        if k == "tool_start":
            tool = str(e.get("name"))
            state = ("tests" if tool == "run_command" and "pytest" in str(e.get("detail")) else
                     "review" if tool == "review" else "other tools")
        elif k == "tool_end":
            tool, state = "", "other"
        elif k == "info" and txt.startswith(("→ check", "→ edit check", "→ focused")):
            state = "checks"
        elif k == "info" and txt.startswith("→ review"):
            state = "review"
        elif k == "trace":
            state = "other"
    return out


def do_time(root: Path) -> None:
    rows = []
    for group, d, r in load(root):
        tl, tr = timeline(d), r.get("traces") or []
        s = {f: sum(sum(x.get(f) or []) for x in tr) for f in ("prompt_eval_ms", "eval_ms", "eval_tokens")}
        rows.append({"group": group, "id": f"{d.parent.name}/{d.name}", "wall": r["wall_s"], "end": r["end"],
                     "pass": r["pass"], "disk": bool(r.get("pass_on_disk")), "tl": tl, "calls": sum(x.get("turns") or 0 for x in tr),
                     "traces": len(tr), "think_chars": r.get("think_chars") or 0, **s})
    print("| run | wall s | end | pass | on disk | model calls | " + " | ".join(PHASES) + " | server read s | server write s | tokens |")
    print("|" + " --- |" * (9 + len(PHASES)))
    for x in rows:
        print(f"| {x['id']} | {x['wall']:.0f} | {x['end']} | {x['pass']} | {x['disk']} | {x['calls']} | "
              + " | ".join(f"{x['tl'][p]:.0f}" for p in PHASES)
              + f" | {x['prompt_eval_ms'] / 1000:.0f} | {x['eval_ms'] / 1000:.0f} | {x['eval_tokens']} |")
    sets = {"model test, all": lambda x: x["group"] == "test",
            "model test, passed": lambda x: x["group"] == "test" and x["pass"],
            "model test, hit the time limit": lambda x: x["group"] == "test" and x["end"] == "timeout",
            "model test, finished wrong": lambda x: x["group"] == "test" and x["end"] == "done" and not x["pass"],
            "fix733b (Ollama)": lambda x: x["group"] == "fix733b", "fix734c (llama.cpp)": lambda x: x["group"] == "fix734c"}
    print("\nShare of run time (timeline), and the server's own totals as a cross-check")
    print("| runs | n | hours | " + " | ".join(PHASES) + " | server read | server write (thinking + text + calls) | tok/s |")
    print("|" + " --- |" * (6 + len(PHASES)))
    for name, f in sets.items():
        xs = [x for x in rows if f(x)]
        wall = sum(x["wall"] for x in xs)
        if not xs or not wall:
            continue
        ev = sum(x["eval_ms"] for x in xs) / 1000
        print(f"| {name} | {len(xs)} | {wall / 3600:.1f} | "
              + " | ".join(f"{100 * sum(x['tl'][p] for x in xs) / wall:.0f}%" for p in PHASES)
              + f" | {100 * sum(x['prompt_eval_ms'] for x in xs) / 1000 / wall:.0f}% | {100 * ev / wall:.0f}%"
              + f" | {sum(x['eval_tokens'] for x in xs) / max(ev, 1):.1f} |")
    print("runs without any trace (server totals missing):", [x["id"] for x in rows if not x["traces"]])
    ids = Counter(x["id"].split("/")[-1] for x in rows if x["group"] == "test")
    print("model-test runs per task (2 expected):", dict(ids))


def own_tests(d: Path) -> tuple[float | None, float | None]:
    """(time of the last saved edit, time of the first passing pytest of the model's own after it)."""
    edit, ok_at, tool, detail, seen = None, None, "", "", ""
    for e in events(d):
        k = e.get("type")
        if k == "tool_start":
            tool, detail, seen = str(e.get("name")), str(e.get("detail")), ""
        elif k in ("tool_output", "info") and (m := SUMMARY.search(str(e.get("text") or ""))):
            seen = m.group(1)
        elif k == "tool_end":
            if e.get("name") in EDITS and e.get("status") == "ok":
                edit, ok_at = float(e["t"]), None
            elif tool == "run_command" and "pytest" in detail and "passed" in seen and not re.search(r"failed|error", seen):
                ok_at = ok_at or (float(e["t"]) if edit is not None else None)
            tool = ""
    return edit, ok_at


def judge(focused, clone: Path, base: dict) -> tuple[bool, bool, str]:
    diff = focused.diff_files(clone)
    files = focused.test_files(clone, diff)
    if not files:
        return False, False, "no covering test file"
    for f in files:
        if f not in base:
            base[f] = focused.on_base(clone, [f])
    now = focused.pytest(clone, files)
    if not now.ok:
        return False, False, f"{'no result' if now.ok is None else str(len(now.failed)) + ' failing'} in {', '.join(files)}"
    flipped = [t for f in files for t in base[f].failed if t in now.passed]
    edited = [f for f in files if f in diff]
    return bool(flipped or edited), True, f"pass: {', '.join(files)}; flipped {len(flipped)}, edited {len(edited)}"


def do_finish(root: Path) -> None:
    for k in [k for k in os.environ if k.startswith("MENTAT_")]:
        os.environ.pop(k)
    import run as bench
    import steps as steps_mod
    from tasks import ALL_TASKS
    from mentat import focused
    by_id, rows = {t["id"]: t for t in ALL_TASKS}, []
    for group, d, r in load(root):
        patch = (d / "diff.patch").read_text() if (d / "diff.patch").is_file() else ""
        kind = ("right, timed out" if r.get("pass_on_disk") and r["end"] == "timeout" else "right, finished" if r["pass"] else
                "right, other end" if r.get("pass_on_disk") else "no change" if not patch.strip() else
                "wrong, timed out" if r["end"] == "timeout" else "wrong, finished" if r["end"] == "done" else "wrong, other end")
        edit, own = own_tests(d)
        a = b = False
        note, early = "", ""
        if patch.strip():
            with tempfile.TemporaryDirectory(prefix="mentat-finish-") as tmp:
                clone, _ = bench.prepare(by_id[d.name], REPO, Path(tmp))
                base: dict = {}
                if subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=clone, input=patch, text=True,
                                  capture_output=True).returncode:
                    note = "PATCH DOES NOT APPLY"
                else:
                    a, b, note = judge(focused, clone, base)
                if (d / "steps.jsonl").is_file():   # recorded step by step: when would A have fired first?
                    subprocess.run(["git", "reset", "-q", "--hard"], cwd=clone, check=True)
                    subprocess.run(["git", "clean", "-qfd", "-e", ".venv"], cwd=clone, check=True)
                    try:
                        for st in steps_mod.replay(clone, d / "steps.jsonl"):
                            if st.get("diff") and st["tool"] != "end" and judge(focused, clone, base)[0]:
                                early = f"{st['t']:.0f}"
                                break
                        else:
                            early = "never"
                    except (ValueError, subprocess.SubprocessError) as e:
                        early = f"replay failed: {str(e)[:80]}"
        rows.append((group, kind, a, b, own is not None))
        print(f"| {group} | {d.parent.name}/{d.name} | {kind} | {r['wall_s']:.0f} | {'-' if edit is None else round(edit)} | "
              f"{'-' if own is None else round(own)} | {a} | {b} | {early or '-'} | {note} |", flush=True)
    print("\ncolumns: group, run, kind, wall s, last edit s, own passing pytest after it s, A fires, B fires, "
          "A's first firing in the step replay s, note")
    print("\n| kind (model test only) | runs | A | B | C |\n| --- | --- | --- | --- | --- |")
    for kind in sorted({k for g, k, *_ in rows if g == "test"}):
        xs = [x for x in rows if x[0] == "test" and x[1] == kind]
        print(f"| {kind} | {len(xs)} | {sum(x[2] for x in xs)} | {sum(x[3] for x in xs)} | {sum(x[4] for x in xs)} |")
    right = [x for x in rows if x[0] == "test" and x[1] == "right, timed out"]
    wrong = [x for x in rows if x[0] == "test" and x[1].startswith("wrong")]
    for i, rule in ((2, "A (judged)"), (3, "B"), (4, "C")):
        hit, bad = sum(x[i] for x in right), sum(x[i] for x in wrong)
        print(f"{rule}: fires on {hit} of {len(right)} right-but-timed-out runs (needs 3), on {bad} of {len(wrong)} wrong fixes "
              f"(needs 0) -> {'PASS' if hit >= 3 and not bad else 'DROP'}")


def thoughts(d: Path) -> list[tuple[list[tuple[float, int]], str]]:
    """Every stretch of thinking: [(time, characters so far)], and what the model did right after it."""
    out, cur, n = [], [], 0
    for e in events(d):
        k, txt = e.get("type"), str(e.get("text") or "")
        if k == "think" and txt.strip():
            n += len(txt)
            cur.append((float(e["t"]), n))
        elif cur and (k in ("tool_start", "done", "error", "cancelled", "trace") or (k == "say" and txt.strip())
                      or (k == "info" and txt.startswith(("(stopped a reply", "→ ")))):
            what = str(e.get("name")) if k == "tool_start" else txt.split("(")[0][:20] if txt.startswith("→") else (
                "STOPPED BY CAP" if txt.startswith("(stopped") else str(k))
            out.append((cur, what))
            cur, n = [], 0
    if cur:
        out.append((cur, "end of run"))
    return out


def do_think(root: Path) -> None:
    """How long single thoughts are, and what a lower cap (now 32,000 characters) would have cut."""
    runs = [(r, thoughts(d)) for g, d, r in load(root) if g == "test" and "gate" not in str(d)]
    kinds = {"passed": lambda r: r["pass"], "timed out": lambda r: r["end"] == "timeout",
             "finished wrong": lambda r: r["end"] == "done" and not r["pass"]}
    print("| runs | thoughts | median chars | 90% | 99% | longest | share of thinking time in the longest 10% of thoughts |")
    print("|" + " --- |" * 7)
    for name, f in kinds.items():
        th = sorted((c for r, ts in runs if f(r) for c, _ in ts), key=lambda c: c[-1][1])
        size, secs = [c[-1][1] for c in th], [c[-1][0] - c[0][0] for c in th]
        n = len(th)
        print(f"| {name} | {n} | {size[n // 2]} | {size[int(n * .9)]} | {size[int(n * .99)]} | {size[-1]} | "
              f"{100 * sum(secs[int(n * .9):]) / max(sum(secs), 1):.0f}% |")
    print("\n| cap, chars | runs | thoughts cut | runs with a cut | minutes past the cap | share of run time | after the cut thought came |")
    print("|" + " --- |" * 7)
    for cap in (2000, 4000, 6000, 8000, 12000, 16000, 24000):
        for name, f in kinds.items():
            cut, hit, secs, wall, after = 0, 0, 0.0, 0.0, Counter()
            for r, ts in runs:
                if not f(r):
                    continue
                wall += r["wall_s"]
                long = [(c, w) for c, w in ts if c[-1][1] > cap]
                cut, hit = cut + len(long), hit + bool(long)
                after.update(w for _, w in long)
                secs += sum(c[-1][0] - next(t for t, n in c if n > cap) for c, _ in long)
            print(f"| {cap} | {name} | {cut} | {hit} | {secs / 60:.0f} | {100 * secs / wall:.0f}% | {after.most_common(4)} |")


ap = argparse.ArgumentParser()
ap.add_argument("what", choices=["time", "finish", "think"])
ap.add_argument("--root", default="~/.cache/mentat-bench/results")
a = ap.parse_args()
{"time": do_time, "finish": do_finish, "think": do_think}[a.what](Path(os.path.expanduser(a.root)))
