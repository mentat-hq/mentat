"""llama.cpp, downloads and the update in mentat's page (src/mentat/webengine.py)."""
import json
import os
import sys
from types import SimpleNamespace

import pytest

from mentat import cli, engine, release, settings, updates, webengine
from test_webhost import answer, host, until  # noqa: F401  (host is a fixture)

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="mentat's page runs on Linux and WSL")
MODELS = [{"name": "gemma4:12b", "bytes": 7.6e9, "loaded": True}, {"name": "qwen3.5:4b", "bytes": 2.8e9, "loaded": False}]
# In place of mentat: says what WORDS has for its arguments. "wait" waits for Ctrl+C.
MENTAT = """#!{python}
import json, os, signal, sys
with open(os.environ["HOME"] + "/calls", "a") as f: f.write(json.dumps([sys.argv[1:], os.getcwd(), os.environ.get("MENTAT_MODEL_ENSURE")]) + "\\n")
say, code = json.load(open(os.environ["HOME"] + "/say"))
print(say.replace("wait", ""), end="", flush=True)
if "wait" in say:
    try: signal.pause()
    except KeyboardInterrupt: sys.exit(1)
sys.exit(code)
"""


@pytest.fixture(autouse=True)
def mentat(tmp_path, monkeypatch):
    """`mentat(says, code)`: what the next program of mentat's says. `mentat.calls()`: how it was called."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    (home / "mentat").write_text(MENTAT.replace("{python}", sys.executable))
    (home / "mentat").chmod(0o755)
    monkeypatch.setattr(webengine, "sys", SimpleNamespace(executable=str(home / "mentat")))
    monkeypatch.setattr(engine, "models", lambda: MODELS)
    monkeypatch.setattr(engine, "unused", lambda: [])

    def says(text, code=0):
        (home / "say").write_text(json.dumps([text, code]))
    says.calls = lambda: [json.loads(x) for x in (home / "calls").read_text().splitlines()] if (home / "calls").exists() else []
    return says


def notices(host, name):  # noqa: F811
    return [m for m in host.page if m.get("type") == "notice" and m["notice"] == name]


def ended(host, name):  # noqa: F811
    until(lambda: notices(host, name) and "percent" not in notices(host, name)[-1])
    return notices(host, name)[-1]


def test_the_models_and_the_engine(host, monkeypatch):  # noqa: F811
    asked = []
    for name in ("start", "stop", "unload", "remove"):
        monkeypatch.setattr(engine, name, lambda *a, n=name: asked.append((n, *a)) or f"{n}ed gemma4:12b")
    assert answer(host, "engine_models", {"type": "engine_models", "id": "p1"}) == {
        "type": "engine_models", "id": "p1", "models": [{"name": "gemma4:12b", "size": "7.6 GB"}, {"name": "qwen3.5:4b", "size": "2.8 GB"}]}
    assert "GPU is free" in answer(host, "notice", {"type": "engine", "act": "unload"})["text"]
    answer(host, "notice", {"type": "engine", "act": "start"})
    answer(host, "engine_models", {"type": "engine", "act": "remove", "name": "qwen3.5:4b"})
    for act, name in (("remove", "../../x"), ("remove", None), ("uninstall", ""), ("get", "--help"), (["x"], "")):
        host.on_message({"type": "engine", "act": act, "name": name})
    answer(host, "engine_models", {"type": "engine_models"})
    assert asked == [("unload",), ("start",), ("remove", "qwen3.5:4b")]


def test_a_dropped_model_is_said_and_its_files_can_go(host, monkeypatch):  # noqa: F811
    monkeypatch.delenv("MENTAT_LLAMACPP_API", raising=False)
    monkeypatch.setattr(engine, "unused", lambda: [{"name": "ornith:9b", "bytes": 5.6e9}])
    monkeypatch.setattr(settings, "left_model", lambda: "mentat no longer has ornith:9b")
    gone = []
    monkeypatch.setattr(engine, "remove", lambda name: gone.append(name) or f"removed {name}")
    host.engine.look_after()
    left = notices(host, "model left")[-1]
    assert left["text"] == "mentat no longer has ornith:9b" and left["level"] == "warn"  # it stays until closed
    assert answer(host, "engine_models", {"type": "engine_models"})["models"][-1] == {"name": "ornith:9b", "size": "5.6 GB"}
    answer(host, "engine_models", {"type": "engine", "act": "remove", "name": "ornith:9b"})
    assert gone == ["ornith:9b"]


def test_an_engine_that_refuses_says_why(host, monkeypatch):  # noqa: F811
    monkeypatch.setattr(engine, "unload", lambda: (_ for _ in ()).throw(RuntimeError("The GPU is in use")))
    got = answer(host, "notice", {"type": "engine", "act": "unload"})
    assert got["level"] == "error" and "The GPU is in use" in got["text"]


def test_a_download_shows_how_far_it_is_and_the_agent_starts_with_it(host, mentat):  # noqa: F811
    mentat("  mmproj.gguf\n\r  0.1 / 0.2 GB (45%)")
    before = host.proc
    host.on_message({"type": "engine", "act": "get", "name": "qwen3.5:4b"})
    assert ended(host, "model qwen3.5:4b")["text"] == "Downloaded qwen3.5:4b."
    first, second = notices(host, "model qwen3.5:4b")[:2]
    assert first["percent"] is None and first["stop"] and second["percent"] == 45
    until(lambda: host.proc and host.proc is not before)
    assert mentat.calls() == [[["-P", "-m", "mentat", "use", "qwen3.5:4b"], os.environ["HOME"], "off"]]


def test_a_download_can_be_stopped(host, mentat):  # noqa: F811
    mentat("(5%)wait")
    host.on_message({"type": "engine", "act": "get", "name": "qwen3.5:4b"})
    until(lambda: any(m.get("percent") == 5 for m in notices(host, "model qwen3.5:4b")))
    host.engine.handle({"type": "engine", "act": "get", "name": "qwen3.5:4b"})  # one is enough. Not as a message: those run side by side, so it could come after the stop
    host.on_message({"type": "notice_stop", "notice": ["x"]})
    host.on_message({"type": "notice_stop", "notice": "model qwen3.5:4b"})
    assert "Stopped" in ended(host, "model qwen3.5:4b")["text"] and len(mentat.calls()) == 1


@pytest.mark.parametrize("says, code, level, text", [
    ("  [ok] mentat is already up to date.\n", 0, "info", "mentat is up to date."), ("  [ok] mentat 9 is installed\n", 0, "info", "mentat is updated."),
    ("\x1b[31m  [fail] uv not found\x1b[0m\n", 1, "error", "uv not found")])
def test_an_update_ends_with_one_line(host, mentat, says, code, level, text):  # noqa: F811
    mentat(says, code)
    host.on_message({"type": "update"})
    got = ended(host, "update")
    assert got["level"] == level and text in got["text"] and "\x1b" not in got["text"] and "[fail]" not in got["text"]
    assert mentat.calls() == [[["-P", "-m", "mentat", "update"], os.environ["HOME"], "off"]]


def test_an_update_without_a_newer_python_says_so(host, mentat):  # noqa: F811
    mentat(f"  [warn] uv could not look for a newer Python 3.14, {release.KEPT}: no internet\n  [ok] mentat 9 is installed\n", 0)
    host.on_message({"type": "update"})
    assert "mentat is updated." in ended(host, "update")["text"]
    got = until(lambda: notices(host, "python"))[-1]
    assert got["level"] == "warn" and got["text"].startswith("uv could not") and got["text"].endswith("no internet")


def test_an_update_cannot_be_cut_in_half(host, mentat):  # noqa: F811
    mentat("wait")
    host.on_message({"type": "update"})
    part = next(p for p in host.parts if isinstance(p, webengine.Engine))
    proc = until(lambda: part.work.get("update"))
    part.stop("update")
    assert proc.poll() is None and not part.stopped
    webengine._end(proc)
    ended(host, "update")


@pytest.fixture
def out(monkeypatch):
    """The newest release, as far as mentat knows. updates.py has its own tests."""
    it = SimpleNamespace(version="9.1", looked=0)
    monkeypatch.setattr(updates, "out", lambda: it.version)
    monkeypatch.setattr(updates, "look", lambda: setattr(it, "looked", it.looked + 1))
    return it


def test_a_newer_release_is_offered_until_its_notice_is_closed(host, out):  # noqa: F811
    host.engine.look()
    got = notices(host, "newer")[-1]
    assert out.looked == 1 and got["text"] == "mentat 9.1 is out" and got["out"] == "9.1"
    before = len(notices(host, "newer"))
    host.on_message({"type": "webview_ready"})  # a page that opens later gets it too
    until(lambda: len(notices(host, "newer")) > before)
    assert notices(host, "newer")[-1]["out"]
    host.on_message({"type": "update_later"})
    until(lambda: notices(host, "newer")[-1].get("gone"))
    before = len(notices(host, "newer"))
    host.engine.newer()
    assert len(notices(host, "newer")) == before
    out.version = "9.2"
    host.engine.newer()
    assert notices(host, "newer")[-1]["text"] == "mentat 9.2 is out"
    out.version = ""  # offline, or the setting is off
    host.engine.newer()
    assert notices(host, "newer")[-1]["gone"]


NEWS = {"date": "2026-12-29", "security": False, "about": "A · B", "notes": [{"topic": "a", "kind": "new"}, {"topic": "b", "kind": "new"}, {"topic": "c", "kind": "fixed"}],
        "older": [{"version": "0.8", "date": "2026-12-01", "security": False, "about": "D", "notes": [{"topic": "d", "kind": "new"}]}]}


def test_after_an_update_the_page_says_so_until_that_was_closed_and_its_sign_stays_lit(host, monkeypatch):  # noqa: F811
    monkeypatch.setattr(updates, "news", lambda: NEWS)
    host.engine.now()
    assert not notices(host, "now")  # not after a first install or a step back
    monkeypatch.setattr(release, "before", lambda version: ("0.9", ""))
    monkeypatch.setattr(updates, "news", lambda: None)  # no notes in this one
    host.engine.now()
    assert not notices(host, "now")
    monkeypatch.setattr(updates, "news", lambda: NEWS)
    host.on_message({"type": "webview_ready"})
    until(lambda: notices(host, "now"))
    assert notices(host, "now")[-1]["text"] == f"2 new in mentat {webengine.__version__}" and notices(host, "now")[-1]["news"] is True
    assert notices(host, "now")[-1]["tried"] is False
    host.on_message({"type": "update_seen"})
    until(lambda: notices(host, "now")[-1].get("tried"))  # unread, so the sign is lit
    host.engine.now()
    assert notices(host, "now")[-1]["tried"] is True
    monkeypatch.setattr(webengine, "__version__", "99.9")  # the next update
    host.engine.now()
    assert notices(host, "now")[-1]["text"] == "2 new in mentat 99.9"


def test_what_is_new_opens_on_the_page_and_its_sign_is_lit_as_the_way_back(host, monkeypatch):  # noqa: F811
    monkeypatch.setattr(updates, "news", lambda: NEWS)
    monkeypatch.setattr(updates, "notes", lambda: "https://x/v1")
    monkeypatch.setattr(release, "before", lambda version: ("0.9", ""))
    host.engine.now()
    got = answer(host, "news", {"type": "news", "id": "p1"})
    own = {k: v for k, v in NEWS.items() if k != "older"} | {"version": webengine.__version__}
    assert got == {"type": "news", "id": "p1", **own, "since": "", "versions": [own, *NEWS["older"]], "page": "https://x/v1", "opened": []}
    host.engine.now()
    assert notices(host, "now")[-1].get("gone")  # it was read
    shown = len(notices(host, "now"))
    host.on_message({"type": "news", "used": "a"})  # shown, and What's new came back by itself
    until(lambda: host.state.names(webengine.OPENED) == ["a"])
    assert len(notices(host, "now")) == shown
    for topic in ("b", "nowhere", 7, "d"):
        host.on_message({"type": "news", "used": topic, "stays": True})
    until(lambda: sorted(host.state.names(webengine.OPENED)) == ["a", "b", "d"])  # each message has a thread of its own
    until(lambda: sum(n.get("tried") is True for n in notices(host, "now")) == 2)  # the person went on with a feature, twice
    assert sorted(answer(host, "news", {"type": "news", "id": "p2"})["opened"]) == ["a", "b", "d"]
    until(lambda: notices(host, "now")[-1].get("gone"))
    monkeypatch.setattr(updates, "news", lambda: None)
    assert answer(host, "news", {"type": "news", "id": "p3"})["notes"] == []


def test_what_is_new_in_the_offered_release_comes_when_asked_for_and_only_once(host, out, monkeypatch):  # noqa: F811
    row = lambda version, *topics: {"version": version, "date": "2026-12-30", "security": False, "about": "", "notes": [{"topic": t, "kind": "new"} for t in topics]}  # noqa: E731
    asked = []
    monkeypatch.setattr(updates, "news", lambda: NEWS)
    monkeypatch.setattr(updates, "coming", lambda version: asked.append(version) or {**row(version, "x"), "older": [row("9.0", "y")]})
    monkeypatch.setattr(updates, "notes", lambda: "https://x/v1")
    assert "isn't offered" in answer(host, "news", {"type": "news", "id": "p0", "out": "9.1"})["why"] and not asked
    host.engine.look()
    assert not asked  # not before the person opens it
    for n in ("p1", "p2"):
        got = answer(host, "news", {"type": "news", "id": n, "out": "9.1"})
        assert (got["version"], got["later"], [x["topic"] for x in got["notes"]], got["page"]) == ("9.1", True, ["x", "y"], release.notes("9.1"))
        assert [(r["version"], r.get("later", False)) for r in got["versions"]] == [("9.1", True), ("9.0", True), (webengine.__version__, False), ("0.8", False)]
    assert asked == ["9.1"] and webengine.__version__ not in host.state.names(webengine.SEEN)

    def fails(version):
        raise RuntimeError("no internet")
    monkeypatch.setattr(updates, "coming", fails)
    out.version = "9.2"
    host.engine.look()
    got = answer(host, "news", {"type": "news", "id": "p3", "out": "9.2"})
    assert (got["why"], got["notes"], got["page"]) == ("no internet", [], release.notes("9.2"))
    with host.engine.asks:  # another box waits for GitHub already
        assert "still waiting" in answer(host, "news", {"type": "news", "id": "p4", "out": "9.2"})["why"]
    monkeypatch.setattr(updates, "notes", lambda: "")  # offline
    assert answer(host, "news", {"type": "news", "id": "p5", "out": "9.2"})["page"] == ""
    assert "isn't offered" in answer(host, "news", {"type": "news", "id": "p6", "out": "9.1"})["why"]


def test_the_page_gets_a_film_when_it_shows_it(host, monkeypatch):  # noqa: F811
    monkeypatch.setattr(updates, "film", lambda topic: {"clip": topic, "still": "s"} if topic == "a" else None)
    assert answer(host, "news", {"type": "news", "id": "p1", "film": "a"}) == {"type": "news", "id": "p1", "film": {"clip": "a", "still": "s"}}
    assert answer(host, "news", {"type": "news", "id": "p2", "film": "x"})["film"] is None
    assert not host.state.names(webengine.SEEN)


def test_a_note_about_ai_agents_opens_nothing_where_none_is_installed(host, monkeypatch):  # noqa: F811
    monkeypatch.delenv("MENTAT_SETTINGS")
    note = {"topic": "x", "kind": "better", "top": False, "title": "X", "text": "", "points": [], "where": "other-agents", "pull": 0}
    monkeypatch.setattr(updates, "news", lambda: {"version": "", "date": "", "security": False, "notes": [note], "older": []})
    where = lambda i: answer(host, "news", {"type": "news", "id": i})["notes"][0]["where"]  # noqa: E731
    monkeypatch.setattr("mentat.other_agents.installed", lambda name: name == "codex")
    assert where("p1") == "other-agents"
    monkeypatch.setattr("mentat.other_agents.installed", lambda name: False)
    assert where("p2") == "" and note["where"] == "other-agents"
    settings.save({"otherAgents": {"agy": "ask"}})  # chosen before: its row is there
    assert where("p3") == "other-agents"


def test_what_is_new_was_opened_so_the_next_start_says_nothing(host, monkeypatch):  # noqa: F811
    monkeypatch.setattr(updates, "news", lambda: NEWS)
    monkeypatch.setattr(release, "before", lambda version: ("0.9", ""))
    answer(host, "news", {"type": "news", "id": "p1"})
    again = webengine.Engine(host)
    again.now()
    assert notices(host, "now")[-1].get("gone")


@pytest.mark.parametrize("code, left", [(1, "mentat 9.1 is out"), (0, "")])
def test_the_offer_goes_while_it_updates_and_comes_back_if_that_fails(host, mentat, out, code, left):  # noqa: F811
    host.engine.newer()
    mentat("  [fail] no internet\n" if code else "  [ok] mentat 9.1 is installed\n", code)
    host.on_message({"type": "update"})
    ended(host, "update")
    until(lambda: "update" not in host.engine.work)
    until(lambda: notices(host, "newer")[-1]["text"] == left)
    assert any(m.get("gone") for m in notices(host, "newer"))


def test_an_update_that_a_terminal_did_already_ends_the_offer(host, mentat, out):  # noqa: F811
    host.engine.newer()
    mentat("  [ok] mentat is already up to date.\n", 0)
    host.on_message({"type": "update"})
    assert ended(host, "update")["text"] == "mentat is up to date."
    until(lambda: "update" not in host.engine.work)
    host.engine.newer()
    assert notices(host, "newer")[-1].get("gone") and host.engine.changed


def test_during_a_run_the_offer_stays(host, mentat, out):  # noqa: F811
    host.engine.newer()
    host.running = True
    host.on_message({"type": "update"})
    until(lambda: notices(host, "update"))
    host.running = False
    assert notices(host, "update")[-1]["text"] == "Stop the run first." and not notices(host, "newer")[-1].get("gone") and mentat.calls() == []


@pytest.mark.parametrize("says, code, text", [("  [ok] mentat 0.9 is installed\n", 0, "mentat 0.9 is back."), ("  [fail] no internet\n", 1, "mentat didn't go back to 0.9: no internet")])
def test_the_way_back(host, mentat, monkeypatch, says, code, text):  # noqa: F811
    mentat(says, code)
    monkeypatch.setattr(release, "before", lambda version: None)
    host.engine.handle({"type": "update_back"})
    assert not host.engine.work and mentat.calls() == []
    monkeypatch.setattr(release, "before", lambda version: ("0.9", ""))
    host.on_message({"type": "update_back"})
    got = ended(host, "update")
    assert got["text"].startswith(text) and mentat.calls() == [[["-P", "-m", "mentat", "update", "--back"], os.environ["HOME"], "off"]]
    assert host.engine.changed is (code == 0)


def test_a_missing_default_comes_by_itself_and_another_model_waits_for_a_yes(host, mentat, monkeypatch):  # noqa: F811
    mentat("Default model 1 of 1: qwen3.5:4b\n(100%)")
    monkeypatch.delenv("MENTAT_LLAMACPP_API")
    monkeypatch.setattr(cli, "ensure_defaults", lambda r, check_only, emit: emit({"missing": ["qwen3.5:4b"], "ask": ["gemma4:12b", "gema4"]}) or 0)
    host.settings_changed()
    assert ended(host, "models")["text"] == "Downloaded qwen3.5:4b."
    assert ended(host, "model gemma4:12b")["get"] == "gemma4:12b" and "doesn't know" in ended(host, "model gema4")["text"]
    until(lambda: host.up)
    answer(host, "engine_models", {"type": "engine_models"})
    assert [c[0][3:] for c in mentat.calls()] == [["models", "ensure"]]  # once, though the agent started again


def test_what_mentat_can_do_without_is_tried_and_reported_once(host, mentat, monkeypatch):  # noqa: F811
    mentat("  [warn] the newer llama.cpp couldn't be installed: no network\n", 1)
    monkeypatch.delenv("MENTAT_LLAMACPP_API")
    monkeypatch.setattr(cli, "ensure_defaults", lambda r, check_only, emit: emit({"missing": ["llama.cpp b2"], "ask": []}) or 0)
    wait = [(False, False)]
    monkeypatch.setattr(cli, "can_wait", lambda missing: wait[0])
    host.engine.look_after()
    assert ended(host, "models")["text"] == "llama.cpp b2 wasn't downloaded: the newer llama.cpp couldn't be installed: no network"
    until(lambda: not host.engine.work)
    wait[0] = (False, True)  # a day later
    host.engine.look_after()
    until(lambda: notices(host, "models")[-1].get("gone") and not host.engine.work)
    wait[0], tries = (True, True), len(mentat.calls())
    host.engine.look_after()
    assert not host.engine.work and len(mentat.calls()) == tries == 2


def test_a_model_without_its_vision_file_starts_and_a_long_reason_keeps_the_folder(host, mentat, monkeypatch):  # noqa: F811
    monkeypatch.delenv("MENTAT_LLAMACPP_API")
    monkeypatch.setattr(cli, "ensure_defaults", lambda r, check_only, emit: emit({"missing": ["gemma4:12b"], "ask": []}) or 0)
    monkeypatch.setattr(cli, "can_wait", lambda missing: (False, False))
    began = []
    monkeypatch.setattr(host, "start", lambda: began.append(1))
    monkeypatch.setattr(webengine.llm, "local_models", lambda: ["gemma4:12b"])
    mentat("  [warn] gemma4:12b works, but " + "x" * 300 + " Copy the folder /a/b from a computer that has it\n", 1)
    host.engine.look_after()
    got = ended(host, "models")
    assert got["level"] == "warn" and got["text"].startswith("gemma4:12b works") and got["text"].endswith("/a/b from a computer that has it")
    until(lambda: began)


def test_the_statistics_get_what_only_this_side_knows(host, monkeypatch, tmp_path):  # noqa: F811
    smi = tmp_path / "home" / "nvidia-smi"
    smi.write_text("#!/bin/sh\necho 'RTX 4080, 9000, 16376, 37'\necho 'Other, 1, 2, 3'\n")
    smi.chmod(0o755)
    monkeypatch.setenv("PATH", str(smi.parent), prepend=os.pathsep)
    with host.lock:
        host._from_agent({"type": "stats", "stats": {"model": "gemma4:12b"}})
        assert "stats" not in host.kinds()  # it isn't worked out under the lock
    until(lambda: "stats" in host.kinds())
    got = next(m for m in host.page if m["type"] == "stats")["stats"]
    assert got["vram"] == {"name": "RTX 4080", "used_mb": 9000, "total_mb": 16376, "util_pct": 37} and got["model"] == "gemma4:12b"
    assert got["loaded"] == [{"name": "gemma4:12b", "size": "7.6 GB", "until": ""}] and got["ext_version"] == webengine.__version__
