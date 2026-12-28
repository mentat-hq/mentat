#!/usr/bin/env python3
"""The web page of a release's notes, and the list of all versions. Run by .github/workflows/release-page.yml.

  python3 scripts/release_page.py v0.2.1252 --film DIR           clips of its highlights that have a script in scripts/uicheck/films/
  python3 scripts/release_page.py v0.2.1252 --site SITE --clips DIR

SITE is a checkout of the branch gh-pages, which GitHub Pages serves:
  0.2.1252/        one release: page, font and clips. Written once and never changed; a second run leaves it as it is
  notes.jsonl      what each release said, one line each. Only ever added to; the list is made from it
  index.html       All versions, with a search. Releases from before the notes lead to GitHub
  404.html         sends a version without a page to its GitHub release

Which releases there are is asked of GitHub with `gh`. The notes are those of the tag, not of the files here. The words come
from notes/ (scripts/release_notes.py), which GitHub's release and `mentat update` show too.
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release_notes as rn

PARTS = Path(__file__).resolve().parent / "release_page"
REPO = "https://github.com/mentat-hq/mentat"
FULL = 800_000_000  # bytes. GitHub Pages takes 1 GB
FILMS = Path(__file__).resolve().parent / "uicheck" / "films"
TRIES, LONG = 2, 90  # of one film, and seconds for each: it takes about 20
CLIP = 300_000  # bytes of one clip, and of its picture
LOGO = '<svg class="logo" viewBox="0 0 24 24" fill="none" stroke-width="2.6" aria-hidden="true"><g transform="rotate(-45 12 12)"><path d="M22 7 H10 Q7 7 7 10 V17"/><path d="M2 17 H14 Q17 17 17 14 V7"/></g></svg>'
LIST = '<svg class="i" viewBox="0 0 16 16" aria-hidden="true"><path d="M5.5 4h8M5.5 8h8M5.5 12h8M2.5 4h.01M2.5 8h.01M2.5 12h.01"/></svg>'
FIND = '<svg class="i" viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="4.4"/><path d="m10.3 10.3 3.2 3.2"/></svg>'
AWAY = '<svg class="i" viewBox="0 0 16 16" role="img" aria-label="On GitHub"><path d="M9.5 2.8h3.7v3.7M13 3 7.6 8.4M11.5 9.2v3.3a.8.8 0 0 1-.8.8H3.5a.8.8 0 0 1-.8-.8V5.3a.8.8 0 0 1 .8-.8h3.3"/></svg>'

esc = html.escape


def words(text: str) -> str:
    """A note's text as HTML: `mentat update` is code."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", esc(text))


def plain(text: str) -> str:
    return text.replace("`", "")


def published(raw: str) -> list[dict]:
    """The releases, the newest first: version and day. raw: one release of GitHub's API on each line."""
    rows = [r for r in map(json.loads, raw.splitlines()) if not r["draft"] and not r["prerelease"] and re.fullmatch(r"v\d+(\.\d+)+", r["tag_name"])]
    return [{"version": r["tag_name"][1:], "date": r["published_at"][:10]} for r in sorted(rows, key=lambda r: r["published_at"], reverse=True)]


def said(version: str, date: str, notes: list[rn.Note]) -> dict:
    """A release's line in notes.jsonl."""
    ready = [n for n in notes if n.ready]
    top = [n for n in ready if n.top][:rn.TOP]
    return {"version": version, "date": date, "security": any(n.kind == "security" for n in ready),
            "notes": [{"topic": n.topic, "kind": n.kind, "top": any(n is t for t in top), "title": n.title, "text": n.text, "points": list(n.points), "pull": n.pull}
                      for n in ready if n.kind != "security"]}


def day(date: str, form: str) -> str:
    d = datetime.strptime(date, "%Y-%m-%d")
    return d.strftime(form).replace("{d}", str(d.day))


def page(title: str, about: str, brand: str, body: str, script: str = "") -> str:
    css = (PARTS / "page.css").read_text(encoding="utf-8")
    js = f"<script type=\"module\">\n{(PARTS / script).read_text(encoding='utf-8')}</script>\n" if script else ""
    icon = base64.b64encode((PARTS.parents[1] / "src/mentat/page/icons/mentat.svg").read_bytes()).decode()
    return (f'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n<title>{esc(title)}</title>\n'
            f'<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,{icon}">\n'
            f'<meta name="description" content="{esc(about)}">\n<style>\n{css}</style>\n</head>\n<body>\n{brand}\n{body}\n{js}</body>\n</html>\n')


def _points(note: dict) -> str:
    points = "".join(f"<li>{words(p)}</li>" for p in note["points"])
    return f"<ul>{points}</ul>" if points else ""


