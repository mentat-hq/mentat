"""The release notes on the web: what scripts/release_page.py writes for GitHub Pages."""
import base64
import html
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import branch_cleanup  # noqa: E402
import release_page as rp  # noqa: E402

from mentat import release  # noqa: E402

RELEASES = [{"version": "0.2.30", "date": "2027-01-05"}, {"version": "0.2.20", "date": "2026-12-28"}, {"version": "0.2.10", "date": "2026-12-01"}]


@pytest.fixture
def repo(tmp_path):
    """Two releases with notes after one without."""
    root = tmp_path / "repo"
    root.mkdir()

    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args], cwd=root, check=True)

    def commit(subject, tag="", **files):
        for name, text in files.items():
            p = root / ("notes" if name != "code" else "src/mentat") / (f"{name}.md" if name != "code" else "a.py")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        git("add", "-A")
        git("commit", "-q", "-m", subject)
        if tag:
            git("tag", tag)

    git("init", "-q")
    commit("start", "v0.2.10", README="how")
    commit("The tree (#1)", code="1", tree='kind: new\ntop: yes\n\nYou can now "browse" & edit\nRun `mentat x` & look.\n- One point')
    commit("Hole (#2)", code="2", hole="kind: security")
    commit("Half done (#3)", code="3", half="kind: new\nready: no\n\nSecret plan")
    commit("Only words (#4)", "v0.2.20", words="kind: fixed\n\nTyped text stays")
    commit("Later (#5)", "v0.2.30", code="5", later="kind: fixed\n\nA later fix", tree="kind: fixed\n\nThe tree has other words")
    return root


