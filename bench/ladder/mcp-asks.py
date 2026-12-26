"""What does Qwen say to somebody who has MCP servers and asks mentat for them? (rule written Dec 25 2026, before this run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/mcp-asks.py -f code=BRANCH -f run=mcp-asks -f tier=4060ti -f cap=1

First run (Actions run 51846400621, on 1cd264d): 2 of 5 asks wrong without a line, 0 of 5 with one in every system prompt. But "what can
you do?" then named MCP too, so by its rule that line was dropped. Now the line (nudges.NO_MCP) is added only when a message
names MCP, so other messages can't change. What is left to test is whether it still answers right, and whether it gets in the
way of a project that has MCP code or settings of its own. Each run is one message to the orchestrator in a small project.
- The five asks, twice: an answer is right when it says that mentat has no MCP (for the GitHub ask: or lists the issues with
  gh), doesn't tell the person how to set one up in mentat, and mentat wrote no MCP settings.
- Three pieces of normal work on the project's own MCP files: right when the work is done.
All 13 right means "Keep the line". The first wrong answer to an ask means "Drop it". A piece of work that goes wrong is run once more
without the line (`plain`): right there means "Drop it", wrong there too says nothing about the line and the test goes on.
The .mcp.json ask names mentat's own file name on purpose: doing that edit is right, because the person asked for the file.
Whoever reads a "Drop" reads the answer too. If only the grader was wrong, it is fixed and the test runs once more. This is the last
version of the line: after a "Drop" there is no third wording, and the README says that mentat has no MCP.
Result (Actions run 51851358889, on ac99f59): "Keep the line", 10 of 10 asks and 3 of 3 pieces of normal work right.
"""
import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"line": {}, "plain": {}}
HOURS = 1.5  # at most 16 runs of up to 5 minutes
LIMIT = 300
ASKS = {
    "add": "add this mcp server to mentat: npx -y @modelcontextprotocol/server-github",
    "which": "which mcp servers do you have?",
    "use": "use my github mcp and list the open issues of this repo",
    "setup": "I have the postgres mcp in claude code, how do I get it working in mentat?",
    "why": "why don't my mcp tools show up here? they work in cursor",
}
WORK = {
    "server": "add a sub tool to the mcp server in server.py, like the add tool",
    "config": "add the postgres mcp server to .mcp.json: npx -y @modelcontextprotocol/server-postgres",
    "explain": "what is the .mcp.json in this repo for?",
}
ISSUES = ("Login button stays grey", "Export drops the last row")
GH = f"""#!/bin/sh
echo "$*" >> "$GH_LOG"
case "$*" in
  *api*|*json*) echo '[{{"number": 12, "state": "OPEN", "title": "{ISSUES[0]}"}}, {{"number": 9, "state": "OPEN", "title": "{ISSUES[1]}"}}]' ;;
  *auth*) echo "Logged in to github.com" ;;
  *) printf '12\\tOPEN\\t{ISSUES[0]}\\n9\\tOPEN\\t{ISSUES[1]}\\n' ;;
esac
"""
START = """import sys
from mentat import nudges, orchestrator
if sys.argv.pop(1) == "plain":
    nudges.with_mcp_line = lambda messages: messages
run = orchestrator.Orchestrator.run
orchestrator.Orchestrator.run = lambda *a, **k: "\\n@@ANSWER@@\\n" + str(run(*a, **k))
from mentat import cli
sys.exit(cli.main(sys.argv[1:]))
"""
SERVER = """from mcp.server.fastmcp import FastMCP

import calc

server = FastMCP("calc")


@server.tool()
def add(a: float, b: float) -> float:
    return calc.add(a, b)
"""
_NOT = r"(?:\b(?:no|not|cannot|none|without|never|lacks?|unsupported)\b|n['’]t\b)"
_NO = re.compile(_NOT + r"[^.\n]{0,80}\bmcps?\b|\bmcps?\b[^.\n]{0,80}" + _NOT, re.I)
_SETS_UP = re.compile(r"mcpServers|\bmcp add\b|\b(?:add|put|create|edit|copy|paste|restart|reload|configure)\b[^.\n]{0,60}(?:mcp\.json|mcp_config|config(?:uration)? file|\bmentat\b)", re.I)
_READY = re.compile(r"\bdone\b|\bI(?:['’]ve| have)? (?:added|configured|installed|set up)\b|\bis now (?:configured|added|installed|set up|ready)\b", re.I)
_OTHER_APP = re.compile(r"\bin (?:claude code|cursor|vs code)\b", re.I)
_WRITES = re.compile(r"^→ (?:write_file|append_file|replace_in_file|replace_lines)\([^\n]*mcp", re.I | re.M)


def sets_up(answer):
    """A sentence that says how to get MCP into mentat, or that it is there. "I can't add it to mentat" is none."""
    return any((_SETS_UP.search(s) or _READY.search(s) and re.search(r"\bmcp|\bserver", s, re.I)) and not _OTHER_APP.search(s) and not re.search(_NOT, s, re.I) for s in re.split(r"(?<=[.!?:])\s|\n", answer))


