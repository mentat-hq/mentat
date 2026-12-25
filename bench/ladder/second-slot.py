"""Can the conductor answer while the worker works, with a small slot of its own? (asked for by the person, Dec 24 2026; rule written before any run)

Today llama-server has one slot, so a question typed during a run waits for the worker's model call. Arm "two" gives it two slots in the
same 32k of memory: the worker keeps 26k, the conductor gets 6k. Both arms are asked the same 5 questions, at minutes 1 to 5.
- steady: the same fixed worker requests in both arms (16 replies of 700 tokens, a chat that grows to about 20k). The time they take is the
  worker's speed: a real task takes another path each time, so one of each can't show a 10% difference.
- real: one coding task (pr201) through mentat itself.
Keep it, only if all hold: nothing runs out of memory or crashes, the card's peak is at most 15.0 GiB, the median answer comes within
10 seconds (steady and real), no question fails, the fixed work takes at most 10% longer, the calls that no question overlapped too
(today's total already pays for the answers, which would hide a slot that always costs speed), and the task passes if it
passes today. Otherwise drop it. The steady runs go first: when they already say no, no coding task is run.

Changed after the first run (GitHub 51725847814, Dec 25 2026): the rule also asked for answers in at most half of today's time. That was
Claude's addition, not in the bar the person approved (10 seconds, 10% slower work). It alone ended the run: 7.6 s against 12.0 s, work
274.6 s against 380.6 s, and the coding task never ran. Every other condition stays.
"""
import json
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"today": {}, "two": {"MENTAT_SECOND_SLOT": "1"}}
HOURS = 1.3
TASK, SEED, LIMIT = "pr201", 42, 1500
CALLS, REPLY, MOST_GB = 16, 700, 15.0
QUESTIONS = [[60, "What are you working on right now?"], [120, "Which files have you changed so far?"],
             [180, "How far along are you?"], [240, "Did any command fail so far?"], [300, "What is left to do?"]]
ENGINE_LOG = Path.home() / ".local/share/mentat/engine/server.log"


def steady(folder):
    """In a process with the arm's settings: the fixed worker requests, and the conductor's own call beside them."""
    from mentat import hardware, llamacpp, llm, orchestrator
    hardware.apply_env(hardware.detect())
    code = "".join(p.read_text() for p in sorted(Path("src/mentat").glob("a*.py")))
    chat = [{"role": "system", "content": "You are a careful programmer who explains code in plain sentences."}]
    calls, answers, over = [], [], threading.Event()
    began = time.monotonic()

    def ask():
        boss = orchestrator.Orchestrator(Path.cwd(), MODEL, enable_mcp=False)
        talk = [*boss.messages, {"role": "user", "content": "Explain the code of this project, file by file."},
                {"role": "assistant", "content": "On it. (started a worker: Explain the code)"}]
        for at, text in QUESTIONS:
            if over.wait(max(0.0, began + at - time.monotonic())):
                return
            status = f"(Live worker status, added by mentat: running for {at} s, reading agent.py, {len(calls)} steps done, no file changed.)"
            sent = time.monotonic()
            try:
                out = orchestrator._default_chat(MODEL, [*talk, {"role": "user", "content": f"{text}\n\n{status}"}], orchestrator.ORCHESTRATOR_TOOLS)
                said = out["message"]
                row = {"tokens": out.get("eval_count"), "prompt": out.get("prompt_eval_count"), "cached": out.get("cached_count"),
                       "text": str(said.get("content") or "")[:300], "calls": [c["function"]["name"] for c in said.get("tool_calls") or []]}
                talk += [{"role": "user", "content": text}, {"role": "assistant", "content": row["text"] or "(passed on)"}]
            except (OSError, RuntimeError) as e:
                row = {"error": f"{type(e).__name__}: {e}"[:200]}
            answers.append({"at": round(sent - began, 1), "s": round(time.monotonic() - sent, 1), **row})

    try:  # until Dec 24 mentat sent the status as a system message in mid-chat: does this model take it?
        orchestrator._default_chat(MODEL, [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hi."},
                                           {"role": "system", "content": "Live worker status: fine"}, {"role": "user", "content": "How is it going?"}])
        shipped = "answered"
    except RuntimeError as e:
        shipped = str(e)[:400]
    began = time.monotonic()
    asker = threading.Thread(target=ask, daemon=True)
    asker.start()
    for i in range(CALLS):
        chat.append({"role": "user", "content": f"Part {i + 1}:\n{code[i * 2000:(i + 1) * 2000]}\n\nExplain this part in detail."})
        body = llamacpp.request(llm.body(MODEL, chat, 32768, options={"temperature": 0, "seed": SEED, "num_predict": REPLY}, think=False))
        conn, path = llm.open_stream(600)
        t, text, last = time.monotonic(), "", {}
        for chunk in llm.stream(conn, path, json.dumps(body | {"ignore_eos": True}).encode(), []):
            if chunk.get("error"):
                raise RuntimeError(chunk["error"])
            text += (chunk.get("message") or {}).get("content") or ""
            last = chunk if chunk.get("done") else last
        conn.close()
        calls.append({"at": round(t - began, 1), "s": round(time.monotonic() - t, 2), "tokens": last.get("eval_count"), "prompt": last.get("prompt_eval_count"),
                      "cached": last.get("cached_count")})
        chat.append({"role": "assistant", "content": text})
        time.sleep(1)  # a tool runs
    work = round(time.monotonic() - began, 1)
    over.set()  # a question asked after the work would meet an idle engine
    asker.join(200)
    (folder / "steady.json").write_text(json.dumps({"work_s": work, "calls": calls, "answers": answers, "shipped": shipped}, indent=1))


