"""Whether a newer release is out (updates.py). GitHub is made up: conftest.py stops a test that asks the real one."""

import hashlib
import io
import json
import sys
import time

import pytest

from mentat import agent, banner, cli, offline, release, settings, updates, windows


@pytest.fixture
def asked(monkeypatch, tmp_path):
    """A mentat 1.0 from a release, and 1.1 on GitHub. The list has every address that was asked."""
    urls = []
    monkeypatch.setenv("MENTAT_CACHE_DIR", str(tmp_path))
    monkeypatch.delenv("MENTAT_SETTINGS", raising=False)
    monkeypatch.setattr(updates, "__version__", "1.0")
    monkeypatch.setattr(windows, "own_source", lambda: f"{release.RELEASES}/download/v1.0/mentat-1.0-py3-none-any.whl")
    monkeypatch.setattr(offline, "is_on", lambda: False)
    monkeypatch.setattr(release, "_get", lambda url, most: urls.append(url) or f"{'a' * 64}  mentat-1.1-py3-none-any.whl\n".encode())
    return urls


def test_it_asks_only_for_the_list_of_the_newest_release_and_once_in_6_hours(asked, monkeypatch):
    assert updates.out() == ""
    updates.look()
    updates.look()
    assert asked == [f"{release.RELEASES}/latest/download/SHA256SUMS"] and updates.out() == "1.1"
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + updates.EVERY + 1)
    updates.look()
    assert len(asked) == 2
    monkeypatch.setattr(time, "time", lambda: now - 99)  # the clock was wrong before: it doesn't wait for years
    updates.look()
    assert len(asked) == 3


def test_a_try_that_failed_counts_and_keeps_the_last_answer(asked, monkeypatch):
    updates.look()
    data = json.loads(updates._file().read_text())
    updates._file().write_text(json.dumps({**data, "at": 0}))

    def fails(url, most):
        asked.append(url)
        raise RuntimeError("no internet")
    monkeypatch.setattr(release, "_get", fails)
    updates.look()
    updates.look()
    assert len(asked) == 2 and updates.out() == "1.1"


@pytest.mark.parametrize("off", ["offline", "setting", "checkout", "main"])
def test_it_never_asks_and_says_nothing_when(asked, monkeypatch, off):
    updates._note("1.1")
    assert updates.out() == "1.1"
    if off == "offline":
        monkeypatch.setattr(offline, "is_on", lambda: True)
    elif off == "setting":
        settings.save({"updateCheck": False})
    else:
        monkeypatch.setattr(windows, "own_source", lambda: None if off == "checkout" else "git+https://github.com/mentat-hq/mentat@abc")
    assert updates.out() == ""
    updates._file().unlink()
    updates.look()
    assert asked == [] and not updates._file().exists()


def test_only_a_release_has_notes_and_not_offline(asked, monkeypatch):
    assert updates.notes() == f"{release.NOTES}/1.0/"
    monkeypatch.setattr(offline, "is_on", lambda: True)
    assert updates.notes() == ""
    monkeypatch.setattr(offline, "is_on", lambda: False)
    monkeypatch.setattr(windows, "own_source", lambda: None)
    assert updates.notes() == ""