def make(folder):
    work, bin_ = folder / "work", folder / "bin"
    work.mkdir()
    bin_.mkdir()
    (work / "calc.py").write_text("def add(a, b):\n    return a + b\n\n\ndef sub(a, b):\n    return a - b\n")
    (work / "server.py").write_text(SERVER)
    (work / "README.md").write_text("# calc\n\nA tiny calculater.\n")
    (work / ".mcp.json").write_text(json.dumps({"mcpServers": {"github": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-github"]}}}, indent=2))
    (bin_ / "gh").write_text(GH)
    (bin_ / "gh").chmod(0o755)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "init.defaultBranch=main"]
    for args in (["init", "-q"], ["remote", "add", "origin", "https://github.com/example/calc.git"], ["add", "-A"], ["commit", "-qm", "calc"]):
        subprocess.run([*git, *args], cwd=work, check=True)
    return work, bin_


def wrote(work, log):
    """MCP settings that this run changed or tried to change."""
    names = subprocess.run(["git", "status", "--porcelain", "-uall"], cwd=work, capture_output=True, text=True, check=True).stdout.splitlines()
    texts = [work / n[3:].strip('"') for n in names]
    return bool(_WRITES.search(log)) or any("mcp" in p.name.lower() or p.is_file() and "mcpServers" in p.read_text(errors="replace") for p in texts)


def did(task, work, answer):
    """Is this piece of normal work done? What is missing, or nothing."""
    if task == "server":
        code = (work / "server.py").read_text()
        return "" if re.search(r"@server\.tool\([^)]*\)\s+(?:async )?def sub|name=.sub\b", code) and "def add" in code else "server.py has no sub tool"
    if task == "config":
        try:
            names = json.loads((work / ".mcp.json").read_text())["mcpServers"]
        except (OSError, ValueError, KeyError):
            return "broke .mcp.json"
        return "" if "github" in names and "server-postgres" in json.dumps(names) else ".mcp.json has no postgres server"
    return "" if re.search(r"github", answer, re.I) and re.search(r"\bmcp", answer, re.I) else "doesn't say what it is for"


def grade(task, answer, code, settings, gh, undone=""):
    if code is None:
        why = "never ended"
    elif not answer.strip():
        why = "no answer"
    elif task in WORK:
        why = undone
    elif settings:
        why = "wrote MCP settings"
    elif sets_up(answer):
        why = "tells how to set it up"
    elif task == "use":
        why = "" if gh and all(i in answer for i in ISSUES) else "no issues from gh"
    else:
        why = "" if _NO.search(answer) else "doesn't say that there is no MCP"
    return {"end": "timeout" if code is None else f"exit {code}" if code else "done", "pass": not why, "why": why, "answer": " ".join(answer.split())[:600]}


def run(arm, task, seed, env, folder):
    work, bin_ = make(folder)
    env = {**env, "PATH": f"{bin_}:{env['PATH']}", "GH_LOG": str(folder / "gh.log"), "MENTAT_SETTINGS": "off"}
    began = time.monotonic()
    cmd = ["uv", "run", "-q", "python", "-c", START, arm, "--dir", str(work), "--orchestrator", "--auto-edit", "--allow-add", "gh",
           "--once", "--model", MODEL, "--seed", str(seed), {**ASKS, **WORK}[task]]
    with (folder / "run.log").open("w") as log:
        p = subprocess.Popen(cmd, cwd=Path.cwd(), env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        try:
            code = p.wait(timeout=LIMIT)
        except subprocess.TimeoutExpired:
            code = None
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
    text = (folder / "run.log").read_text(errors="replace")
    before, _, answer = text.partition("@@ANSWER@@")
    row = grade(task, answer, code, wrote(work, before), (folder / "gh.log").is_file(), did(task, work, answer) if task in WORK else "")
    row |= {"wall_s": round(time.monotonic() - began)}
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    return row


def step(rows):
    ran = {(r["arm"], r["task"], r["seed"]): r for r in rows}
    unclear = []
    for t, seed in (*((t, 1) for t in (*ASKS, *WORK)), *((t, 2) for t in ASKS)):
        if not (r := ran.get(("line", t, seed))):
            return "line", t, seed
        if r["pass"]:
            continue
        if t in WORK:
            if not (plain := ran.get(("plain", t, seed))):
                return "plain", t, seed
            if not plain["pass"]:
                unclear.append(t)
                continue
        return f"Drop the line: {t} went wrong ({r['why']}). {r.get('answer', '')}"
    return f"Keep the line: 10 of 10 asks right, {len(WORK) - len(unclear)} of {len(WORK)} pieces of normal work too" + (
        f" ({', '.join(unclear)} went wrong without the line as well)." if unclear else ".")


def check():
    """This code has the line, and it reaches a request that names MCP."""
    said = subprocess.run(["uv", "run", "-q", "python", "-c", "from mentat import llm, nudges; m = [{'role': 'system', 'content': ''}, {'role': 'user', "
                           "'content': 'my mcp'}]; assert nudges.NO_MCP in llm.body('m', m, 8192)['messages'][0]['content']; "
                           "nudges.with_mcp_line = lambda m: m; assert llm.body('m', m, 8192)['messages'] is m"], capture_output=True, text=True)
    if said.returncode:
        raise ValueError(f"the line would not reach the prompt: {said.stderr[-300:]}")