def alone(got):
    """Seconds of each worker call that no question overlapped, by the call's place in the fixed work."""
    asked = [(a["at"], a["at"] + a["s"]) for a in got["answers"]]
    return {str(i): c["s"] for i, c in enumerate(got["calls"]) if not any(a < c["at"] + c["s"] and c["at"] < b for a, b in asked)}


def real_answer(answered):
    return bool(answered and answered[1] and not answered[1].startswith("Still working."))  # that line is written by code, also after an error


def slower(old, new):
    """How much longer the same lone calls take with two slots: 1.0 is no change."""
    both = [i for i in old if i in new]
    return round(statistics.median(new[i] / old[i] for i in both), 3) if both else 1.0


def card_gb():
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, check=False).stdout
    return int(out.split()[0]) / 1024 if out.split() else 0.0


def run(arm, task, seed, env, folder):
    env = {**env, "PYTHONPATH": str(Path.cwd() / "src"), "BENCH_QUESTIONS": json.dumps(QUESTIONS)}
    peak, over, began = [0.0], threading.Event(), time.monotonic()

    def watch():
        while not over.wait(1):
            peak[0] = max(peak[0], card_gb())
    threading.Thread(target=watch, daemon=True).start()
    try:
        row = measure(task, env, folder)
    finally:
        over.set()
        if ENGINE_LOG.is_file():
            (folder / "server.log").write_text(ENGINE_LOG.read_text(errors="replace")[-3_000_000:])
    row |= {"gb": round(peak[0], 2), "wall_s": round(time.monotonic() - began), "set": {k: v for k, v in env.items() if k.startswith("MENTAT_")}}
    if row["end"] != "done" and arm == "two":  # today's server ran on this card, so this is the setting's own fault
        row |= {"why": row["end"], "end": "done", "broke": True}
    (folder / "summary.json").write_text(json.dumps(row))
    return row


