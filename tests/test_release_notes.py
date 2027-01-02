"""The release notes: the files in notes/, and what scripts/release_notes.py makes of them."""
import dataclasses
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import release_notes as rn  # noqa: E402

FILES = [p for p in sorted((ROOT / "notes").glob("*")) if p.name != "README.md"]
LIST = "## What's Changed\n" + "\n".join(f"* {t} by @x in https://github.com/mentat-hq/mentat/pull/{n}" for t, n in
                                         [("Dark cards", 1), ("CI: faster", 2), ("A refactor", 3), ("Links", 4), ("Half done", 5)]) + "\n"


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_every_note_can_be_released(path):
    assert rn.is_note(f"notes/{path.name}"), "a note is notes/<topic>.md"
    try:
        rn.parse(path.read_text(encoding="utf-8"))
    except ValueError as e:
        pytest.fail(f"{path.name}: {e} (notes/README.md)")


@pytest.mark.parametrize("raw, why", [
    ("kind: other\n\nA title", "kind is one of"), ("A title", "isn't one of the lines"), ("kind: new\nkind: new\n\nA title", "at most once"),
    ("kind: new\n\nA title.", "no full stop"), ("kind: new\n\n" + "a" * 91, "90 characters"), ("kind: new", "a title"),
    ("kind: new\n\nA\nb\nc", "a title"), ("kind: new\n\nA\n- b\nc", "a title"), ("kind: new\n\nA\n- b\n- b\n- b\n- b", "3 bullets"),
    ("kind: new\n\nA\n" + "b" * 221, "over 220"), ("kind: new\n\nA <img>", "no HTML"), ("kind: new\nwhere: nowhere\n\nA", "no id"), ("kind: new\nspot: nowhere\n\nA", "SPOTS"),
    ("kind: new\ntop: maybe\n\nA", "yes or no"), ("kind: new\ncovers: 1,2\n\nA", "numbers"), ("kind: security\n\nThe hole was here", "no text"),
])
def test_a_broken_note_says_why(raw, why):
    with pytest.raises(ValueError, match=why):
        rn.parse(raw)


@pytest.mark.parametrize("files, labels, needed", [
    (["src/mentat/cli.py"], set(), True), (["ui/src/app/a.ts", "tests/a.py"], set(), True), (["install.sh"], set(), True),
    (["src/mentat/cli.py", "notes/a.md"], set(), False), (["src/mentat/cli.py", "notes/README.md"], set(), True),
    (["src/mentat/cli.py"], {"no-note"}, False), (["docs/a.md", "scripts/a.py", "tests/a.py"], set(), False),
])
def test_what_needs_a_note(files, labels, needed):
    assert rn.needs(files, labels) is needed


def test_the_text_of_a_release():
    notes = [rn.parse(x) for x in ("kind: new\ntop: yes\n\nBig\nWords.\n- point", "kind: fixed\n\nTyped text stays\nAlways.\n- even here",
                                   "kind: new\nready: no\ncovers: 5\n\nSecret plan", "kind: security")]
    pulls = {1: ["src/mentat/a.py"], 2: ["scripts/a.py"], 3: ["src/mentat/b.py"], 4: ["src/mentat/c.py", "notes/links.md"], 5: ["src/mentat/d.py"]}
    got = rn.text(notes, pulls, LIST, {3})
    assert got == (f"{rn.SAFER}\n\n### Big\nWords.\n\n- point\n\n### Fixed\n- **Typed text stays.** Always.\n  - even here\n\n"
                   f"### Also changed\n- Dark cards (#1)\n\n<details><summary>All 5 changes</summary>\n\n{LIST.strip()}\n\n</details>\n")
    assert "(#1)" in rn.text([], {}, LIST, set())  # a pull request that git doesn't name is not left out
    assert rn.text([], pulls, LIST, set()).startswith("### Changed\n- Dark cards (#1)\n- A refactor (#3)\n- Half done (#5)\n\n<details>")


def test_a_new_feature_has_a_place_that_the_page_knows():
    """What's new inside mentat opens it: ui/src/app/places.ts."""
    raw = (ROOT / "ui/src/app/places.ts").read_text(encoding="utf-8")
    places, spots = rn.controls()
    known = places | set(re.findall(r'"([a-z0-9-]+)":', raw.split("export const NOWHERE")[1].split("\n")[0]))
    assert {"projects", "terminal", "chart"} <= known <= rn.places().keys() and {"terminal-find", "drop-area"} <= spots
    notes = {p.stem: rn.parse(p.read_text(encoding="utf-8")) for p in FILES}
    assert [t for t, n in notes.items() if n.kind == "new" and not n.where] == [], "a new feature needs `where:` (notes/README.md)"
    assert {n.where for n in notes.values() if n.where} <= known, "places.ts says how to open it, or that it has no place"


def test_the_screen_check_shows_every_spot():
    recipe = (ROOT / "scripts/uicheck/recipes/whats-new-spots.json").read_text(encoding="utf-8")
    assert set(re.findall(r'\\"spot\\": \\"([a-z0-9-]+)\\"', recipe)) == rn.controls()[1]


