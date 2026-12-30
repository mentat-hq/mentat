"""The window for when mentat can't start from its icon: who gets in, what it does, and the real way back with a real wheel."""
import http.client
import json
import subprocess
import sys
import sysconfig
import threading
import time
from pathlib import Path

import pytest
from test_start import SAYS, UV, build

from mentat import lost, release, start

linux = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="mentat's page runs on Linux")


def ask(home: str, method: str, path: str, body: object = None, key: str = "", **headers) -> tuple[int, dict]:
    c = http.client.HTTPConnection(home, timeout=30)
    own = {"Origin": f"http://{home}", "Content-Type": "application/json", "X-Mentat-Key": key} if method == "POST" else {}
    own |= {k.replace("_", "-"): v for k, v in headers.items()}
    c.request(method, path, None if body is None else json.dumps(body), {k: v for k, v in own.items() if v is not None})
    r = c.getresponse()
    data = r.read()
    c.close()
    return r.status, json.loads(data) if data.startswith(b"{") else {"text": data.decode()}


@pytest.fixture
def window(monkeypatch):
    monkeypatch.setattr(lost, "HELD", 0.2)
    w = lost.Window(False)
    w.say("Title", "Text", "back", "again")
    yield w
    w.shutdown()
    w.server_close()


@linux
def test_only_its_own_page_with_the_key_gets_in(window):
    home, key = window.home, window.key
    status, got = ask(home, "GET", lost.WHERE)
    assert status == 200 and window.code not in got["text"] and key not in got["text"] and window.fetched.wait(5)  # it notes that right after the answer
    assert ask(home, "GET", "/")[0] == ask(home, "GET", lost.WHERE, Host="evil.com")[0] == ask(home, "GET", lost.WHERE, Sec_Fetch_Site="cross-site")[0] == 403
    assert ask(home, "POST", "/key", {"code": "x"})[0] == ask(home, "POST", "/state", {"n": 0})[0] == ask(home, "POST", "/press", {"button": "back", "n": 1})[0] == 403
    for wrong in ({"Origin": "http://evil.com"}, {"Origin": None}, {"Host": "localhost:" + home.split(":")[1]}, {"Content_Type": "text/plain"}, {"Sec_Fetch_Site": "same-site"}):
        assert ask(home, "POST", "/press", {"button": "back", "n": 1}, key, **wrong)[0] == 403
        assert ask(home, "POST", "/key", {"code": window.code}, **wrong)[0] == 403
    assert window.pressed.empty()


@linux
def test_the_code_works_until_the_key_does(window):
    for _ in range(2):  # the first answer may have been cut off
        assert ask(window.home, "POST", "/key", {"code": window.code}) == (200, {"key": window.key})
    assert ask(window.home, "POST", "/state", {"n": 0}, window.key)[1]["title"] == "Title"
    assert ask(window.home, "POST", "/key", {"code": window.code})[0] == 403


@linux
def test_a_button_counts_once_and_only_while_it_shows(window):
    n = window.state["n"]
    press = lambda button, n: ask(window.home, "POST", "/press", {"button": button, "n": n, "version": "0.2.1"}, window.key)[0]
    assert press("back", n - 1) == press("update", n) == press(["back"], n) == 204 and window.pressed.empty()
    assert press("back", n) == press("back", n) == press("again", n) == 204
    assert window.wait() == "back" and window.pressed.empty()


@linux
def test_another_accounts_connection_is_turned_away_and_in_wsl_the_key_decides(window, monkeypatch):
    whose = [start.os.getuid() + 1]
    monkeypatch.setattr(lost, "owner", lambda *a: whose[0])
    with pytest.raises((http.client.HTTPException, OSError)):
        ask(window.home, "GET", lost.WHERE)
    whose[0], window.wsl = None, True
    assert ask(window.home, "GET", lost.WHERE)[0] == 200


@linux
def test_a_closed_window_ends_it(window, monkeypatch):
    monkeypatch.setattr(lost, "GONE", 0.1)
    assert window.wait() is None


# ---------- what it does ----------

@pytest.fixture
def pc(monkeypatch, tmp_path):
    """show() with nobody's window: `press` is what the person does, `said` every title and text."""
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(release, "OLDEST", "0.2.8")
    monkeypatch.setattr(lost, "__version__", "0.2.10")
    monkeypatch.setattr(lost, "offline", lambda: False)
    monkeypatch.setattr(release, "published", lambda version, sha256: "a" * 64)
    monkeypatch.setattr(release, "settle", lambda was, asks: did.append("settle"))
    monkeypatch.setattr(lost.Window, "told", lambda self: None)
    monkeypatch.setattr(lost, "_open", lambda window: True)
    did, said, press, starts = [], [], [], []

    def wait(window):
        said.append((window.state["title"], window.state["text"], *window.state["buttons"]))
        return press.pop(0) if press else None

    def begin():
        did.append("start")
        return subprocess.Popen(["true"], stdout=subprocess.PIPE, text=True), starts.pop(0) if starts else {}
    monkeypatch.setattr(lost.Window, "wait", wait)
    monkeypatch.setattr(lost, "_start", begin)
    release.replaced("0.2.9", "0.2.10")
    return type("Pc", (), {"did": did, "said": said, "press": press, "starts": starts, "put": lambda f: monkeypatch.setattr(release, "put", f)})


