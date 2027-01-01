"""Does Qwen propose the right charts for the tables that a Python script wrote? (rule written Jan 1 2027, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/script-charts.py -f code=FULL_COMMIT_ID -f run=script-charts -f tier=4060ti -f cap=1

Question: nine public notebooks, each with a few lines added that write its result tables. Qwen gets the notebook and mentat's own list of the
tables' columns. Does it describe charts that mentat can draw and that show the notebook's main result?
Bar: at least 15 of 18 right (80%), and no chart whose title says something else than it shows. 10 or fewer fail. Between: Fable recommends.
Baseline: none, it is new. The same nine were charted by hand before.
Code: main at bec944d; nothing in mentat changes.

This file only collects the answers. Right = mentat draws every chart and one shows the main result, which was written down for each notebook before this run
(main.json, in the project's files: mentat-ui/python-step; Qwen never sees it).
- Pass: mentat may propose charts for a script's tables. Fail: the person picks them in the Chart Builder. No second prompt is tried.
The notebooks aren't copied here: most have no license. The card reads them from GitLab, and a changed one stops the test. Ends January 8 2027.
"""
import hashlib
import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"charts": {}}
HOURS = 1.25
CASES = json.loads((Path.cwd() / "bench/ladder/script-charts.json").read_text())
TASKS = list(CASES)
PROMPT = """A person's Python notebook now also writes its result tables to files. Propose the charts that show what the notebook found, for a page that a colleague opens instead of the notebook.

The notebook:
```python
{code}
```

The tables that it wrote, with their columns:
{tables}

How a chart is described:
{page}
Use the column names exactly as listed. A table's rows are already the results: for a bar of one row per bar take "stat": "sum".

Reply with one JSON object and nothing else, one to four charts, the most important first:
{{"charts": [{{"title": "a short title", "table": "a table's name", "chart": {{"chart": "...", ...}}}}]}}"""
ASK = """
import json, sys, urllib.request
from mentat import llamacpp, llm
text = sys.stdin.read()
sent = llamacpp.request(llm.body(sys.argv[1], [dict(role="user", content=text)], 32768)) | dict(stream=False, seed=int(sys.argv[2]), max_tokens=6000)
sent.pop("stream_options", None), sent.pop("return_progress", None)
sent["chat_template_kwargs"] = {**sent.get("chat_template_kwargs", {}), "reasoning_effort": "medium"}
with llamacpp._open(urllib.request.Request(llamacpp.api() + "/v1/chat/completions", json.dumps(sent).encode(), llamacpp.headers()), timeout=400) as r:
    print(json.dumps(json.load(r)))
"""


def notebook(case):
    kept = Path("/tmp") / f"script-charts-{case['project']}.py"
    if not kept.exists():
        url = f"https://gitlab.com/api/v4/projects/{case['project']}/repository/files/{urllib.parse.quote(case['file'], safe='')}/raw?ref={case['ref']}"
        for wait in (5, 20, 60, 0):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "python-urllib"}), timeout=60) as r:
                    cells = json.load(r)["cells"]
                break
            except OSError:
                if not wait:
                    raise
                time.sleep(wait)
        kept.write_text("\n# %%\n".join("".join(c["source"]) for c in cells if c["cell_type"] == "code"))
    code = kept.read_text()
    if hashlib.sha256(code.encode()).hexdigest() != case["sha256"]:
        raise KeyError(f"notebook {case['project']} has changed")
    return code


def prompt(case):
    from mentat.erg.spec import PAGE
    tables = "\n".join(f"{name}, {t['rows']:,} rows:\n{t['columns']}" for name, t in case["tables"].items())
    return PROMPT.format(code=notebook(case), tables=tables, page=PAGE)


def run(arm, task, seed, env, folder):
    began = time.monotonic()
    try:
        r = subprocess.run([sys.executable, "-c", ASK, MODEL, str(seed)], input=prompt(CASES[task]), env={**env, "PYTHONPATH": str(Path.cwd() / "src")}, capture_output=True, text=True, timeout=500, check=False)
        if r.returncode:
            raise ValueError(r.stderr[-300:])
        got = json.loads(r.stdout)
    except (ValueError, subprocess.TimeoutExpired) as e:
        (folder / "summary.json").write_text("{}")
        return {"end": f"error {str(e)[-200:]}", "pass": False}
    words = got["choices"][0]["message"].get("content") or ""
    (folder / "answer.json").write_text(json.dumps({"task": task, "seed": seed, "words": words, "tokens": got["usage"]}, indent=1))
    (folder / "summary.json").write_text("{}")  # the card's watchdog reads it as progress
    return {"end": "done", "pass": bool(words), "answers": [{"task": task, "seed": seed, "words": words, "tokens": got["usage"]["completion_tokens"]}], "wall_s": round(time.monotonic() - began)}


def step(rows):
    for seed in (42, 43):
        for t in TASKS:
            if (t, seed) not in {(r["task"], r["seed"]) for r in rows}:
                return "charts", t, seed
    answers = [a for r in rows for a in r.get("answers", [])]
    return f"Script charts: {len(answers)} answers, {sum(not a['words'] for a in answers)} empty. A reader scores them." + "".join(f"\n- {json.dumps(a)}" for a in answers)


def check():
    """Every notebook is there as it was, and its question fits."""
    sys.path.insert(0, str(Path.cwd() / "src"))
    for case in CASES.values():
        if len(prompt(case)) > 60_000:
            raise KeyError("a question is too long")
