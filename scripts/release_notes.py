#!/usr/bin/env python3
"""The notes for people who use mentat: one file per change in notes/ (notes/README.md), put together for each release.

  python3 scripts/release_notes.py new TOPIC "What a user sees"     start a note
  python3 scripts/release_notes.py need BASE [--labels a,b]         does the change since BASE need one? (pr-note.yml)
  python3 scripts/release_notes.py text TAG LIST [--no-note 1,2]    the release's text: what is new since TAG, with
                                                                    GitHub's own LIST of pull requests folded below
  python3 scripts/release_notes.py short TAG                        their titles, for the terminal after an update
  python3 scripts/release_notes.py whole TAG RELEASES               all their words, and those of the RELEASES before, for
                                                                    What's new inside mentat
  python3 scripts/release_notes.py pack NEWS CLIPS                  put the films in CLIPS that fit into mentat, and into NEWS how long each is

A release has the notes that were added since the one before, or say something new. No model writes at release time.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KINDS = {"new": "New", "better": "Better", "fixed": "Fixed", "know": "Good to know", "security": "Security"}
TOPIC = r"[a-z0-9]+(?:-[a-z0-9]+)*"  # also the file's name
FIELDS = {"kind", "where", "spot", "top", "ready", "covers"}
SHIPPED = ("src/mentat/", "ui/src/", "install.sh", "install.ps1")  # what reaches a user's computer
TITLE, TEXT, POINTS, TOP = 90, 220, 3, 3  # most characters of the title and of any other line, bullets, highlights
ROWS = 8  # most lines under one heading in the terminal
FILMS = ROOT / "scripts" / "uicheck" / "films"
PACKED = ROOT / "src" / "mentat" / "page" / "films"  # updates.py reads them there
CLIP, ALL_CLIPS = 300_000, 1_000_000  # bytes of one clip or picture, and of all that come with mentat
SAFER = "This release has security fixes."  # no note says more: people who haven't updated yet would be at risk
NEED = 'This changes what users get. Tell them: python3 scripts/release_notes.py new TOPIC "What a user sees" (notes/README.md). Nothing they would notice? Add the label no-note (here: --label no-note).'


@dataclasses.dataclass
class Note:
    kind: str
    title: str = ""
    text: str = ""
    points: tuple[str, ...] = ()
    where: str = ""  # an id in src/mentat/capabilities.json
    spot: str = ""  # an id in SPOTS of ui/src/app/places.ts: the exact control there
    top: bool = False
    ready: bool = True
    covers: frozenset[int] = frozenset()  # pull requests from before, which had no note
    topic: str = ""
    pull: int = 0  # where its details are (since)


def places() -> dict[str, dict]:
    return {row["id"]: row for row in json.loads((ROOT / "src/mentat/capabilities.json").read_text(encoding="utf-8"))["capabilities"]}


def controls() -> tuple[set[str], set[str]]:
    """What a button of What's new can show: the ids of PLACES (for `where`) and of SPOTS (for `spot`) in the page's own table."""
    raw = (ROOT / "ui/src/app/places.ts").read_text(encoding="utf-8")
    places, spots = (set(re.findall(r'^  "([a-z0-9-]+)":', raw.split(f"export const {name}:")[1].split("\n};")[0], re.M)) for name in ("PLACES", "SPOTS"))
    return places, spots


def doubles(notes: list[Note]) -> dict[str, list[str]]:
    """Notes of one release whose buttons would show the same control: the person clicks the second one for nothing."""
    places = controls()[0]
    at: dict[str, list[str]] = {}
    for n in notes:
        if n.ready and (n.spot or n.where in places):
            at.setdefault(f"spot: {n.spot}" if n.spot else f"where: {n.where}", []).append(n.topic)
    return {control: sorted(topics) for control, topics in at.items() if len(topics) > 1}


def parse(raw: str, released: bool = False) -> Note:
    """ValueError says what is wrong with it. In a released one, `where` and `spot` may be ids that have another name by now."""
    head, _, body = raw.strip().partition("\n\n")
    fields: dict[str, str] = {}
    for line in head.splitlines():
        key, colon, value = (x.strip() for x in line.partition(":"))
        if not colon or key not in FIELDS or key in fields or not value:
            raise ValueError(f"{line!r} isn't one of the lines `{'`, `'.join(sorted(FIELDS))}: ...`, each at most once")
        fields[key] = value
    kind = fields.get("kind", "")
    if kind not in KINDS:
        raise ValueError(f"kind is one of {', '.join(KINDS)}")
    for key in ("top", "ready"):
        if fields.get(key, "yes") not in ("yes", "no"):
            raise ValueError(f"{key} is yes or no")
    if not re.fullmatch(r"(\d+( \d+)*)?", fields.get("covers", "")):
        raise ValueError("covers is numbers of pull requests with a space between")
    if not released and fields.get("where") and fields["where"] not in places():
        raise ValueError(f"where: {fields['where']} is no id in src/mentat/capabilities.json")
    if not released and fields.get("spot") and fields["spot"] not in controls()[1]:
        raise ValueError(f"spot: {fields['spot']} is no id in SPOTS of ui/src/app/places.ts")
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    if kind == "security":
        if lines or fields.keys() - {"kind", "ready", "covers"}:
            raise ValueError("a security note has no text: the release says one fixed sentence")
        return Note(kind, ready=fields.get("ready") != "no", covers=_numbers(fields))
    points = tuple(line[2:] for line in lines if line.startswith("- "))
    words = [line for line in lines if not line.startswith("- ")]
    if not 1 <= len(words) <= 2 or lines[:len(words)] != words:
        raise ValueError("after an empty line: a title, then at most one line of text, then at most 3 lines that start with '- '")
    if len(points) > POINTS:
        raise ValueError(f"at most {POINTS} bullets")
    if len(words[0]) > TITLE or words[0][-1] in ".?!:":
        raise ValueError(f"the title has at most {TITLE} characters and no full stop or other sign at its end")
    if long := next((x for x in (*words[1:], *points) if len(x) > TEXT), ""):
        raise ValueError(f"over {TEXT} characters: {long[:40]}...")
    if not all(line.isprintable() for line in lines):
        raise ValueError("a sign that can't be seen: a terminal would obey it")
    if re.search(r"<|\]\(|//|(?<!\w)@\w", body):
        raise ValueError("no HTML, links, web addresses or @names")
    return Note(kind, words[0], words[1] if words[1:] else "", points, fields.get("where", ""), fields.get("spot", ""), fields.get("top") == "yes", fields.get("ready") != "no", _numbers(fields))


def _numbers(fields: dict[str, str]) -> frozenset[int]:
    return frozenset(int(n) for n in fields.get("covers", "").split())


def is_note(path: str) -> bool:
    return re.fullmatch(rf"notes/{TOPIC}\.md", path) is not None


def needs(files: list[str], labels: set[str]) -> bool:
    return "no-note" not in labels and any(f.startswith(SHIPPED) for f in files) and not any(is_note(f) for f in files)


def _git(*args: str, cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", check=True).stdout


def since(tag: str, root: Path = ROOT, to: str = "HEAD") -> tuple[list[Note], dict[int, list[str]]]:
    """The notes of the release `to` after `tag`, the newest first, and each pull request in it with its files."""
    paths: dict[str, int] = {}
    pulls: dict[int, list[str]] = {}
    for commit in _git("log", "--first-parent", "--no-renames", "--name-only", "--format=%x00%s", f"{tag}..{to}", cwd=root).split("\0")[1:]:
        subject, *files = [x for x in commit.splitlines() if x]
        mine = [f for f in files if is_note(f)]
        paths.update({f: paths.get(f, 0) for f in mine})
        if m := re.search(r"\(#(\d+)\)$", subject):
            pulls[int(m[1])] = files
            if any(f.startswith(SHIPPED) for f in files):  # one that only writes notes tells nothing about the change
                paths.update(dict.fromkeys(mine, int(m[1])))
    old, now = (set(_git("ls-tree", "--name-only", at, "notes/", cwd=root).splitlines()) for at in (tag, to))
    notes = []
    for path, pull in paths.items():
        if path not in now:
            continue
        raw = _git("show", f"{to}:{path}", cwd=root)
        if path in old and _said(raw) == _said(_git("show", f"{tag}:{path}", cwd=root)):
            continue
        note = parse(raw, released=to != "HEAD")
        if to != "HEAD" and (root / path).is_file():  # today's page opens it, so today's ids count
            today = parse((root / path).read_text(encoding="utf-8"), released=True)
            note = dataclasses.replace(note, where=today.where, spot=today.spot)
        notes.append(dataclasses.replace(note, topic=Path(path).stem, pull=pull))
    hidden = {n for note in notes if note.kind == "security" for n in (note.pull, *note.covers)}  # no details link leads to these
    return [dataclasses.replace(n, pull=min(n.covers - hidden, default=0 if n.covers or n.pull in hidden else n.pull)) for n in notes], pulls


def fresh(tag: str, root: Path = ROOT) -> list[Note]:
    """The notes that the next release brings. Unlike `since` it needs no history, only the two commits."""
    notes = []
    for path in _git("diff", "--no-renames", "--name-only", "--diff-filter=AM", tag, "HEAD", "--", "notes/", cwd=root).splitlines():
        raw = _git("show", f"HEAD:{path}", cwd=root)
        if is_note(path) and (not _git("ls-tree", tag, path, cwd=root) or _said(raw) != _said(_git("show", f"{tag}:{path}", cwd=root))):
            notes.append(dataclasses.replace(parse(raw), topic=Path(path).stem))
    return notes


def _said(raw: str) -> tuple[str, bool]:
    """What a release prints of it: another `where`, say, isn't news."""
    head, _, body = raw.strip().partition("\n\n")
    return " ".join(body.split()), "ready: no" in head