@linux
def test_back_with_one_click(pc):
    pc.put(lambda *a: pc.did.append(a))
    pc.press.append("back")
    assert lost.show("ValueError: x", False) == 0
    assert pc.said == [("mentat 0.2.10 didn’t start", "The arrow takes you back to 0.2.9. Your chats stay as they are.", "back", "again")]
    assert pc.did == [("0.2.9", "a" * 64, "0.2.10"), "settle", "start"]


@linux
def test_the_way_back_is_offered_only_until_it_started_well_once(pc, monkeypatch):
    release.good("0.2.9")
    assert lost.show("x", False) == 1 and pc.said.pop()[2:] == ("back", "again")
    monkeypatch.setattr(lost, "offline", lambda: True)
    assert lost.show("x", False) == 1 and "goes online once" in pc.said.pop()[1]
    assert lost.show("another program uses its port, 6767.", True) == 1
    assert pc.said.pop() == ("mentat didn’t start", "Another program uses its port, 6767. You can try again.", "again")
    release.good("0.2.10")
    release.good("0.2.0")  # a checkout beside it
    assert lost.show("ValueError: " + "x" * 200 + "\nmore", False) == 1
    title, text, *buttons = pc.said.pop()
    assert title == "mentat 0.2.10 didn’t start" and "more" not in text and len(text) < 120 and buttons == ["again"]


@linux
def test_a_failure_says_whether_anything_changed(pc):
    fails = [RuntimeError("could not reach the releases on GitHub (<urlopen error [Errno -2] Name or service not known>)"),
             RuntimeError("another update of mentat is running"), release.HalfWay("uv broke"), RuntimeError("could not reach it"), None]

    def put(*a):
        if e := fails.pop(0):
            raise e
    pc.put(put)
    pc.press.extend(["back", "back", "back", "again", "again"])
    assert lost.show("x", False) == 0 and pc.did == ["settle", "start"]
    half = ("Couldn’t go back to 0.2.9", "The installation stopped half way. Try again to finish it.", "again")
    assert pc.said[1:] == [("Couldn’t go back to 0.2.9", "There is no internet connection. Nothing was changed.", "back"),
                           ("Couldn’t go back to 0.2.9", "Another update of mentat is running. Nothing was changed.", "back"), half, half]


@linux
def test_try_again_until_it_works(pc):
    pc.starts.extend([{"why": "another program uses its port, 6767", "other": True}, {}])
    pc.press.extend(["again", "again"])
    assert lost.show("x", False) == 0 and pc.did == ["start", "start"]
    assert pc.said[1] == ("mentat didn’t start", "Another program uses its port, 6767. You can try again.", "again")


@linux
def test_a_version_that_is_back_but_does_not_open_says_so(pc):
    pc.put(lambda *a: None)
    pc.starts.extend([{"why": "x"}, {"why": "x"}, {}])
    pc.press.extend(["back", "again", "again"])
    assert lost.show("x", False) == 0 and pc.did == ["settle", "start", "start", "start"]
    assert pc.said[1:] == [("mentat 0.2.9 is back", "But it didn’t open. You can try again.", "again")] * 2


# ---------- the icon ----------

def test_the_icon_of_a_broken_mentat_shows_the_window(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "mentat.cli", None)
    monkeypatch.setattr(sys, "argv", ["mentat", "web", "--app"])
    shown = []
    monkeypatch.setattr(lost, "show", lambda *a: shown.append(a) or 1)
    assert start.main() == 1 and "ModuleNotFoundError" in shown[0][0] and shown[0][1] is False
    monkeypatch.setenv(start.TOLD, "1")
    capsys.readouterr()
    assert start.main() == 1 and len(shown) == 1 and start.TOLD not in start.os.environ  # its window is there already
    assert "ModuleNotFoundError" in json.loads(capsys.readouterr().out.splitlines()[-1].removeprefix(start.TOLD))["why"]
    monkeypatch.setattr(lost, "show", lambda *a: (_ for _ in ()).throw(RuntimeError("no browser opened")))
    with pytest.raises(ModuleNotFoundError):  # as before: the reason stays readable in a terminal
        start.main()


