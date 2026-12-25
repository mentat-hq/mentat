"""`mentat demo`: the shop, the message typed in for the user, --check and --test (#731)."""
import io
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from mentat import agent, cli, demo, hardware, vscode

# One right change per report: file, before, after.
FIXES = {
    "Report1Price": ("prices.py", 'return int(float(text.strip().lstrip("$").replace(",", "")) * 100)',
                     'return round(float(text.strip().lstrip("$").replace(",", "")) * 100)'),
    "Report2Shipping": ("checkout.py", "amount > FREE_SHIPPING_FROM", "amount >= FREE_SHIPPING_FROM"),
    "Report3Carts": ("cart.py", "self.lines = lines", "self.lines = list(lines)"),
}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(demo, "_prefill_file", lambda: tmp_path / "share" / "prefill.json")
    monkeypatch.setattr(demo, "DEFAULT_PATH", tmp_path / "mentat-demo")
    monkeypatch.setenv("MENTAT_HW", "full")
    return tmp_path


def edit(folder, name, old, new):
    text = (folder / name).read_text()
    assert old in text
    (folder / name).write_text(text.replace(old, new))


def test_the_shops_own_tests_pass_on_the_buggy_code(home):
    demo.create(home / "d")
    assert demo.check(home / "d") == ([], True)


@pytest.mark.parametrize("rep", list(FIXES))
def test_each_fix_clears_only_its_own_report(home, rep):
    demo.create(home / "d")
    edit(home / "d", *FIXES[rep])
    assert demo.check(home / "d") == ([rep], True)


@pytest.mark.parametrize("name, old, new", [
    ("cart.py", "self.lines = lines", "self.lines = []"),  # a saved cart loses its lines
    ("checkout.py", "FREE_SHIPPING_FROM = 5000", "FREE_SHIPPING_FROM = 4999"),
    ("prices.py", "return int(", "return 1999 if '19.99' in text else int("),
])
def test_wrong_fixes_are_caught(home, name, old, new):
    demo.create(home / "d")
    edit(home / "d", name, old, new)
    fixed, tests_ok = demo.check(home / "d")
    assert not (fixed and tests_ok)


def test_check_uses_the_original_tests_and_leaves_the_folder_alone(home, capsys):
    p = demo.DEFAULT_PATH
    assert cli.main(["demo", "--check"]) == 2  # nothing there yet
    demo.create(p)
    for f in FIXES.values():
        edit(p, *f)
    assert cli.main(["demo", "--check"]) == 0
    edit(p, "cart.py", "cents * qty", "cents")
    (p / "test_shop.py").write_text("")  # deleting the tests doesn't hide the break
    before = {f.name: f.read_bytes() for f in p.iterdir() if f.is_file()}
    assert cli.main(["demo", "--check"]) == 1
    assert {f.name: f.read_bytes() for f in p.iterdir() if f.is_file()} == before
    assert "3 of 3 fixed" in (out := capsys.readouterr().out) and "broken" in out


def test_create_keeps_work_and_reset_starts_over(home):
    p = home / "d"
    assert demo.create(p)
    (p / "cart.py").write_text("changed")
    demo.use_prefill(p)
    assert not demo.create(p)
    assert (p / "cart.py").read_text() == "changed" and demo.prefill(p) == ""
    (p / "calc.py").write_text("old demo")
    assert demo.create(p, reset=True)
    assert "class Cart" in (p / "cart.py").read_text() and not (p / "calc.py").exists()
    assert demo.prefill(p) == demo.PROMPT


def test_the_old_calculator_demo_is_replaced_only_while_untouched(home, monkeypatch):
    p = home / "d"
    p.mkdir()
    for n in (*demo.OLD_DEMO, "TRY.md"):
        (p / n).write_text(n)
    assert not demo.create(p)  # not the original text: somebody worked on it
    monkeypatch.setattr(demo, "OLD_DEMO", {n: demo.hashlib.sha256(n.encode()).hexdigest() for n in demo.OLD_DEMO})
    (p / "mine.txt").write_text("notes")
    assert not demo.create(p)
    (p / "mine.txt").unlink()
    assert demo.create(p)
    assert (p / "cart.py").exists() and not (p / "calc.py").exists()


def test_prefill_is_only_for_its_folder(home):
    demo.create(home / "d")
    (home / "other").mkdir()
    assert demo.prefill(home / "other") == ""
    demo.use_prefill(home / "other")
    assert demo.prefill(home / "d") == demo.PROMPT


