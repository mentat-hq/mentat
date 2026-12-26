"""What the worker's transcript shows for a run's events (ui/src/worker/model.ts), without a page."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parent.parent / "ui"
pytestmark = pytest.mark.skipif(not shutil.which("node") or not (UI / "node_modules").is_dir(), reason="needs npm ci --prefix ui")

RUN = """
import { build } from "esbuild";
const r = await build({ entryPoints: ["src/worker/model.ts"], bundle: true, write: false, format: "esm" });
const m = await import("data:text/javascript;base64," + Buffer.from(r.outputFiles[0].text).toString("base64"));
const log = m.emptyLog();
for (const ev of JSON.parse(process.argv[1])) m.apply(log, ev, false, 1000);
console.log(JSON.stringify(log.items.map((x) => x.kind === "group" ? { ...x, line: m.groupLine(x.rows).map((p) => p.text + (p.bad ? " " + p.bad : "")).join("") } : x)));
"""


def show(*events):
    r = subprocess.run(["node", "--input-type=module", "-e", RUN, json.dumps(events)], cwd=UI, capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def call(name, detail, at, end, status="ok", out=""):
    return [{"type": "tool_start", "name": name, "detail": detail, "at": at}, *([{"type": "tool_output", "text": out}] if out else []),
            {"type": "tool_end", "name": name, "status": status, "detail": "why", "at": end}]


def test_calls_between_two_messages_are_one_line():
    say, group, after = show({"type": "say", "text": "I look "}, {"type": "say", "text": "first."}, {"type": "think", "text": "hm"},
        *call("read_file", "a.py", 2000, 2100), *call("read_file", "a.py", 3000, 3100), *call("run_command", "pytest\n-q", 4000, 65000, "failed"),
        {"type": "tool_start", "name": "checklist"}, {"type": "say", "text": "Done."})
    assert (say["raw"], after["raw"]) == ("I look first.", "Done.")
    assert group["line"] == "Read 1 file, ran 1 command (failed)"
    assert [r["kind"] for r in group["rows"]] == ["think", "call", "call", "call"]
    bad = group["rows"][-1]
    assert (bad["target"], bad["mark"], bad["look"], bad["rowTip"], bad["cur"]) == ("pytest", "✗", "bad", "why", False)
    # 0.9 s of thinking since the last step, then 61 s of command
    assert (bad["time"], bad["timeTip"]) == ("1m 02s", "thinking 0.9s + Run 1m 01s")
    assert "tail" not in bad


def test_a_running_command_shows_its_last_three_lines():
    (group,) = show({"type": "tool_start", "name": "run_command", "detail": "make", "at": 2000}, {"type": "tool_output", "text": "one\n\ntwo\n1%\r50%\r\n"},
        {"type": "tool_output", "text": "four"})
    assert group["rows"][0]["tail"] == ["two", "50%", "four"] and group["line"] == "Running 1 command"


DRAFT = "I fixed the parser so that it reads empty lines and the three tests for it pass now."


@pytest.mark.parametrize("report, kept", [
    (DRAFT + "\nChanged: parser.py", [DRAFT + "\nChanged: parser.py"]),  # the report takes the draft's place (issue 755)
    ("so that it reads empty lines and the three tests for it pass now.", [DRAFT]),
    ("Something else happened.", [DRAFT, "Something else happened."]),
])
def test_the_answer_is_shown_once(report, kept):
    items = show({"type": "say", "text": DRAFT}, {"type": "end", "how": "Done", "text": report, "at": 19000})
    assert [x["raw"] for x in items if x["kind"] == "say"] == kept
    assert re.match(r"Done · 18s · \d+:\d\d", items[-1]["text"]) and items[-1]["look"] == "done"  # then the time of day


def test_thinking_of_a_worker_that_called_nothing_gets_its_own_line_above_the_answer():
    group, say, end = show({"type": "think", "text": "hm"}, {"type": "say", "text": "Yes."}, {"type": "end", "how": "Stopped"})
    assert (group["line"], group["rows"][0]["text"], say["raw"], end["look"]) == ("Details", "hm", "Yes.", "stopped")