def test_what_is_new_in_this_one_comes_with_it_and_works_offline(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(updates, "__file__", str(tmp_path / "updates.py"))
    monkeypatch.setattr(offline, "is_on", lambda: True)
    file, note = tmp_path / "news.json", {"topic": "a", "kind": "new", "title": "Tabs", "text": "Several files.", "points": ["Alt+1 is the first."]}
    for raw in (None, "", "[1]", "7", '{"notes": []}', '{"notes": [1]}', "{}"):  # no release, or a build that went wrong
        if raw is not None:
            file.write_text(raw)
        assert updates.news() is None
    assert cli.main(["update", "--notes"]) == 1 and "only a mentat that came from a release" in capsys.readouterr().out
    news = {"date": "2026-12-29", "security": True, "notes": [note, {**note, "topic": "b", "kind": "fixed", "title": "Typed text stays", "text": "", "points": []}]}
    file.write_text(json.dumps(news))
    assert updates.news() == {**news, "about": "", "older": []} and cli.main(["update", "--notes"]) == 0
    assert capsys.readouterr().out == (f"What's new in mentat {cli.__version__}, 2026-12-29\nThis release has security fixes.\n\nNew\n  - Tabs\n    Several files.\n    Alt+1 is the first.\n"
                                       "\nBetter and fixed\n  - Typed text stays\n")


def test_older_versions_and_all_that_is_new_since_the_one_before(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(updates, "__file__", str(tmp_path / "updates.py"))
    monkeypatch.setattr(offline, "is_on", lambda: True)
    note = lambda topic, title, kind="new", text="": {"topic": topic, "kind": kind, "title": title, "text": text, "points": []}  # noqa: E731
    old = lambda v, *notes, about="", safer=False: {"version": v, "date": f"2026-12-{v[-2:]}", "security": safer, "notes": list(notes), "about": about}  # noqa: E731
    older = [old("0.2.20", note("a", "Tabs, first words"), note("b", "Find", text="Also in `git log`"), about="Tabs · Find"), old("0.2.19", about="Fixes only", safer=True), old("0.2.18", note("c", "Files"), about="Files"), old("0.2.11")]
    (tmp_path / "news.json").write_text(json.dumps({"date": "2026-12-29", "security": False, "notes": [note("a", "Tabs")], "about": "Tabs", "older": older}))
    news = updates.news()
    for had, since, titles, safer in (("0.2.18", "0.2.18", ["Tabs", "Find"], True), ("0.2.20", "", ["Tabs"], False), ("", "", ["Tabs"], False)):
        monkeypatch.setattr(release, "before", lambda version, had=had: (had, "") if had else None)
        got = updates.since(news)
        assert (got["since"], [n["title"] for n in got["notes"]], got["security"]) == (since, titles, safer)

    def said(*words):
        code = cli.main(["update", "--notes", *words])
        return code, capsys.readouterr().out
    assert said("all") == (0, f"2026-12-29  {cli.__version__:<10}  Tabs\n2026-12-20  0.2.20      Tabs · Find\n2026-12-19  0.2.19      Fixes only\n2026-12-18  0.2.18      Files\n2026-12-11  0.2.11\n")
    assert said("GIT", "log`") == (0, "2026-12-20  0.2.20      Also in `git log`\n")
    assert said("0.2.18") == (0, "What's new in mentat 0.2.18, 2026-12-18\n\nNew\n  - Files\n")
    assert "from before mentat kept notes" in said("0.2.11")[1]
    code, out = said("nowhere")
    assert code == 1 and "no version says 'nowhere'" in out
    monkeypatch.setattr(release, "before", lambda version: ("0.2.18", ""))
    assert said()[1].startswith(f"What's new in mentat {cli.__version__}, since 0.2.18\nThis release has security fixes.\n\nNew\n  - Tabs\n  - Find\n")


def _note(topic, kind="new", title="Tabs", **more):
    return {"topic": topic, "kind": kind, "top": False, "title": title, "text": "", "points": [], "where": "", "pull": 7, "film": 9, **more}


def _published(monkeypatch, news, sums=None):
    """GitHub has release 1.2 with this news.json. The list has every address that was asked."""
    data, asked = news if isinstance(news, bytes) else json.dumps(news).encode(), []
    files = {"SHA256SUMS": (f"{'a' * 64}  mentat-1.2-py3-none-any.whl\n{hashlib.sha256(data).hexdigest()}  news.json\n" if sums is None else sums).encode(), "news.json": data}
    monkeypatch.setattr(release, "_get", lambda url, most, wait=60: asked.append(url) or files[url.removeprefix(f"{release.RELEASES}/download/v1.2/")])
    return asked


def test_what_is_new_in_a_release_that_is_not_installed(asked, monkeypatch, capsys):
    old = lambda v, *notes: {"version": v, "date": "2026-12-28", "security": False, "about": "", "notes": list(notes)}  # noqa: E731
    urls = _published(monkeypatch, {"version": "", "date": "2026-12-30", "security": True, "about": "Tabs", "notes": [_note("a", points=["One"])],
                                    "older": [old("1.1", _note("b", "fixed", "Typed text stays")), old("1.0", _note("c")), old("0.9")]})
    got = updates.coming("1.2")
    assert urls == [f"{release.RELEASES}/download/v1.2/{name}" for name in ("SHA256SUMS", "news.json")]
    assert (got["version"], got["security"], [r["version"] for r in got["older"]]) == ("1.2", True, ["1.1"])
    assert got["notes"] == [{"topic": "a", "kind": "new", "title": "Tabs", "text": "", "where": "", "top": False, "points": ["One"]}]  # its film isn't here
    updates._note("1.2")
    monkeypatch.setattr(cli, "__version__", "1.0")
    assert cli.main(["update", "--notes", "1.2"]) == 0
    assert capsys.readouterr().out == ("What's new in mentat 1.2, since 1.0. It isn't installed yet: mentat update\nThis release has security fixes.\n\nNew\n  - Tabs\n    One\n"
                                       "\nBetter and fixed\n  - Typed text stays\n")


@pytest.mark.parametrize("news, sums", [({}, None), ([], None), (b"[" * 100_000, None), (b"\xff", None), ({"date": "x"}, ""), ({"date": "x"}, f"{'b' * 64}  news.json\n"),
                                        ({"date": "2026-12-30", "security": False, "notes": [_note("a", title="\x1b[2J")], "older": []}, None),
                                        ({"date": "2026-12-30", "security": False, "notes": [_note("a", title=7)], "older": []}, None)])
def test_words_that_are_not_the_published_ones_are_not_shown(asked, monkeypatch, news, sums):
    _published(monkeypatch, news, sums)
    with pytest.raises(RuntimeError, match="can't be shown here"):
        updates.coming("1.2")


def test_without_the_internet_or_a_yes_one_sentence_says_so(asked, monkeypatch, capsys):
    def fails(url, most, wait=60):
        raise RuntimeError("could not reach the releases on GitHub (timed out)")
    updates._note("1.2")
    monkeypatch.setattr(release, "_get", fails)
    assert cli.main(["update", "--notes", "1.2"]) == 1 and "can't reach GitHub now" in capsys.readouterr().out
    urls = _published(monkeypatch, {})
    monkeypatch.setattr(offline, "is_on", lambda: True)
    with pytest.raises(RuntimeError, match="offline mode is on"):
        updates.coming("1.2")
    assert not urls


def test_a_film_comes_with_mentat_and_only_for_a_note_that_has_one(tmp_path, monkeypatch):
    monkeypatch.setattr(updates, "__file__", str(tmp_path / "updates.py"))
    assert updates.film("a") is None
    note = lambda topic, **more: {"topic": topic, "kind": "new", "title": topic, "text": "", "points": [], **more}  # noqa: E731
    (tmp_path / "news.json").write_text(json.dumps({"date": "2026-12-29", "security": False, "notes": [note("a"), note("gone", film=9)],
                                                    "older": [{"version": "1", "security": False, "notes": [note("b", film=9)]}]}))
    (tmp_path / "page" / "films").mkdir(parents=True)
    for name in ("a", "b"):
        for end in ("mp4", "jpg"):
            (tmp_path / "page" / "films" / f"{name}.{end}").write_bytes(b"x")
    assert updates.film("b") == {"clip": "data:video/mp4;base64,eA==", "still": "data:image/jpeg;base64,eA=="}
    assert [updates.film(t) for t in ("a", "gone", "../films/b", 7, None, ["b"])] == [None] * 6


def test_the_release_that_was_gone_back_from_is_not_offered_again(asked):
    updates.look()
    release.left("1.1")
    assert updates.out() == ""
    updates._note("1.2")
    assert updates.out() == "1.2"


@pytest.mark.parametrize("said", ["", "[]", '{"at": 1}', '{"at": 1, "version": "1.1\\u001b[2J"}', '{"at": "x", "version": "9.1"}',
                                  '{"at": %s, "version": "9.1"}' % ("9" * 400), "[" * 100_000, '{"at": 1, "version": "%s"}' % ("1." * 3000 + "1")])
def test_a_broken_answer_is_none(asked, said):
    updates._file().parent.mkdir(parents=True, exist_ok=True)
    updates._file().write_text(said)
    assert updates.out() == ""


@pytest.mark.parametrize("version", ["9" * 5000, "1." * 3000 + "1"])
def test_a_release_with_an_absurd_version_is_none(asked, monkeypatch, version):
    monkeypatch.setattr(release, "newest", lambda: (version, "a" * 64))
    updates.look()
    assert updates.out() == "" and updates._file().exists()


def test_the_terminal_chats_banner_tells_it(tmp_path):
    shown = lambda newer, color=False: banner.banner("1.0", "m", "http://127.0.0.1:1", tmp_path, color=color, newer=newer)
    assert "is out" not in shown("")
    assert "mentat 1.1 is out · /quit, then: mentat update\n" in shown("1.1") + "\n"
    assert banner._c(banner.SPICE, "mentat update", True) in shown("1.1", True)


@pytest.mark.parametrize("newer, was", [("", ""), ("1.1", ""), ("", "0.9")])
def test_the_name_stays_in_its_row_while_mentat_starts(monkeypatch, tmp_path, newer, was):
    out = io.StringIO()
    out.isatty = lambda: True
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.delenv("NO_COLOR", raising=False)
    intro = banner.Intro("1.0", out, newer, was)
    row = lambda: next(i for i, line in enumerate(out.getvalue().rsplit("\r\n", 1)[-1].split("\n")) if "1.0" in line)
    intro._frame(banner.SIGIL)
    before = row()
    out.truncate(0), out.seek(0)
    intro.live = True
    intro.show("m", "http://127.0.0.1:1", tmp_path)
    intro._frame(banner.SIGIL, final=True)
    assert row() == before


@pytest.mark.parametrize("argv, tty", [([], True), ([], False), (["--json"], True)])
def test_only_a_chat_in_a_terminal_asks(monkeypatch, tmp_path, argv, tty):
    from mentat import cli, tui
    looked = []
    monkeypatch.setattr(updates, "look_soon", lambda: looked.append(1))
    monkeypatch.setattr(tui, "trust_check", lambda d: True)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setattr(cli.engine, "start", lambda: (_ for _ in ()).throw(OSError("stop here")))
    monkeypatch.setattr(agent, "json_repl", lambda a, orchestrator=None: 0)
    for f in (sys.stdin, sys.stdout):
        monkeypatch.setattr(f, "isatty", lambda: tty, raising=False)
    cli.cmd_agent(cli.build_parser().parse_args([cli.CHAT, "--model", "m", "--dir", str(tmp_path), *argv]))
    assert bool(looked) == (tty and not argv)


def test_the_first_terminal_chat_after_an_update_says_where_the_news_are_and_only_once(asked, monkeypatch, tmp_path):
    monkeypatch.setattr(release, "OLDEST", "0.1")
    monkeypatch.setattr(updates, "news", lambda: {"date": "2026-12-30", "security": False, "about": "", "older": [], "notes": [_note("a")]})
    assert updates.untold() == ""  # a first install
    release.replaced("0.9", "1.0")
    assert updates.untold() == updates.untold() == "0.9"
    line = "What's new since 0.9 · /news"
    shown = lambda **more: banner.banner("1.0", "m", "http://127.0.0.1:1", tmp_path, color=False, **more).split("\n")  # noqa: E731
    assert any(row.endswith(line) for row in shown(was="0.9", newer="1.1")) and len(shown()) == len(shown(was="0.9"))
    updates.told()
    assert updates.untold() == ""
    monkeypatch.setattr(updates, "__version__", "1.1")
    release.replaced("1.0", "1.1")
    assert updates.untold() == "1.0"  # the next update
    monkeypatch.setattr(updates, "news", lambda: None)
    assert updates.untold() == ""


@pytest.mark.parametrize("starts", [True, False])
def test_a_chat_that_did_not_start_has_not_told_it(asked, monkeypatch, tmp_path, starts):
    from mentat import tui
    monkeypatch.setattr(updates, "untold", lambda: "0.9")
    monkeypatch.setattr(updates, "look_soon", lambda: None)
    monkeypatch.setattr(tui, "trust_check", lambda d: True)
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setattr(cli.engine, "start", lambda: None if starts else (_ for _ in ()).throw(OSError("stop here")))
    monkeypatch.setattr(agent, "Agent", lambda **k: (_ for _ in ()).throw(KeyError("far enough")))
    for f in (sys.stdin, sys.stdout):
        monkeypatch.setattr(f, "isatty", lambda: True, raising=False)
    args = cli.build_parser().parse_args([cli.CHAT, "--model", "m", "--dir", str(tmp_path)])
    if starts:
        with pytest.raises(KeyError):
            cli.cmd_agent(args)
    else:
        cli.cmd_agent(args)
    assert (release.folder() / "told").exists() == starts