def test_two_notes_of_a_release_never_show_the_same_control():
    def note(topic, head):
        return dataclasses.replace(rn.parse(f"kind: new\n{head}\n\nA"), topic=topic)
    find, push = note("find", "where: terminal\nspot: terminal-find"), note("push", "where: terminal\nspot: terminal-push")
    assert rn.doubles([find, push, note("a", "where: terminal"), note("b", "where: terminal"), note("c", "where: projects")]) == {}  # an area has no button
    assert rn.doubles([find, push, note("again", "where: terminal\nspot: terminal-find")]) == {"spot: terminal-find": ["again", "find"]}
    assert rn.doubles([note("a", "where: projects"), note("b", "where: projects"), note("c", "where: projects\nready: no")]) == {"where: projects": ["a", "b"]}


def test_all_words_for_the_page():
    notes = [rn.parse(x) for x in ("kind: new\ntop: yes\nwhere: terminal\n\nBig\nWords.\n- point", "kind: new\nready: no\n\nSecret", "kind: security")]
    assert rn.row("1.2", "2026-12-29", notes) == {"version": "1.2", "date": "2026-12-29", "security": True, "notes": [
        {"topic": "", "kind": "new", "top": True, "title": "Big", "text": "Words.", "points": ["point"], "where": "terminal", "spot": "", "pull": 0}]}


def test_the_short_text_for_the_terminal():
    notes = [rn.parse(x) for x in ("kind: fixed\n\nStays", "kind: better\n\nFaster\nMuch.", "kind: new\ntop: yes\n\nBig", "kind: new\nready: no\n\nSecret", "kind: security")]
    assert rn.short(notes) == f"{rn.SAFER}\nWhat's new:\n  - Big\n  - Faster\nFixed:\n  - Stays\n"
    assert rn.short([]) == ""
    many = rn.short([rn.parse(f"kind: new\n\nThing {i}") for i in range(rn.ROWS + 2)])
    assert many.count("Thing") == rn.ROWS and many.endswith("  - and 2 more\n")
    with pytest.raises(ValueError, match="can't be seen"):
        rn.parse("kind: new\n\nTabs \x1b[2J here")


def test_only_the_three_newest_are_highlights():
    got = rn.text([rn.parse(f"kind: new\ntop: yes\n\nThing {i}") for i in range(4)], {}, LIST, set())
    assert got.count("### Thing") == 3 and "### New\n- **Thing 3.**" in got


def test_what_is_new_since_a_release(tmp_path):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@local", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=", *args], cwd=tmp_path, check=True, capture_output=True)

    def commit(subject, **files):
        for name, words in files.items():
            (tmp_path / "notes" / f"{name}.md").write_text(f"kind: new\n\n{words}\n")
        git("add", "-A")
        git("commit", "-qm", subject)
    (tmp_path / "notes").mkdir()
    git("init", "-q")
    commit("Old (#1)", old="Old", grows="Half")
    git("tag", "v1")
    commit("Grows (#2)", grows="Whole", gone="Gone")
    commit("Newest (#3)", newest="Newest")
    (tmp_path / "notes" / "gone.md").unlink()
    commit("Not after all (#4)", old="Old\n")  # the same words are no news
    notes, pulls = rn.since("v1", tmp_path)
    assert [n.title for n in notes] == ["Newest", "Whole"] and sorted(n.topic for n in rn.fresh("v1", tmp_path)) == ["grows", "newest"]
    assert {n: sorted(f) for n, f in pulls.items()} == {2: ["notes/gone.md", "notes/grows.md"], 3: ["notes/newest.md"], 4: ["notes/gone.md", "notes/old.md"]}


def test_a_note_is_started_once(tmp_path, monkeypatch):
    monkeypatch.setattr(rn, "ROOT", tmp_path)
    (tmp_path / "notes").mkdir()
    path = rn.start("typed-text", "Typed text stays.")
    assert rn.parse(path.read_text()) == rn.Note("fixed", "Typed text stays")
    for topic in ("typed-text", "Two Words", "../out"):
        with pytest.raises(ValueError):
            rn.start(topic, "A title")


def test_details_never_lead_to_a_security_fix(tmp_path):
    def commit(subject, **notes):
        for name, raw in notes.items():
            (tmp_path / "notes" / f"{name}.md").write_text(raw, encoding="utf-8")
        for cmd in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", "commit", "-qm", subject]):
            subprocess.run(["git", *cmd], cwd=tmp_path, check=True)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "notes").mkdir()
    (tmp_path / "install.sh").write_text("0", encoding="utf-8")
    commit("start", README="how")
    subprocess.run(["git", "tag", "v1"], cwd=tmp_path, check=True)
    (tmp_path / "install.sh").write_text("1", encoding="utf-8")
    commit("Both (#9)", hole="kind: security\ncovers: 7", beside="kind: fixed\n\nBeside it", some="kind: fixed\ncovers: 7 8\n\nSome", only="kind: fixed\ncovers: 7\n\nOnly")
    assert {n.topic: n.pull for n in rn.since("v1", tmp_path)[0] if n.kind != "security"} == {"beside": 0, "some": 8, "only": 0}


