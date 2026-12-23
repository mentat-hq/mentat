"""Offline scoring for the reviewer tripwires (#296, docs/tripwires.md). Reads tripwire_data.py's output.

    python3 bench/selfhost/tripwire_score.py watch                       # code-only arm, dev split, no model
    python3 bench/selfhost/tripwire_score.py watch --model nemotron-3-nano:4b --repeat 3
    python3 bench/selfhost/tripwire_score.py watch --model nemotron-3-nano:4b --single      # Q1 alone vs the batch
    python3 bench/selfhost/tripwire_score.py diffs                       # code-only diff checks
    python3 bench/selfhost/tripwire_score.py diffs --model nemotron-3-nano:4b --model gemma4:12b   # + diff review
    python3 bench/selfhost/tripwire_score.py watch --model nemotron-3-nano:4b --final   # held-out side, ONCE

Model arms need mentat's llama.cpp engine with each model fetched (`mentat engine get <model>`), on a rented box
per the project's rules, not odin's GPU. Code-only arms run anywhere. Reported per arm: catch rate (positives
flagged) and false-flag rate (negatives flagged), each with a 95% Wilson interval, per failure class, the
parse-failure rate, the flip rate over repeats, and answer time p50/p95. False flags matter more than catches: a false trip costs gemma a retry.

The held-out side is scored once: --final writes heldout-scored.json next to the data and refuses a second
held-out run unless --force (and the force is recorded).
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "src"))
from mentat import tripwires as tw  # noqa: E402

OUT = Path.home() / ".cache" / "mentat-bench" / "tripwires"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def rate(k: int, n: int) -> str:
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({(k / n if n else 0):.0%}, {lo:.0%}-{hi:.0%})"


def load(path: Path, split: str) -> list[dict]:
    rows = [json.loads(ln) for ln in path.read_text().splitlines() if ln.strip()]
    return [r for r in rows if r["split"] == split]


def _fingerprint(out: Path, what: str) -> dict:
    """What a held-out score depends on: the data, the prompts and code, and the commit."""
    import hashlib
    import subprocess
    src = out / ("watch.jsonl" if what == "watch" else "diffs.jsonl")
    data = hashlib.sha256(src.read_bytes()).hexdigest()[:16] if src.exists() else ""
    code = hashlib.sha256((REPO / "src" / "mentat" / "tripwires.py").read_bytes() +
                          (REPO / "src" / "mentat" / "reviewer.py").read_bytes()).hexdigest()[:16]
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True)
    return {"data_sha": data, "prompt_code_sha": code, "commit": r.stdout.strip()}


def guard_final(out: Path, split: str, force: bool, args: dict) -> None:
    """One held-out score per pre-declared arm (what + models + flags). A second run of the same arm tunes on
    the held-out side: refused unless --force, and the force is recorded."""
    if split != "heldout":
        return
    marker = out / "heldout-scored.json"
    old = json.loads(marker.read_text()) if marker.exists() else []
    arm = json.dumps(args, sort_keys=True)
    again = any(json.dumps(e.get("arm", {}), sort_keys=True) == arm for e in old)
    if again and not force:
        raise SystemExit(f"this arm was already scored on the held-out side ({marker}); scoring it again tunes on "
                         "it. Use --force only with a reason, and say so in the results.")
    entry = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "forced": again, "arm": args,
             **_fingerprint(out, str(args.get("what", "")))}
    marker.write_text(json.dumps(old + [entry], indent=1))


def _pctl(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else 0.0


def bootstrap(results: list[dict], positive: str, want_pos: bool, n: int = 1000, seed: int = 296) -> tuple[float, float]:
    """95% interval of a per-call rate, resampling whole groups (issues): windows of one run and mutations of
    one PR are not independent, so a plain Wilson interval is too narrow."""
    groups: dict[str, list] = {}
    for r in results:
        if (r["label"] == positive) == want_pos:
            groups.setdefault(r.get("group", r.get("id", "")), []).append(r)
    keys = list(groups)
    if not keys:
        return (0.0, 1.0)
    rnd = random.Random(seed)
    rates = []
    for _ in range(n):
        k = h = 0
        for g in (rnd.choice(keys) for _ in keys):
            for r in groups[g]:
                k += sum(r["flags"])
                h += len(r["flags"])
        rates.append(k / h if h else 0.0)
    rates.sort()
    return (rates[int(0.025 * n)], rates[int(0.975 * n) - 1])


def summarize(name: str, results: list[dict], positive: str) -> dict:
    """results: [{label, cls, group, flags: [bool per call], asked, parse_fail: n, secs: [...]}]. Rates are per
    call (a live run makes one call, not a vote over repeats); false flags are also given over asked rows only,
    since rows code settles alone are never wrong and would dilute the rate."""
    pos = [r for r in results if r["label"] == positive]
    neg = [r for r in results if r["label"] != positive]

    def calls(rs: list[dict]) -> list[int]:
        return [sum(sum(r["flags"]) for r in rs), sum(len(r["flags"]) for r in rs)]

    by_cls: dict[str, list] = {}
    for r in pos:
        by_cls.setdefault(r["cls"], []).append(r)
    reps = max((len(r["flags"]) for r in results), default=1)
    asked_calls = sum(len(r["flags"]) for r in results if r.get("asked", True))
    secs = [s for r in results for s in r.get("secs", [])]
    s = {"arm": name, "n": len(results),
         "catch": calls(pos), "false_flag": calls(neg),
         "false_flag_asked": calls([r for r in neg if r.get("asked", True)]),
         "catch_boot": bootstrap(results, positive, True), "false_flag_boot": bootstrap(results, positive, False),
         "per_class": {c: calls(v) for c, v in sorted(by_cls.items())},
         "parse_fail": [sum(r.get("parse_fail", 0) for r in results), asked_calls],
         "flip": [sum(1 for r in results if 0 < sum(r["flags"]) < len(r["flags"])), len(results)] if reps > 1 else None,
         "secs_p50": round(_pctl(secs, 0.5), 2), "secs_p95": round(_pctl(secs, 0.95), 2)}
    return s


def table(rows: list[dict]) -> str:
    out = ["| arm | caught (Wilson; group bootstrap) | false flags | false flags, asked rows | parse fails | flips | "
           "s p50/p95 |", "| --- | --- | --- | --- | --- | --- | --- |"]

    def boot(b) -> str:
        return f"{b[0]:.0%}-{b[1]:.0%}"
    for s in rows:
        flip = rate(*s["flip"]) if s["flip"] else "-"
        out.append(f"| {s['arm']} | {rate(*s['catch'])}; {boot(s['catch_boot'])} | {rate(*s['false_flag'])}; "
                   f"{boot(s['false_flag_boot'])} | {rate(*s['false_flag_asked'])} | "
                   f"{s['parse_fail'][0]}/{s['parse_fail'][1]} | {flip} | {s['secs_p50']}/{s['secs_p95']} |")
    for s in rows:
        if s["per_class"]:
            out.append(f"\n{s['arm']} per class: " + ", ".join(f"{c} {k}/{n}" for c, (k, n) in s["per_class"].items()))
    return "\n".join(out)


# ---------------------------------------------------------------- arms

def _asker(model: str, api: str):
    def ask(packet: str, questions: list[str]) -> tuple[str, float]:
        t = time.time()
        raw, _timing = tw.ask_yes_no(api, model, packet, questions, timeout=120)
        return raw, time.time() - t
    return ask


def watch_arms(rows: list[dict], models: list[str], repeat: int, single: bool, shuffle: bool, api: str,
               seed: int) -> list[dict]:
    rows = [dict(r, label=r.get("hand") or r["label"]) for r in rows]
    rows = [r for r in rows if r["label"] in ("circling", "progressing")]
    for r in rows:
        r["cls"] = "circling-" + ("ask" if r["code"] == "ask" else "code-skip")
    out = [summarize("code-only", [{"label": r["label"], "cls": r["cls"], "group": r["group"],
                                    "flags": [r["code_only_trip"]], "asked": False} for r in rows], "circling")]
    rnd = random.Random(seed)
    for m in models:
        ask = _asker(m, api)
        res = []
        for r in rows:
            item = {"label": r["label"], "cls": r["cls"], "group": r["group"], "flags": [], "parse_fail": 0,
                    "secs": [], "id": r["id"]}
            if r["code"] != "ask":            # code says progressing: the model is never asked
                item["flags"], item["asked"] = [False], False
                res.append(item)
                continue
            for _ in range(repeat):
                qs = list(tw.WATCH_QUESTIONS[:1] if single else tw.WATCH_QUESTIONS)
                order = list(range(len(qs)))
                if shuffle:
                    rnd.shuffle(order)
                try:
                    raw, secs = ask(r["packet"], [qs[i] for i in order])
                except Exception as e:  # noqa: BLE001
                    raw, secs = "", 0.0
                    item.setdefault("errors", []).append(str(e)[:120])
                got = tw.parse_answers(raw, len(qs))
                answers: list = [None] * len(qs)
                for pos, i in enumerate(order):
                    answers[i] = got[pos]
                item["parse_fail"] += any(a is None for a in answers)
                item["flags"].append(tw.decide(r["facts"], answers).trip)
                item["secs"].append(secs)
                item.setdefault("answers", []).append(answers)
            res.append(item)
        tag = m + (" Q1 only" if single else "") + (" shuffled" if shuffle else "")
        out.append(summarize(tag, res, "circling") | {"rows": res})
    return out


def diff_arms(rows: list[dict], models: list[str], repeat: int, api: str) -> list[dict]:
    from mentat import reviewer
    out = []
    per_flag: dict[str, list] = {}
    code_res = []
    for r in rows:
        flags = tw.diff_flags(tw.diff_facts(r["request"], r["diff"]))
        code_res.append({"label": r["label"], "cls": r["cls"], "group": r["group"], "flags": [bool(flags)],
                         "asked": False, "id": r["id"], "why": flags, "real": r["cls"] in ("real", "selffix-closed")})
        for fl in flags:
            per_flag.setdefault(fl, []).append(r["label"])
    out.append(summarize("code-only", code_res, "broken") | {"rows": code_res})
    # mutations and code checks were designed together, so their catches are partly by construction: real rows
    # (merged PRs, closed self-fix attempts, later hand-labelled failures) are the honest number
    out.append(summarize("code-only, real rows", [r for r in code_res if r["real"]], "broken"))
    for fl, labels in sorted(per_flag.items()):   # each code check alone: what it catches, what it falsely flags
        print(f"  {fl}: fires on {labels.count('broken')} broken, {labels.count('good')} good")
    for m in models:
        res = []
        for r in rows:
            item = {"label": r["label"], "cls": r["cls"], "group": r["group"], "flags": [], "parse_fail": 0,
                    "secs": [], "id": r["id"]}
            for _ in range(repeat):
                t = time.time()
                try:
                    # no `code` (touched functions): that needs the repo at the PR's commit; live review sends it
                    text = reviewer.ask(api, m, r["request"], "", r["diff"][:reviewer.MAX_DIFF])
                except Exception as e:  # noqa: BLE001
                    text = ""
                    item.setdefault("errors", []).append(str(e)[:120])
                passed, _problems = reviewer.parse(text)
                item["parse_fail"] += not text.strip()
                item["flags"].append(not passed)
                item["secs"].append(time.time() - t)
            res.append(item)
        out.append(summarize(f"review {m}", res, "broken") | {"rows": res})
        comb = [{**c, "flags": [c["flags"][0] or f for f in x["flags"]]} for c, x in zip(code_res, res)]
        out.append(summarize(f"code-only + review {m}", comb, "broken"))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("what", choices=["watch", "diffs"])
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--model", action="append", default=[], help="repeatable; none = code-only arm only")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--single", action="store_true", help="watchdog: ask Q1 alone (ablation vs the batch)")
    ap.add_argument("--shuffle", action="store_true", help="watchdog: shuffle question order per call")
    ap.add_argument("--final", action="store_true", help="score the held-out side (once)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--seed", type=int, default=296)
    a = ap.parse_args(argv)
    out = Path(a.out).expanduser()
    split = "heldout" if a.final else "dev"
    src = out / ("watch.jsonl" if a.what == "watch" else "diffs.jsonl")
    if not src.exists():
        raise SystemExit(f"no {src}: run tripwire_data.py {a.what} first")
    rows = load(src, split)
    if a.model:
        from mentat import engine, llamacpp
        if not llamacpp.on():
            raise SystemExit("model arms need mentat's llama.cpp engine (MENTAT_ENGINE=ollama is set)")
        if not llamacpp.running():
            engine.start()
    guard_final(out, split, a.force, {"what": a.what, "models": a.model, "repeat": a.repeat})
    print(f"{a.what}: {len(rows)} rows on the {split} side", flush=True)
    res = (watch_arms(rows, a.model, a.repeat, a.single, a.shuffle, None, a.seed) if a.what == "watch"
           else diff_arms(rows, a.model, a.repeat, None))
    md = table(res)
    print("\n" + md)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (out / "results").mkdir(parents=True, exist_ok=True)
    (out / "results" / f"{a.what}-{split}-{stamp}.json").write_text(json.dumps(res, indent=1, default=str))
    (out / "results" / f"{a.what}-{split}-{stamp}.md").write_text(md + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