def _line(note: Note) -> str:
    return "\n".join([f"- **{note.title}.**{' ' + note.text if note.text else ''}", *(f"  - {p}" for p in note.points)])


def text(notes: list[Note], pulls: dict[int, list[str]], listed: str, unnoticed: set[int]) -> str:
    ready = [n for n in notes if n.ready]
    top = [n for n in ready if n.top][:TOP]
    out = [f"### {n.title}\n" + "\n".join(filter(None, [n.text and n.text + "\n", *(f"- {p}" for p in n.points)])) for n in top]
    for kind, title in KINDS.items():
        if kind == "security":
            continue
        if some := [_line(n) for n in ready if n.kind == kind and not any(n is t for t in top)]:
            out.append(f"### {title}\n" + "\n".join(some))
    # A change without a note keeps its title, so that nothing is missing. An unfinished one's note says nothing yet
    told = unnoticed.union(*(n.covers for n in notes))
    rows = {int(m[1]): line for line in listed.splitlines() if (m := re.search(r"/pull/(\d+)$", line.strip()))}
    if left := [re.sub(r"^\* (.*) by @\S+ in \S+$", r"- \1", rows[n]) + f" (#{n})" for n in rows if n not in told and (n not in pulls or needs(pulls[n], set()))]:
        out.append(f"### {'Also changed' if out else 'Changed'}\n" + "\n".join(left))
    if any(n.kind == "security" for n in ready):
        out.insert(0, SAFER)
    return "\n\n".join([*(x.rstrip() for x in out), f"<details><summary>All {len(rows)} changes</summary>\n\n{listed.strip()}\n\n</details>"]) + "\n"