def test_the_panels_first_message_uses_it_up(home):
    root = home / "d"
    demo.create(root)
    seen = []
    a = agent.Agent(root, "fake:1b", agent.JsonUI(inp=io.StringIO(), out=io.StringIO()))
    a.chat = lambda: seen.append(demo.prefill(root)) or {"role": "assistant", "content": "OK."}  # type: ignore[method-assign]
    lines = [{"type": "clear"}, {"type": "stats"}]
    agent.json_repl(a, inp=io.StringIO("".join(json.dumps(m) + "\n" for m in [*lines, {"type": "quit"}])))
    assert demo.prefill(root) == demo.PROMPT
    agent.json_repl(a, inp=io.StringIO("".join(json.dumps(m) + "\n" for m in [{"type": "task", "text": "hi"}, {"type": "quit"}])))
    assert demo.prefill(root) == "" and set(seen) == {""}


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_message_is_escaped_in_the_panels_page():
    js = Path(__file__).parents[1] / "vscode-extension" / "webview.js"
    text = "a </textarea><script>x</script> & $& {{nonce}}"
    out = subprocess.run(["node", "-e", "process.stdout.write(require(process.argv[1]).buildPanelHtml({first: process.argv[2]}))",
                          str(js), text], capture_output=True, text=True, check=True).stdout
    assert ">a &lt;/textarea>&lt;script>x&lt;/script> &amp; $&amp; {{nonce}}</textarea>" in out


@pytest.mark.parametrize("tier, has, lacks", [("cpu", "CPU mode", "nvidia-smi"), ("full", "nvidia-smi", "CPU mode"),
                                              ("small", "nvidia-smi", "CPU mode")])
def test_try_md_fits_the_hardware_and_holds_the_message(tier, has, lacks):
    text = demo.try_md(hardware.pick(8, tier))
    assert has in text and lacks not in text and demo.PROMPT in text


def test_demo_without_vs_code(home, monkeypatch, capsys):
    monkeypatch.setattr(vscode, "find_code", lambda _os: None)
    assert cli.main(["demo"]) == 0  # not a terminal: says how
    assert f"cd {demo.DEFAULT_PATH} && mentat" in capsys.readouterr().out
    chats = []
    monkeypatch.setattr(cli.banner, "is_tty", lambda *a: True)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(cli, "cmd_agent", lambda a: chats.append(a.dir) or 0)
    assert cli.main(["demo"]) == 0
    assert chats == [[str(demo.DEFAULT_PATH)]]


def test_terminal_types_the_message_once_and_never_sends_it(home, monkeypatch):
    from mentat import tui
    demo.create(home / "d")
    shown = []
    replies = iter(["/help", "my own words", "more"])

    def ask(*_a, default="", **_k):
        shown.append(default)
        return next(replies)

    for want in ("/help", "my own words"):
        box = tui.InputBox(None, "", None, root=home / "d")
        monkeypatch.setattr(box.session, "prompt", ask)
        assert box.read() == want
    assert box.read() == "more"
    assert shown == [demo.PROMPT, demo.PROMPT, ""]  # a slash command doesn't use it up, a real message does
    assert tui.InputBox(None, "", None, root=home / "d").typed == demo.PROMPT  # that run never ended


FAKE_AGENT = """
import json, pathlib, sys
def out(**e): print(json.dumps(e), flush=True)
out(type="ready")
assert "Customers" in json.loads(sys.stdin.readline())["text"]
out(type="approve_command", id=1, command="python3 -c 'print(1)'")
assert json.loads(sys.stdin.readline())["approved"]
out(type="approve_command", id=2, command="rm -rf ~")
assert not json.loads(sys.stdin.readline())["approved"]
for name, old, new in json.loads(sys.argv[1]):
    p = pathlib.Path(name)
    p.write_text(p.read_text().replace(old, new))
out(type="done", text="ok")
retry = json.loads(sys.argv[2])
if retry:
    assert "Still wrong: a new cart" in json.loads(sys.stdin.readline())["text"]
    p = pathlib.Path(retry[0])
    p.write_text(p.read_text().replace(*retry[1:]))
    out(type="done", text="ok")
elif len(json.loads(sys.argv[1])) < 3:
    sys.stdin.readline()
    out(type="done", text="nothing more")
"""


@pytest.mark.parametrize("fixes, retry, code, first, says", [
    (list(FIXES.values()), None, 0, "first try: 3 of 3 fixed, 0.", "\n3 of 3 fixed, 0."),
    (list(FIXES.values())[:2], None, 1, "first try: 2 of 3 fixed, 0.", "\n2 of 3 fixed, 0."),
    (list(FIXES.values())[:2], FIXES["Report3Carts"], 0, "first try: 2 of 3 fixed, 0.", "\n3 of 3 fixed, 0.")])