def _more(note: dict) -> str:
    return f'<a class="more" href="{REPO}/pull/{note["pull"]}" aria-label="Details: {esc(plain(note["title"]))}">Details</a>' if note["pull"] else ""


def _top(note: dict, clip: bool) -> str:
    title, text = f"<h2>{words(note['title'])}</h2>", f"<p>{words(note['text'])}</p>" if note["text"] else ""
    if not clip:
        return f'<div class="top">{title}<div>{text}{_points(note)}{_more(note)}</div></div>'
    name = esc(note["topic"])
    return (f'<div class="top"><div>{title}{text}{_points(note)}{_more(note)}</div>\n'
            f'<video controls muted playsinline preload="none" poster="{name}.jpg" src="{name}.mp4" aria-label="{esc(plain(note["title"]))}"></video></div>')


def release(row: dict, clips: set[str]) -> str:
    version = row["version"]
    tops, rest = sorted((n for n in row["notes"] if n["top"]), key=lambda n: n["topic"] not in clips), []  # films first
    for kind, name in rn.KINDS.items():
        if some := [n for n in row["notes"] if n["kind"] == kind and not n["top"]]:
            items = "\n".join(f"<li><b>{words(n['title'])}.</b> {words(n['text'])}{_points(n)} {_more(n)}</li>" for n in some)
            rest.append(f"<div><h3>{name}</h3><ul>\n{items}\n</ul></div>")
    line = day(row["date"], "%B {d}, %Y") + (" · Includes security fixes" if row["security"] else "")
    body = [f"<main>\n<section>\n{chr(10).join(_top(n, n['topic'] in clips) for n in tops)}\n</section>" if tops else "<main>",
            '<section class="rest"><div class="cols">\n' + "\n".join(rest) + "\n</div></section>" if rest else "",
            f'</main>\n<footer><p><a href="{REPO}/releases/tag/v{version}">Every change, on GitHub</a></p></footer>']
    brand = (f'<header><div class="brand"><a href="../">{LOGO}mentat</a><a class="all" href="../#v{version}">{LIST}All versions</a></div>\n'
             f"<h1>What's new in {version}</h1><p>{line}</p></header>")
    return page(f"What's new in mentat {version}", about(row), brand, "\n".join(filter(None, body)), "clips.js" if clips else "")


def about(row: dict) -> str:
    """A release in one line: its highlights, or else what it brings."""
    names = [n["title"] for n in row["notes"] if n["top"]] or [n["title"] for n in row["notes"] if n["kind"] == "new"]
    if not names:
        kinds = {n["kind"] for n in row["notes"]}
        return "Improvements and fixes" if "better" in kinds else "Good to know" if kinds == {"know"} and not row["security"] else "Fixes only"
    short = [re.sub(r"^You can now (.)", lambda m: m[1].upper(), n) for n in names[:rn.TOP]]
    return plain(" · ".join(short))


def versions(releases: list[dict], told: dict[str, dict]) -> str:
    months: dict[str, list[str]] = {}
    for r in releases:
        v = r["version"]
        row = told.get(v)
        notes = row["notes"] if row else []  # a search shows the first line that fits: titles go before the rest
        lines = [plain(x) for x in (*(n["title"] for n in notes), *(x for n in notes for x in (n["text"], *n["points"]) if x))]
        months.setdefault(day(r["date"], "%B %Y"), []).append(
            f'<a id="v{v}" href="{f"{v}/" if row else f"{REPO}/releases/tag/v{v}"}" data-lines="{esc(json.dumps(lines, ensure_ascii=False))}">'
            f'<time datetime="{r["date"]}">{day(r["date"], "%b {d}")}</time><span>{v}</span><em>{esc(about(row)) if row else ""}</em>{"" if row else AWAY}</a>')
    rows = "\n".join(f'<div class="month"><h2>{m}</h2><div>\n' + "\n".join(some) + "\n</div></div>" for m, some in months.items())
    body = (f'<main><section>\n<div class="find"><h1>All versions</h1><label hidden>{FIND}<input id="q" type="search" placeholder="Search" aria-label="Search all versions" spellcheck="false"></label></div>\n'
            f'{rows}\n<p id="none" role="status"></p>\n</section></main>')
    return page("mentat: all versions", "What each version of mentat brought.", f'<header><div class="brand">{LOGO}mentat</div></header>', body, "list.js")


def missing() -> str:
    go = (f'<script>\nconst v = /\\/(\\d+(?:\\.\\d+)+)(\\/|$)/.exec(location.pathname);\n'
          f'if (v) location.replace("{REPO}/releases/tag/v" + v[1]);\n</script>')
    return (f'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n<meta name="color-scheme" content="light dark">\n<title>mentat: not found</title>\n{go}\n'
            f'</head>\n<body>\n<p>This page doesn\'t exist. <a href="{REPO}/releases">All releases of mentat</a></p>\n</body>\n</html>\n')