def short(notes: list[Note]) -> str:
    """In the wheel as news.txt: `mentat update` prints it (cli.py)."""
    ready = [n for n in notes if n.ready]
    rows = {"What's new": [n for n in ready if n.top][:TOP]}
    for n in ready:
        if n.title and not any(n is t for t in rows["What's new"]):
            rows.setdefault("What's new" if n.kind in ("new", "better") else KINDS[n.kind], []).append(n)
    out = [SAFER] if any(n.kind == "security" for n in ready) else []
    for title in ("What's new", KINDS["fixed"], KINDS["know"]):
        if some := rows.get(title):
            out += [f"{title}:", *(f"  - {n.title}" for n in some[:ROWS])]
            out += [f"  - and {len(some) - ROWS} more"] if len(some) > ROWS else []
    return "".join(f"{line}\n" for line in out)


def row(version: str, date: str, notes: list[Note]) -> dict:
    """All that a release says, as data. In the wheel as news.json: updates.py reads it. On the web page: release_page.py."""
    ready = [n for n in notes if n.ready]
    top = [n for n in ready if n.top][:TOP]
    return {"version": version, "date": date, "security": any(n.kind == "security" for n in ready),
            "notes": [{"topic": n.topic, "kind": n.kind, "top": any(n is t for t in top), "title": n.title, "text": n.text, "points": list(n.points), "where": n.where, "spot": n.spot, "pull": n.pull}
                      for n in ready if n.kind != "security"]}


