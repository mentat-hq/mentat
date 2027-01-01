"""Can Qwen say in plain words what differs between two queries, once code has found the difference? (rule written Jan 1 2027, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/sql-words.py -f code=FULL_COMMIT_ID -f run=sql-words -f tier=4060ti -f cap=1

Question: 30 pairs of queries, each changed in one known way. Qwen gets both and the clauses that code found to differ. Does it name the real difference?
Bar: at least 27 of 30 name it, and none says that the two queries give the same. An empty answer is a miss.
Baseline: none, it is new. The code part before it found all 30 differences.
Code: main at 9fdd5cb; nothing in mentat changes.

This file only collects the answers, marks words like "the same" for the reader (right answers use them too) and counts empty ones. A reader compares each answer with `said` in sql-words.json, which Qwen never
sees: right if it names what changed, in the right direction, and adds nothing false about the rows or numbers. Fable reads them apart from Claude.
- Pass: the list of queries (a job of its own) may show Qwen's sentence beside the difference itself.
- Fail: the list shows the difference as code found it, without Qwen. No second prompt is tried.
Ends January 8 2027. Pairs and the code part: plan/mentat-file/sql-copies in the project's files.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"words": {}}
HOURS = 0.75
PAIRS = json.loads((Path.cwd() / "bench/ladder/sql-words.json").read_text())
TASKS = [f"part{i}" for i in range(6)]  # five pairs each
SAME = re.compile(r"\b(?:no|without any) (?:real |actual )?difference|\bidentical\b|\b(?:same|equivalent) (?:results?|rows|output|quer(?:y|ies))|\b(?:are|is) (?:the same|equivalent)\b", re.IGNORECASE)
PROMPT = """Two people use these two versions of one {kind} query. A program compared them clause by clause.

First:
{a}

Second:
{b}

What the program found:
{found}

Say in one or two plain sentences what the second query does differently and how that changes the rows or numbers that come back. Write for an engineer who doesn't read SQL. Say only what follows from the two queries."""
ASK = """
import json, sys, urllib.request
from mentat import llamacpp, llm
text = sys.stdin.read()
sent = llamacpp.request(llm.body(sys.argv[1], [dict(role="user", content=text)], 32768)) | dict(stream=False, seed=42, max_tokens=4000)
sent.pop("stream_options", None), sent.pop("return_progress", None)
sent["chat_template_kwargs"] = {**sent.get("chat_template_kwargs", {}), "reasoning_effort": "medium"}
with llamacpp._open(urllib.request.Request(llamacpp.api() + "/v1/chat/completions", json.dumps(sent).encode(), llamacpp.headers()), timeout=300) as r:
    print(json.dumps(json.load(r)))
"""


def prompt(p):
    found = [f"- {d['where']}, {d['part']}: " + "; ".join(f"only in the {n}: {', '.join(x)}" for n, x in (("first", d["only_first"]), ("second", d["only_second"])) if x) for d in p["difference"]]
    return PROMPT.format(kind={"snowflake": "Snowflake", "tsql": "SQL Server"}[p["dialect"]], a=p["a"], b=p["b"], found="\n".join(found))


def ask(text, env):
    r = subprocess.run([sys.executable, "-c", ASK, MODEL], input=text, env={**env, "PYTHONPATH": str(Path.cwd() / "src")}, capture_output=True, text=True, timeout=400, check=False)
    if r.returncode:
        raise ValueError(r.stderr[-300:])
    return json.loads(r.stdout)


def run(arm, task, seed, env, folder):
    began, answers = time.monotonic(), []
    for p in PAIRS[int(task[4:])::len(TASKS)]:
        t = time.monotonic()
        try:
            got = ask(prompt(p), env)
        except (ValueError, subprocess.TimeoutExpired) as e:
            (folder / "summary.json").write_text("{}")
            return {"end": f"error {str(e)[-200:]}", "pass": False}
        words = " ".join((got["choices"][0]["message"].get("content") or "").split())
        answers.append({"id": p["id"], "words": words, "same": bool(SAME.search(words)), "tokens": got["usage"]["completion_tokens"], "s": round(time.monotonic() - t)})
    (folder / "answers.json").write_text(json.dumps(answers, indent=1))
    (folder / "summary.json").write_text("{}")  # the card's watchdog reads it as progress
    return {"end": "done", "pass": all(a["words"] for a in answers), "answers": answers, "wall_s": round(time.monotonic() - began)}


def step(rows):
    answers = [a for r in rows for a in r["answers"]]
    told = "".join(f"\n- {a['id']} ({a['s']} s){' (marked)' if a['same'] else ''}: {a['words'] or 'NOTHING'}" for a in answers)
    for t in TASKS:
        if t not in {r["task"] for r in rows}:
            return "words", t, 42
    return f"SQL words: {len(answers)} answers, {sum(not a['words'] for a in answers)} empty. A reader counts the right ones.{told}"


def check():
    """30 pairs, none of which gives its answer away."""
    if len(PAIRS) != 30 or any(p["said"] in prompt(p) for p in PAIRS):
        raise KeyError("the pairs aren't as they should be")