def test_a_page_that_opened_is_no_failure_and_other_ends_stay_as_they_are(monkeypatch):
    from mentat import cli
    monkeypatch.setattr(sys, "argv", ["mentat", "web", "--app"])
    monkeypatch.setattr(lost, "show", lambda *a: pytest.fail("no window"))

    def ends(code, *do):
        def run():
            for f in do:
                f()
            if isinstance(code, BaseException):
                raise code
            return code
        monkeypatch.setattr(cli, "main", run)
    ends(1)  # such as no screen
    assert start.main() == 1
    ends(0, start.opened)
    assert start.main() == 0
    ends(KeyError("later"), start.opened)
    with pytest.raises(KeyError):
        start.main()
    ends(SystemExit(2))
    with pytest.raises(SystemExit):
        start.main()


BROWSER = """#!{python}
import pathlib, sys, urllib.request
at = next(a for a in sys.argv if a.startswith("--app=")).removeprefix("--app=")
urllib.request.urlopen(at.partition("#")[0]).read()
pathlib.Path(r"{file}").write_text(at)
"""


@pytest.mark.skipif(not UV or not sys.platform.startswith("linux"), reason="needs uv")
@pytest.mark.parametrize("broken", ["cli", "starter", "web"])
def test_the_real_way_back_from_the_icon(tmp_path, broken):
    source, home, folder = Path(start.__file__).parent, tmp_path / "home", tmp_path / "home/.cache/mentat/release"
    folder.mkdir(parents=True)
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/chromium").write_text(BROWSER.format(python=sys.executable, file=tmp_path / "address"))
    (tmp_path / "bin/chromium").chmod(0o755)
    notes = "import pathlib\n" + SAYS.format(v="0.2.2000") + f"    with open({str(tmp_path / 'ran')!r}, 'a') as f: f.write(' '.join(sys.argv[1:]) + '\\n')\n"
    build(folder, "0.2.2000", {"mentat/__init__.py": "", "mentat/start.py": notes})
    own = {f"mentat/{f.relative_to(source)}": f.read_text(encoding="utf-8") for f in source.rglob("*") if f.suffix in (".py", ".json", ".svg") and "guard" not in f.parts}
    new = build(tmp_path, "0.2.2001", {**own, "mentat/__init__.py": "__version__ = '0.2.2001'\n", f"mentat/{broken}.py": "raise ValueError('broken')\n"})
    env = {"HOME": str(home), "PATH": f"{tmp_path}/bin:{home}/.local/bin:{Path(UV).parent}:/usr/bin:/bin", "UV_TOOL_DIR": f"{home}/tools", "UV_TOOL_BIN_DIR": f"{home}/.local/bin",
           "UV_PYTHON": sys.executable, "UV_PYTHON_DOWNLOADS": "never", "UV_OFFLINE": "1", "DISPLAY": ":no", "PYTHONPATH": sysconfig.get_path("purelib")}
    assert (did := subprocess.run([UV, "tool", "install", str(new)], env=env, capture_output=True, text=True)).returncode == 0, did.stderr
    sha256 = release.hashlib.sha256((folder / "mentat-0.2.2000-py3-none-any.whl").read_bytes()).hexdigest()
    (folder / "before.json").write_text(json.dumps({"now": "0.2.2001", "back": "0.2.2000", "sha256": sha256}))
    mentat = subprocess.Popen([home / ".local/bin/mentat", "web", "--app"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=tmp_path)
    try:
        end = time.monotonic() + 30
        while not (tmp_path / "address").exists() or not (tmp_path / "address").read_text():
            assert time.monotonic() < end and mentat.poll() is None, mentat.communicate(timeout=5)[0]
            time.sleep(0.05)
        site, code = (tmp_path / "address").read_text().split("#")
        at = site.split("/")[2]
        key = ask(at, "POST", "/key", {"code": code})[1]["key"]
        state = ask(at, "POST", "/state", {"n": 0}, key)[1]
        assert state["title"] == "mentat 0.2.2001 didn’t start" and state["buttons"] == ["back", "again"]
        seen = []

        def watch():
            n = state["n"]
            while not seen or seen[-1]["title"] != "mentat 0.2.2000 is back":
                seen.append(ask(at, "POST", "/state", {"n": n}, key)[1])
                n = seen[-1]["n"]
        t = threading.Thread(target=watch, daemon=True)
        t.start()
        assert ask(at, "POST", "/press", {"button": "back", "n": state["n"]}, key)[0] == 204
        out = mentat.communicate(timeout=60)[0]
        t.join(5)
        assert mentat.returncode == 0 and seen[-1]["title"] == "mentat 0.2.2000 is back", (out, seen)
        assert (tmp_path / "ran").read_text().splitlines()[-2:] == ["update --ext-only", "web --app"], out
        assert json.loads((folder / "before.json").read_text()) == {"left": "0.2.2001"}
    finally:
        mentat.kill()