def plain(text: str) -> str:
    return text.replace("`", "")


def published(raw: str) -> list[dict]:
    """The releases, the newest first: version and day. raw: one release of GitHub's API on each line."""
    rows = [r for r in map(json.loads, raw.splitlines()) if not r["draft"] and not r["prerelease"] and re.fullmatch(r"v\d+(\.\d+)+", r["tag_name"])]
    return [{"version": r["tag_name"][1:], "date": r["published_at"][:10]} for r in sorted(rows, key=lambda r: r["published_at"], reverse=True)]


def about(row: dict) -> str:
    """A release in one line: its highlights, or else what it brings."""
    names = [n["title"] for n in row["notes"] if n["top"]] or [n["title"] for n in row["notes"] if n["kind"] == "new"]
    if not names:
        kinds = {n["kind"] for n in row["notes"]}
        return "Improvements and fixes" if "better" in kinds else "Good to know" if kinds == {"know"} and not row["security"] else "Fixes only"
    short = [re.sub(r"^You can now (.)", lambda m: m[1].upper(), n) for n in names[:TOP]]
    return plain(" · ".join(short))


def whole(tag: str, releases: list[dict], root: Path = ROOT) -> dict:
    """In the wheel as news.json: what is new since `tag`, and in `older` what each release before said, the newest first. One
    from before the notes, or one whose notes can't be read any more, has its number and day only."""
    def said(row: dict) -> dict:
        return {**row, "about": about(row) if row["notes"] or row["security"] else ""}
    older = []
    for r, last in zip(releases, [*releases[1:], None]):
        try:
            notes = since(f"v{last['version']}", root, f"v{r['version']}")[0] if last else []
        except (ValueError, subprocess.CalledProcessError) as e:
            print(f"::warning::What's new inside mentat has no words of {r['version']}: {e}", file=sys.stderr)
            notes = []
        older.append(said(row(r["version"], r["date"], notes)))
    # the version is the wheel's own
    return {**said(row("", datetime.now(timezone.utc).strftime("%Y-%m-%d"), since(tag, root)[0])), "older": older}


def filmed(news: dict, films: Path = FILMS) -> list[str]:
    """The newest highlights that have a film script. Many releases have no highlight, so those of older ones count too."""
    tops = dict.fromkeys(n["topic"] for r in (news, *news["older"]) for n in r["notes"] if n["top"])
    return [t for t in tops if (films / f"{t}.mjs").is_file()][:TOP]


def seconds(clip: bytes) -> float:
    """How long an MP4 is, from its `mvhd`. 0: it is none."""
    at = clip.find(b"mvhd") + 4
    if clip[4:8] != b"ftyp" or at < 4 or len(clip) < at + 32:
        return 0
    long = clip[at] == 1  # its times have 8 bytes
    scale, last = (int.from_bytes(clip[at + a:at + b], "big") for a, b in (((20, 24), (24, 32)) if long else ((12, 16), (16, 20))))
    return last / scale if scale else 0