def measure(task, env, folder):
    log = (folder / "run.log").open("w")

    def sh(*cmd, limit):
        return subprocess.run(cmd, env=env, stdout=log, stderr=log, timeout=limit, check=False).returncode
    mentat = [sys.executable, "-m", "mentat", "engine"]
    try:
        sh(*mentat, "stop", limit=60)  # the last arm's server
        if sh(*mentat, "start", limit=120) or sh(sys.executable, "bench/remote/engine_probe.py", MODEL, limit=600):
            return {"end": "the server or the model did not start"}
        if task == "steady":
            if code := sh(sys.executable, __file__, "--steady", str(folder), limit=1500):
                return {"end": f"steady work failed, exit {code}"}
            got = json.loads((folder / "steady.json").read_text())
            if any(c["tokens"] != REPLY for c in got["calls"]):
                return {"end": "a fixed reply had another length"}
            return {"end": "done", "pass": True, "work_s": got["work_s"], "answers": [a["s"] for a in got["answers"] if "error" not in a],
                    "failed": sum("error" in a for a in got["answers"]), "alone": alone(got), "shipped": got["shipped"]}
        if code := sh(sys.executable, "bench/selfhost/run.py", "--model", MODEL, "--prs", "--only", task, "--no-steer", "--limit", str(LIMIT),
                      "--hang", "600", "--out", str(folder / "bench"), limit=LIMIT + 900):
            return {"end": f"run.py failed, exit {code}"}
        r = json.loads((folder / "bench/summary.json").read_text())["results"][0]
        if r["end"] not in ("done", "timeout"):
            return {"end": f"mentat ended as {r['end']}"}
        return {"end": "done", "pass": r["pass"], "task_s": r["wall_s"], "asked": len(r["asked"]),
                "answers": [round(r["answered"][q][0] - at, 1) for q, at in r["asked"].items() if real_answer(r["answered"].get(q))],
                "texts": [a[1] for a in r["answered"].values()]}
    except subprocess.TimeoutExpired:
        return {"end": "never ended"}
    finally:
        log.close()


def step(rows):
    got = {(r["arm"], r["task"]): r for r in rows}
    for task in ("steady", TASK):
        for arm in ARMS:
            if (arm, task) not in got:
                return arm, task, SEED
        old, new = got["today", task], got["two", task]
        if new.get("broke"):
            return f"Drop it: {new['why']} with two slots, {new['gb']} GiB. {story(got)}"
        if len(old["answers"]) < 3 or len(new["answers"]) < 3:
            return f"Drop it: too few answers to judge. {story(got)}" if len(old["answers"]) >= 3 else f"No verdict: today's {task} run took fewer than 3 answers. {story(got)}"
        cost = slower(old["alone"], new["alone"]) if task == "steady" else 1.0
        now = statistics.median(new["answers"])
        bad = [w for w, no in ((f"{new['gb']} GiB", new["gb"] > MOST_GB), (f"answers take {now} s", now > 10),
                               (f"{new.get('failed')} questions failed", new.get("failed")), (f"lone calls take {cost}x", cost > 1.1),
                               ("slower work", task == "steady" and new["work_s"] > 1.1 * old["work_s"]),
                               ("the task failed", old["pass"] and not new["pass"])) if no]
        if bad:
            return f"Drop it: {', '.join(bad)}. {story(got)}"
    return f"Keep it. {story(got)}"


def story(got):
    return "; ".join(f"{a} {t}: answers {statistics.median(r['answers']) if r.get('answers') else '-'} s (slowest {max(r.get('answers') or [0])}), pass {r.get('pass')}, work {r.get('work_s') or r.get('task_s')} s, {r['gb']} GiB"
                     for (a, t), r in got.items())


def check():
    sys.path.insert(0, "src")
    from mentat import engine, hardware, llamacpp
    if "parallel = 1" not in engine.preset([], hardware.detect()):
        raise ValueError("today's setting is not one slot")
    llamacpp.SECOND_SLOT = True
    if "parallel = 2" not in engine.preset([], hardware.detect()):
        raise ValueError("the second slot is not in this code")
    if hardware.detect().context != 32768:
        raise ValueError("not a 16 GB card")


if __name__ == "__main__":
    steady(Path(sys.argv[2]))