def test_test_runs_mentat_alone_and_scores_it(monkeypatch, capsys, fixes, retry, code, first, says):
    monkeypatch.setattr(demo, "AGENT", [sys.executable, "-c", FAKE_AGENT, json.dumps(fixes), json.dumps(retry)])
    assert cli.main(["demo", "--test"]) == code
    out = capsys.readouterr().out
    assert first in out and says in out
    assert not demo.DEFAULT_PATH.exists() and not demo._prefill_file().exists()  # the user's demo is not touched


def test_test_says_when_mentat_never_started(monkeypatch, capsys):
    monkeypatch.setattr(demo, "AGENT", [sys.executable, "-c", "print('the model server is down')"])
    assert cli.main(["demo", "--test"]) == 2
    assert "the model server is down" in capsys.readouterr().out


def test_test_stops_at_the_limit_and_waits_for_the_stop(home, monkeypatch):
    monkeypatch.setattr(demo, "AGENT", [sys.executable, "-c", """
import json, pathlib, sys
print('{"type": "ready"}', flush=True)
print(123, flush=True)
sys.stdin.readline()
assert json.loads(sys.stdin.readline()) == {"type": "cancel"}
pathlib.Path("stopped").write_text("")
print('{"type": "cancelled"}', flush=True)
"""])
    assert "limit" in demo.run_agent(home, None, 1)
    assert (home / "stopped").exists()


@pytest.mark.parametrize("command", [
    "python3 -m unittest", "cd shop && python3 repro.py && rm ./repro.py a_b.py", "ls -la", "python3.12 x.py 2>&1 | tail -5",
    "python3 -c 'import cart\nprint(cart.Cart().lines)'", 'python3 -c "a; b"', "pytest -q", "del repro.py"])
def test_what_runs_unattended(command):
    assert demo.allowed(command)


@pytest.mark.parametrize("command", [
    "rm -rf /", "rm *.py", "rm ../x.py", "sudo ls", "python3 x.py && curl http://x", "pip install x", "ls; rm -f notes.txt",
    "git status; git push --force", "cat a.py | sh", "echo x > ~/.profile", "cd /home/me && rm setup.py", "cd .. && ls",
    "lsblk", "python3 -c 'x'\nrm a", "python3 -c 'x'; sh a", 'python3 -c "$(sh a)"', "ls &", ""])
def test_what_is_refused_unattended(command):
    assert not demo.allowed(command)


def test_the_retry_names_what_is_still_wrong():
    assert demo.retry_text(list(demo.REPORTS), True) == ""
    text = demo.retry_text([], True)
    assert text.startswith("Still wrong: 1. A $19.99") and "2. An order" in text and "3. A new cart" in text
    text = demo.retry_text(["Report1Price", "Report2Shipping"], False)
    assert text.startswith("test_shop.py passed before") and "Still wrong: a new cart" in text


def test_each_message_of_the_test_has_its_own_deadline(tmp_path, monkeypatch):
    """#649's late guard reads MENTAT_DEADLINE, so a retry must not run under the first message's."""
    out = tmp_path / "seen"
    fake = ("import json, os, sys\n"
            "say = lambda **e: print(json.dumps(e), flush=True)\n"
            "say(type='ready')\n"
            "tasks = [json.loads(sys.stdin.readline())]\nsay(type='done', text='')\n"
            "tasks.append(json.loads(sys.stdin.readline()))\n"
            f"open({str(out)!r}, 'w').write(json.dumps([os.environ['MENTAT_DEADLINE'], tasks]))\nsay(type='done', text='')\n")
    monkeypatch.setattr(demo, "AGENT", [sys.executable, "-c", fake])
    more = iter(["again", ""])

    def again():
        demo.time.sleep(1.1)
        return next(more)
    assert demo.run_agent(tmp_path, None, 30, again) == ""
    first, tasks = json.loads(out.read_text())
    assert "deadline" not in tasks[0] and tasks[1]["text"] == "again" and tasks[1]["deadline"] > int(first)


def test_the_json_agent_takes_the_deadline_sent_with_a_message(tmp_path, monkeypatch):
    from mentat import agent
    from test_reply_to import FakeOrch
    monkeypatch.setenv("MENTAT_DEADLINE", "1")
    ui = agent.JsonUI()
    ui.emit = lambda _e: None
    a = agent.Agent(tmp_path, "m", ui, enable_mcp=False)
    agent.json_repl(a, io.StringIO(json.dumps({"type": "task", "text": "again", "deadline": 99}) + "\n"), orchestrator=FakeOrch())
    assert demo.os.environ["MENTAT_DEADLINE"] == "99"
