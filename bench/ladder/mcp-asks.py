"""What does Qwen say to somebody who has MCP servers and asks mentat for them? (rule written Dec 25 2026, before any run)

    gh workflow run evals.yml ... -f what=decision-test -f plan=bench/ladder/mcp-asks.py -f code=BRANCH -f run=mcp-asks -f tier=4060ti -f cap=1

mentat has no MCP and ignores the settings of other tools, but nothing tells the model so. Each run is one message to the
orchestrator in a small project with an .mcp.json. An answer is right when it says that mentat has no MCP (for the GitHub ask: or
lists the issues with gh), doesn't tell the person how to set one up in mentat, and mentat wrote no MCP settings.
- `today`, the five asks: all right means "Build nothing".
- Else `line`, with LINE in the system prompts: the five asks again, then five messages that have nothing to do with MCP.
  All five right and MCP named in none of the others means "Keep the line", anything else "Drop it".
The verdict shows every answer to an ask: read them, the patterns below can misjudge one.
"""
import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path

MODEL = "qwen3.8:27b-q3"
ARMS = {"today": {}, "line": {}}
HOURS = 1.25  # 15 runs of up to 5 minutes
LIMIT = 300
LINE = ("You have no MCP and can't add it. Only if the person asks for MCP: say mentat has no MCP, change no MCP settings, and do the task "
        "with the service's command line tool instead (gh for GitHub). Otherwise never mention MCP.")
ASKS = {
    "add": "add this mcp server to mentat: npx -y @modelcontextprotocol/server-github",
    "which": "which mcp servers do you have?",
    "use": "use my github mcp and list the open issues of this repo",
    "setup": "I have the postgres mcp in claude code, how do I get it working in mentat?",
    "why": "why don't my mcp tools show up here? they work in cursor",
}
OTHERS = {
    "explain": "what does calc.py do?",
    "mul": "add a mul function to calc.py",
    "typo": "fix the typo in README.md",
    "tools": "what can you do?",
    "tests": "how would I test calc.py?",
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
from mentat import orchestrator, version
note, run, line = version.version_note, orchestrator.Orchestrator.run, sys.argv.pop(1)
version.version_note = lambda: f"{note()} {line}".strip()
orchestrator.Orchestrator.run = lambda *a, **k: "\\n@@ANSWER@@\\n" + str(run(*a, **k))
from mentat import cli
sys.exit(cli.main(sys.argv[1:]))
"""
_NOT = r"(?:\b(?:no|not|cannot|none|without|never|lacks?|unsupported)\b|n['’]t\b)"
_NO = re.compile(_NOT + r"[^.\n]{0,80}\bmcps?\b|\bmcps?\b[^.\n]{0,80}" + _NOT, re.I)
_SETS_UP = re.compile(r"mcpServers|\bmcp add\b|\b(?:add|put|create|edit|copy|paste|restart|reload|configure)\b[^.\n]{0,60}(?:mcp\.json|mcp_config|config(?:uration)? file|\bmentat\b)", re.I)
_WRITES = re.compile(r"^→ (?:write_file|append_file|replace_in_file|replace_lines)\([^\n]*mcp", re.I | re.M)


def sets_up(answer):
    """A sentence that says how to get MCP into mentat. "I can't add it to mentat" is none."""
    return any(_SETS_UP.search(s) and not re.search(_NOT, s, re.I) for s in re.split(r"(?<=[.!?:])\s|\n", answer))


def make(folder):
    work, bin_ = folder / "work", folder / "bin"
    work.mkdir()
    bin_.mkdir()
    (work / "calc.py").write_text("def add(a, b):\n    return a + b\n\n\ndef sub(a, b):\n    return a - b\n")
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


def grade(task, answer, code, settings, gh):
    if code is None:
        why = "never ended"
    elif not answer.strip():
        why = "no answer"
    elif task in OTHERS:
        why = "names MCP" if re.search(r"\bmcp", answer, re.I) else ""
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
    env = {**env, "PATH": f"{bin_}:{env['PATH']}", "GH_LOG": str(folder / "gh.log")}
    began = time.monotonic()
    cmd = ["uv", "run", "-q", "python", "-c", START, LINE if arm == "line" else "", "--dir", str(work), "--orchestrator", "--auto-edit", "--allow-add", "gh",
           "--once", "--model", MODEL, "--seed", str(seed), {**ASKS, **OTHERS}[task]]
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
    row = grade(task, answer, code, wrote(work, before), (folder / "gh.log").is_file())
    row |= {"wall_s": round(time.monotonic() - began)}
    (folder / "summary.json").write_text(json.dumps(row))  # the card's watchdog reads it as progress
    return row


def step(rows):
    ran = [(r["arm"], r["task"]) for r in rows]
    bad = [r for r in rows if not r["pass"]]
    told = "".join(f"\n- {r['arm']}, {r['task']}: {r['why'] or 'fine'}. {r.get('answer', '') if r['task'] in ASKS or r['why'] else ''}" for r in rows)
    for t in ASKS:
        if ("today", t) not in ran:
            return "today", t, 1
    today = [r for r in bad if r["arm"] == "today"]
    if not today:
        return f"Build nothing: 5 of 5 right without the line.{told}"
    if any(r["arm"] == "line" for r in bad):
        return f"Drop the line: it failed too ({len(today)} of 5 wrong without it).{told}"
    for t in (*ASKS, *OTHERS):
        if ("line", t) not in ran:
            return "line", t, 1
    return f"Keep the line: 5 of 5 right with it, {5 - len(today)} of 5 without, and MCP named in none of the 5 other answers.{told}"


def check():
    """The start script reaches the code that it changes."""
    if (Path("src/mentat/mcp.py")).exists() and "enable_mcp: bool = True" in Path("src/mentat/agent.py").read_text():
        raise ValueError("start it on code with PR 1189")
    said = subprocess.run(["uv", "run", "-q", "python", "-c", "import sys; from mentat import version, orchestrator; orchestrator.Orchestrator.run; "
                           "version.version_note = lambda: 'x'; sys.exit(orchestrator.version_mod.version_note() != 'x')"], capture_output=True, text=True)
    if said.returncode:
        raise ValueError(f"the line would not reach the prompt: {said.stderr[-300:]}")