def pack(file: Path, clips: Path, films: Path = FILMS, to: Path = PACKED) -> list[str]:
    """Takes only what it expects: the job that filmed ran a browser, and this one builds what is released."""
    news, size, took = json.loads(file.read_text(encoding="utf-8")), 0, []
    for topic in filmed(news, films):
        pair = [clips / f"{topic}{end}" for end in (".mp4", ".jpg")]
        if any(p.is_symlink() or not p.is_file() or p.stat().st_size > CLIP for p in pair):
            continue
        clip, still = (p.read_bytes() for p in pair)
        if not 1 <= seconds(clip) <= 15 or still[:3] != b"\xff\xd8\xff" or size + len(clip) + len(still) > ALL_CLIPS:
            continue
        size += len(clip) + len(still)
        to.mkdir(exist_ok=True)
        for p, data in zip(pair, (clip, still)):
            (to / p.name).write_bytes(data)
        for n in (n for r in (news, *news["older"]) for n in r["notes"] if n["topic"] == topic):
            n["film"] = round(seconds(clip))
        took.append(topic)
    file.write_text(json.dumps(news, ensure_ascii=False), encoding="utf-8")
    return took


def start(topic: str, title: str) -> Path:
    path = ROOT / "notes" / f"{topic}.md"
    if not re.fullmatch(TOPIC, topic) or path.exists():
        raise ValueError(f"{path.name} exists: add to it" if path.exists() else "a topic is small letters, digits and dashes")
    kind = "fixed" if re.search(r"\b(fix|no longer|stays?|keeps?)", title, re.I) else "new"
    raw = f"kind: {kind}\n\n{title.rstrip('.')}\n"
    parse(raw)
    path.write_text(raw, encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="do", required=True)
    p = sub.add_parser("new")
    p.add_argument("topic")
    p.add_argument("title")
    p = sub.add_parser("need")
    p.add_argument("base")
    p.add_argument("--labels", default="")
    p.add_argument("--since", default="", help="tag of the last release: no two notes after it show the same control")
    p = sub.add_parser("text")
    p.add_argument("tag")
    p.add_argument("list", type=Path)
    p.add_argument("--no-note", default="", help="pull requests with that label, with commas between")
    p = sub.add_parser("short")
    p.add_argument("tag")
    p = sub.add_parser("whole")
    p.add_argument("tag")
    p.add_argument("releases", type=Path, help="one release of GitHub's API on each line")
    p = sub.add_parser("pack")
    p.add_argument("news", type=Path)
    p.add_argument("clips", type=Path)
    a = ap.parse_args(argv)
    if a.do == "new":
        try:
            print(f"{start(a.topic, a.title).relative_to(ROOT)}: check its kind ({', '.join(KINDS)}) and add what helps. Rules: notes/README.md")
        except ValueError as e:
            print(f"release_notes: {e}", file=sys.stderr)
            return 1
    elif a.do == "need":
        files = _git("diff", "--no-renames", "--name-only", a.base, "HEAD", cwd=ROOT).splitlines()
        if needs(files, set(a.labels.split(","))):
            print(f"::error::{NEED}")
            return 1
        wrong = False
        for control, topics in (doubles(fresh(a.since)) if a.since else {}).items():
            mine = any(f"notes/{t}.md" in files for t in topics)  # else another pull request brought both
            print(f"::{'error' if mine else 'warning'}::{' and '.join(topics)} are in one release, and their buttons show the same thing ({control}). Give one a `spot:` of its own, or take its `where:` or `spot:` out (notes/README.md).")
            wrong = wrong or mine
        if wrong:
            return 1
        print("release notes: ok")
    elif a.do == "pack":
        print(f"films in mentat: {', '.join(pack(a.news, a.clips)) or 'none'}")
    elif a.do == "short":
        print(short(since(a.tag)[0]), end="")
    elif a.do == "whole":
        try:
            before = published(a.releases.read_text(encoding="utf-8"))
        except (OSError, ValueError, LookupError, TypeError, AttributeError) as e:  # GitHub's words on why not: this version's notes still go out
            print(f"::warning::What's new inside mentat lacks older versions: {e!r}", file=sys.stderr)
            before = []
        print(json.dumps(whole(a.tag, before), ensure_ascii=False))
    else:
        notes, pulls = since(a.tag)
        print(text(notes, pulls, a.list.read_text(encoding="utf-8"), {int(n) for n in a.no_note.split(",") if n.strip()}), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