def test_a_release_carries_what_the_ones_before_said(tmp_path, monkeypatch, capsys):
    git = lambda *a: subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x", *a], cwd=tmp_path, check=True, capture_output=True)  # noqa: E731
    git("init", "-q")
    (tmp_path / "notes").mkdir()
    for n, (name, raw) in enumerate([("x.txt", "x"), ("a.md", "kind: new\ntop: yes\n\nYou can now find `text`"), ("safer.md", "kind: security"), ("bad.md", "kind: gone\n\nOld words"), ("b.md", "kind: fixed\n\nTyped text stays")]):
        (tmp_path / "notes" / name).write_text(raw + "\n")
        if name == "b.md":
            (tmp_path / "notes" / "bad.md").unlink()
        git("add", "-A")
        git("commit", "-qm", f"One (#{n + 1})")
        if n < 4:
            git("tag", f"v0.2.{n + 1}")
    raw = [{"tag_name": f"v0.2.{n}", "draft": n == 9, "prerelease": False, "published_at": f"2026-12-0{n}T10:00:00Z"} for n in (1, 2, 3, 4, 9)]
    (tmp_path / "notes" / "a.md").write_text("kind: new\nwhere: terminal\nspot: terminal-find\n\nAnything\n")
    got = rn.whole("v0.2.4", rn.published("\n".join(map(json.dumps, raw))), tmp_path)
    assert [n["topic"] for n in got["notes"]] == ["b"] and got["about"] == "Fixes only"
    assert [(r["version"], r["date"], [n["topic"] for n in r["notes"]], r["about"]) for r in got["older"]] == [
        ("0.2.4", "2026-12-04", [], ""), ("0.2.3", "2026-12-03", [], "Fixes only"), ("0.2.2", "2026-12-02", ["a"], "Find text"), ("0.2.1", "2026-12-01", [], "")]
    assert [(n["title"], n["where"], n["spot"]) for n in got["older"][2]["notes"]] == [("You can now find `text`", "terminal", "terminal-find")]  # its own words, and where that is today
    monkeypatch.setattr(rn, "whole", lambda tag, releases: {"older": releases})
    for bad in ('{"message": "Server Error"}', "<html>", "[]", "7"):
        (tmp_path / "raw").write_text(bad)
        assert rn.main(["whole", "v0.2.4", str(tmp_path / "raw")]) == 0
    out, err = capsys.readouterr()
    assert out == '{"older": []}\n' * 4 and err.count("lacks older versions") == 4
    assert "no words of 0.2.4" in err  # a note that nobody can read any more takes only its own version along


def mp4(seconds, long=False):
    times = bytes([1, 0, 0, 0]) + bytes(16) + (1000).to_bytes(4, "big") + (seconds * 1000).to_bytes(8, "big") if long else bytes(12) + (1000).to_bytes(4, "big") + (seconds * 1000).to_bytes(4, "big")
    return bytes(4) + b"ftypisom" + bytes(8) + b"mvhd" + times + bytes(40)


def test_only_films_that_are_what_they_should_be_come_with_mentat(tmp_path):
    films, clips, to, file = (tmp_path / n for n in ("films", "clips", "to", "news.json"))
    films.mkdir()
    clips.mkdir()
    note = lambda topic, top=True: {"topic": topic, "top": top}  # noqa: E731
    names = ["long", "big", "ok", "again", "late"]
    for name in (*names, "plain"):
        (films / f"{name}.mjs").touch()
        (clips / f"{name}.mp4").write_bytes(mp4(9))
        (clips / f"{name}.jpg").write_bytes(b"\xff\xd8\xff")
    news = {"notes": [note("words"), note("plain", False), note("ok")], "older": [{"notes": [note("ok"), note("again")]}, {"notes": [note("late"), note("long")]}]}
    assert rn.filmed(news, films) == ["ok", "again", "late"]
    file.write_text(json.dumps(news))
    (clips / "late.jpg").write_text("<html>")
    (clips / "again.mp4").write_bytes(mp4(8, long=True))
    assert rn.pack(file, clips, films, to) == ["ok", "again"]
    got = json.loads(file.read_text())
    assert [n.get("film") for r in (got, *got["older"]) for n in r["notes"]] == [None, None, 9, 9, 8, None, None]
    assert sorted(p.name for p in to.iterdir()) == ["again.jpg", "again.mp4", "ok.jpg", "ok.mp4"]
    for bad in (mp4(60), mp4(0), b"", b"mvhd", mp4(9)[:30], mp4(9) + bytes(rn.CLIP)):
        (clips / "ok.mp4").write_bytes(bad)
        assert rn.pack(file, clips, films, tmp_path / "none") == ["again"], bad[:40]
    assert rn.pack(file, tmp_path / "nowhere", films, tmp_path / "none2") == [] and not (tmp_path / "none2").exists()