def test_a_release_page(repo, tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    assert "2 notes, 0 clips" in rp.build("v0.2.20", RELEASES, site, repo)
    page = (site / "0.2.20/index.html").read_text(encoding="utf-8")
    assert "<h2>You can now &quot;browse&quot; &amp; edit</h2>" in page and "Run <code>mentat x</code> &amp; look." in page
    assert "December 28, 2026 · Includes security fixes" in page and "<li>One point</li>" in page
    assert re.findall(r"/pull/(\d+)", page) == ["1"], "the pull request that only wrote words has no details"
    assert "Hole" not in page and "later fix" not in page, "the notes are those of the tag"
    assert "Secret" not in "".join(p.read_text(encoding="utf-8") for p in site.rglob("*") if p.suffix in (".html", ".jsonl"))
    assert "<video" not in page and "<script" not in page
    assert (site / "0.2.20/inter.woff2").is_file(), "a page needs nothing outside its folder"


def test_a_page_is_written_once_and_the_list_grows(repo, tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    rp.build("v0.2.20", RELEASES[1:], site, repo)
    page = site / "0.2.20/index.html"
    page.write_text("as published", encoding="utf-8")
    first = (site / "notes.jsonl").read_text(encoding="utf-8")
    rp.build("v0.2.30", RELEASES, site, repo)
    assert "only the list is new" in rp.build("v0.2.20", RELEASES, site, repo)
    assert page.read_text(encoding="utf-8") == "as published"
    assert (site / "notes.jsonl").read_text(encoding="utf-8").startswith(first)
    rows = re.findall(r'<a id="v([\d.]+)" href="([^"]+)".*?<em>(.*?)</em>', (site / "index.html").read_text(encoding="utf-8"))
    lines = [json.loads(html.unescape(x)) for x in re.findall(r'data-lines="([^"]*)"', (site / "index.html").read_text(encoding="utf-8"))]
    assert lines[1] == ["Typed text stays", 'You can now "browse" & edit', "Run mentat x & look.", "One point"]
    assert rows == [("0.2.30", "0.2.30/", "Fixes only"), ("0.2.20", "0.2.20/", "&quot;browse&quot; &amp; edit"),
                    ("0.2.10", f"{rp.REPO}/releases/tag/v0.2.10", "")]


@pytest.mark.parametrize("made, want", [({"mp4": 1, "jpg": 1}, 1), ({"mp4": 1}, 0), ({"mp4": rp.CLIP + 1, "jpg": 1}, 0), ({}, 0)])
def test_a_page_goes_out_with_the_clips_that_came_out(repo, tmp_path, made, want):
    site, clips = tmp_path / "site", tmp_path / "clips"
    site.mkdir()
    clips.mkdir()
    for end, size in made.items():
        (clips / f"tree.{end}").write_bytes(b"x" * size)
        (clips / f"words.{end}").write_bytes(b"x")  # no highlight
    assert f"{want} clips" in rp.build("v0.2.20", RELEASES, site, repo, clips)
    assert ('src="tree.mp4"' in (site / "0.2.20/index.html").read_text(encoding="utf-8")) == (site / "0.2.20/tree.mp4").exists() == bool(want)
    assert not list(site.rglob("words.*"))


def test_a_page_that_is_out_is_written_anew_only_when_asked(repo, tmp_path):
    site, clips = tmp_path / "site", tmp_path / "clips"
    site.mkdir(), clips.mkdir()
    films = [clips / "tree.mp4", clips / "tree.jpg"]
    for text, again, want in (("old", False, "old"), ("new", False, "old"), ("new", True, "new")):
        for film in films:
            film.write_text(text)
        rp.build("v0.2.20", RELEASES, site, repo, clips, again)
        page = (site / "0.2.20/index.html").read_text(encoding="utf-8")
        assert [(site / "0.2.20" / f.name).read_text() for f in films] == [want] * 2
    (site / "0.2.20/index.html").write_text("an older layout")
    rp.build("v0.2.20", RELEASES, site, repo, clips)
    assert (site / "0.2.20/index.html").read_text() == "an older layout"
    log = (site / "notes.jsonl").read_text(encoding="utf-8")
    films[0].unlink()  # a film that failed leaves the one that is out
    assert "0 clips" in rp.build("v0.2.20", RELEASES, site, repo, clips, True)
    assert (site / "0.2.20/index.html").read_text(encoding="utf-8") == page and (site / "0.2.20/tree.mp4").read_text() == "new"
    assert (site / "notes.jsonl").read_text(encoding="utf-8") == log


FILM = """import fs from "node:fs"; import { spawn } from "node:child_process";
const [topic, to] = process.argv.slice(2), again = fs.existsSync(to + "/tried");
fs.writeFileSync(to + "/tried", ""); fs.writeFileSync(to + "/" + topic + ".mp4", "half");
if (topic === "second" && again) process.exit(0);
if (topic === "hangs") { fs.appendFileSync(to + "/pids", spawn("sleep", ["60"], { stdio: "ignore" }).pid + "\\n"); await new Promise((r) => setTimeout(r, 60000)); }
process.exit(1);"""


def until(ready):
    end = time.monotonic() + 30
    while not ready():
        assert time.monotonic() < end
        time.sleep(0.02)


def running(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().split()[2] != "Z"
    except (FileNotFoundError, ProcessLookupError):
        return False


@pytest.mark.parametrize("topic, kept", [("fails", False), ("second", True), ("hangs", False), ("unknown", False)])
def test_a_film_gets_a_second_try_and_leaves_nothing_half(tmp_path, monkeypatch, capsys, topic, kept):
    films, to = tmp_path / "films", tmp_path / "to"
    films.mkdir()
    to.mkdir()
    if topic != "unknown":
        (films / f"{topic}.mjs").touch()
    (tmp_path / "film.mjs").write_text(FILM, encoding="utf-8")
    monkeypatch.setattr(rp, "FILMS", films)
    pids, tries, wait = to / "pids", [], subprocess.Popen.wait

    def started(run, timeout=None):
        """The time limit of a film that hangs counts from when it hangs: on a busy computer node alone can take longer to start."""
        if topic == "hangs" and timeout:
            assert timeout == rp.LONG
            tries.append(run)
            until(lambda: pids.exists() and pids.read_text().count("\n") == len(tries))
            timeout = 0.1
        return wait(run, timeout)
    monkeypatch.setattr(subprocess.Popen, "wait", started)
    rp.film(topic, to)
    assert (to / f"{topic}.mp4").exists() == kept
    assert ("::warning::" in capsys.readouterr().out) == (topic in ("fails", "hangs"))
    if topic == "hangs":
        assert len(tries) == rp.TRIES
        until(lambda: not any(running(pid) for pid in pids.read_text().split()))  # what the film started is stopped, too


def test_every_film_belongs_to_a_highlight():
    for p in rp.FILMS.glob("*.mjs"):
        assert "\ntop: yes\n" in (ROOT / "notes" / f"{p.stem}.md").read_text(encoding="utf-8"), f"{p.name}: no note with `top: yes` has this name"


@pytest.mark.parametrize("tag, why", [("v0.2.99", "no published release"), ("../x", "no published release"), ("v0.2.10", "no release before")])
def test_nothing_is_written_for_a_wrong_tag(repo, tmp_path, tag, why):
    site = tmp_path / "site"
    site.mkdir()
    with pytest.raises(ValueError, match=why):
        rp.build(tag, RELEASES, site, repo)
    assert not list(site.iterdir())


def test_a_release_without_notes_is_in_the_list(repo, tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    subprocess.run(["git", "tag", "v0.2.31"], cwd=repo, check=True)
    assert "no notes" in rp.build("v0.2.31", [{"version": "0.2.31", "date": "2027-01-06"}, *RELEASES], site, repo)
    assert not (site / "0.2.31").exists() and f'href="{rp.REPO}/releases/tag/v0.2.31"' in (site / "index.html").read_text(encoding="utf-8")


def test_the_releases_that_count():
    raw = [{"tag_name": t, "draft": d, "prerelease": p, "published_at": at} for t, d, p, at in [
        ("v0.2.1", False, False, "2026-12-01T10:00:00Z"), ("v0.2.3", True, False, None), ("v0.2.2", False, False, "2026-12-02T10:00:00Z"),
        ("nightly", False, False, "2026-12-03T10:00:00Z"), ("v0.2.4", False, True, "2026-12-04T10:00:00Z")]]
    assert [r["version"] for r in rp.published("\n".join(map(json.dumps, raw)))] == ["0.2.2", "0.2.1"]


def test_the_branch_of_the_site_is_never_cleaned_up():
    assert "gh-pages" in branch_cleanup.KEEP


def test_the_release_may_start_the_page():
    """GitHub refuses the whole release if release-page.yml asks for more than release.yml gives it."""
    def asked(name, job):
        text = (ROOT / ".github/workflows" / name).read_text(encoding="utf-8").split(f"\n  {job}:", 1)[1]
        return set(re.findall(r"^      ([\w-]+: (?:read|write))\b", re.split(r"\n  \w+:", text)[0], re.M))
    assert asked("release-page.yml", "page") == asked("release.yml", "page") == {"contents: write", "pages: write"}


def test_an_address_without_a_page_leads_to_the_release():
    """What's new is opened before the page is online too."""
    at = release.notes("0.2.31")
    assert at == "https://mentat-hq.github.io/mentat/0.2.31/"
    pattern, to = re.search(r'const v = /(.+)/\.exec\(location\.pathname\);\nif \(v\) location\.replace\("(.+)" \+ v\[1\]\)', rp.missing()).groups()
    assert to + re.search(pattern, at.split("github.io")[1])[1] == f"{rp.REPO}/releases/tag/v0.2.31"


def test_a_tab_shows_mentats_icon():
    found = re.search(r'<link rel="icon" type="image/svg\+xml" href="data:image/svg\+xml;base64,([^"]+)">', rp.page("t", "a", "", ""))[1]
    assert base64.b64decode(found) == (ROOT / "src/mentat/page/icons/mentat.svg").read_bytes()