def fetch(tag: str) -> list[dict]:
    for wait in (0, 10, 20, 40):  # GitHub's list can lack a release for a moment after it was published
        time.sleep(wait)
        out = subprocess.run(["gh", "api", "--paginate", f"{REPO.replace('https://github.com', 'repos')}/releases?per_page=100", "--jq", ".[] | tojson"],
                             capture_output=True, text=True, encoding="utf-8", check=True).stdout
        found = published(out)
        if any(f"v{r['version']}" == tag for r in found):
            break
    return found


def told_by(tag: str, releases: list[dict], root: Path = rn.ROOT) -> dict:
    """What the release said: the notes since the one before it. ValueError where there is none."""
    at = next((i for i, r in enumerate(releases) if f"v{r['version']}" == tag), None)
    if at is None:
        raise ValueError(f"{tag} is no published release")
    if at + 1 == len(releases):
        raise ValueError(f"no release before {tag} to compare with")
    return said(releases[at]["version"], releases[at]["date"], rn.since(f"v{releases[at + 1]['version']}", root, tag)[0])


def build(tag: str, releases: list[dict], site: Path, root: Path = rn.ROOT, clips: Path | None = None) -> str:
    """ValueError where nothing may be published. Returns what was done."""
    version = tag.removeprefix("v")
    log, folder = site / "notes.jsonl", site / version
    told = {r["version"]: r for r in map(json.loads, log.read_text(encoding="utf-8").splitlines())} if log.exists() else {}
    done = f"{version} has its page already: only the list is new"
    if version not in told:
        if folder.exists():
            raise ValueError(f"{version}/ exists, but notes.jsonl doesn't know it")
        row = told[version] = told_by(tag, releases, root)
        if row["notes"] or row["security"]:
            films = _films(row, clips)
            folder.mkdir()
            (folder / "index.html").write_text(release(row, {p.stem for p in films}), encoding="utf-8")
            for p in (PARTS / "inter.woff2", *films):
                shutil.copyfile(p, folder / p.name)
            with log.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            done = f"{version}: {len(row['notes'])} notes, {len(films) // 2} clips"
        else:
            del told[version]
            done = f"{version} has no notes: the list leads to GitHub"
    (site / "index.html").write_text(versions(releases, told), encoding="utf-8")
    (site / "404.html").write_text(missing(), encoding="utf-8")
    (site / ".nojekyll").touch()  # GitHub Pages serves the files as they are
    for name in ("inter.woff2", "inter-license.txt"):
        shutil.copyfile(PARTS / name, site / name)
    size = sum(p.stat().st_size for p in site.rglob("*") if p.is_file() and ".git" not in p.relative_to(site).parts)
    if size > FULL:
        raise ValueError(f"the site has {size / 1e6:.0f} MB, and GitHub Pages takes 1,000")
    return f"{done}. The site has {size / 1e6:.1f} MB"


def _films(row: dict, clips: Path | None) -> list[Path]:
    """The clip and still picture of each highlight that has both. A page goes out without the ones that failed."""
    found = []
    for topic in [n["topic"] for n in row["notes"] if n["top"] and clips]:
        pair = [clips / f"{topic}{end}" for end in (".mp4", ".jpg")]
        if all(p.is_file() for p in pair):
            if all(p.stat().st_size <= CLIP for p in pair):
                found += pair
            else:
                print(f"::warning::{topic}: its clip or picture is over {CLIP // 1000} KB: left out")
    return found


def film(topic: str, to: Path) -> None:
    if not (FILMS / f"{topic}.mjs").is_file():
        return
    for _ in range(TRIES):  # the page never changes, so a clip that a slow machine lost would be missing for good
        run = subprocess.Popen(["node", FILMS.parent / "film.mjs", topic, to], start_new_session=True)
        try:
            if run.wait(LONG) == 0:
                return
        except subprocess.TimeoutExpired:
            os.killpg(run.pid, signal.SIGKILL)  # the browser and mentat, too
            run.wait()
    for p in to.glob(f"{topic}.*"):
        p.unlink()
    print(f"::warning::{topic} has no clip: its film failed {TRIES} times")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("tag")
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--site", type=Path)
    what.add_argument("--film", type=Path)
    ap.add_argument("--clips", type=Path)
    a = ap.parse_args(argv)
    try:
        releases = fetch(a.tag)
        if a.site:
            print(build(a.tag, releases, a.site, clips=a.clips))
        else:
            for note in told_by(a.tag, releases)["notes"]:
                if note["top"]:
                    film(note["topic"], a.film)
    except ValueError as e:
        print(f"::error::{e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
