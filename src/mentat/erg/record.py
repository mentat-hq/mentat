"""What a run of a mentat file leaves behind: one JSON file for each run, ~/.local/share/mentat/runs/<id of the analysis>/<run>.json.

It holds what came out, in which state, for which inputs, and who read each database. Never a password or a token, and no rows of a table beyond the small
result that a chart shows. It is written once and never changed. Whatever is added about a run later lies beside it under the run's name, and goes with it.

FORMAT goes up only when a key means something else. A new key needs no new number: whoever reads a record passes over the keys it doesn't know, and does without those that are missing."""
from __future__ import annotations

import contextlib
import datetime
import hashlib
import json
import math
import os
import re
import secrets
from collections.abc import Iterable, Iterator
from decimal import Decimal
from pathlib import Path

from .. import __version__
from . import analysis, chart, data, run
from .inputs import LONG, listed

FORMAT = 1
KEEP = 90  # days. The newest run of an analysis and its newest good one stay longer
GOOD, PARTLY, FAILED, WAITS, SKIPPED = STATES = ("good", "partly", "failed", "waits for sign-in", "skipped")
VALUES, PAIRS, LONGEST = 2000, 50, 80  # of one chart: groups or points, pairs of groups; and letters of a text from the data
_NAME = re.compile(r"(\d{8}T\d{6})\d{6}Z-[0-9a-f]{4}\.json")


class Newer(ValueError):
    """A newer mentat wrote this record, and a key in it means something else there."""


def folder() -> Path:
    return data.folder().parent / "runs"


def now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


# ---- writing ----
def write(path: Path, f: dict, began: datetime.datetime, *, out: run.Result | None = None, state: str = "", why: str = "", asked: dict | None = None, picks: dict | None = None, only: Iterable[str] = (),
          databases: dict[str, dict] | None = None, by: str = "hand", slot: str = "") -> Path:
    """The record of a run that is over. `out`: what came out, if it got that far, else `why` says what stopped it.
    `asked`: the inputs that somebody gave, as typed. `picks`: the rows that they wanted of each table. `only`: the charts that were asked for, if not all. `databases`: as SignIns.read tells them. `slot`: for which time of a schedule."""
    databases = databases or {}
    told = {"format": FORMAT, "file": str(path.resolve()), "id": f["id"], "name": f["name"], "version": f["version"], "meaning": analysis.meaning(f), "mentat": __version__, "by": by, "slot": slot,
            "start": _iso(began), "end": _iso(now()), "state": state or state_of(out, databases), "why": why, "only": list(only), "asked": _brief(asked or {}), "picks": _brief(picks or {}), "inputs": _brief(out.values if out else {}), "databases": databases,
            "tables": {n: {"from": f["tables"][n]["from"].get("database", ""), "read": _iso(datetime.datetime.fromtimestamp(t.read, datetime.UTC)) if t.read else "", "rows": t.rows, "said": t.said} for n, t in out.tables.items()} if out else {},
            "charts": {n: {"title": out.titles[n], "under": out.under[n], "chart": f["charts"][n]["chart"], "from": f["charts"][n]["table"], **_chart(found)} for n, found in out.charts.items()} if out else {},
            "wrong": out.wrong if out else {}, "scripts": out.scripts if out else {}}
    folder().mkdir(parents=True, exist_ok=True, mode=0o700)
    place = folder() / f["id"]
    place.mkdir(exist_ok=True, mode=0o700)
    to = place / f"{began:%Y%m%dT%H%M%S%f}Z-{secrets.token_hex(2)}.json"
    new = to.with_name(f".{to.name}")
    try:
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400), "w", encoding="utf-8") as file:
            json.dump(told, file, ensure_ascii=False, allow_nan=False)
        new.rename(to)
    finally:
        new.unlink(missing_ok=True)
    _sweep()
    return to


def state_of(out: run.Result | None, databases: dict[str, dict]) -> str:
    """One database that waits for its sign-in counts before the charts that came out without it: the run can be made whole by signing in."""
    if any(d.get("waits") for d in databases.values()):
        return WAITS
    return FAILED if not out else GOOD if not out.wrong else PARTLY if out.charts or out.tables else FAILED


def _iso(at: datetime.datetime) -> str:
    return at.astimezone().isoformat(timespec="seconds")


def _chart(found: chart.Answer) -> dict:
    """What it showed, as text with at most 20 rows of its table, and beside it the numbers that was made of."""
    most = len(found.rows)
    rows = found.rows if most <= VALUES else [found.rows[round(i * (most - 1) / (VALUES - 1))] for i in range(VALUES)]  # evenly spread, as in the text
    told = {"text": found.text(), "head": found.head, "more": found.more, "what": found.what, "values": _plain(rows), "of": most}
    if t := found.test:
        pairs = [{"a": a, "b": b, "gap": t.pair(a, b).gap, "range": t.span(a, b), "p": t.pair(a, b).p} for a, b in t.clear()[:PAIRS]]
        told["test"] = _plain({"name": t.test, "p": t.p, "f": t.f, "df": t.df, "share": t.share, "means": t.means, "pairs": pairs})
    return told


def _plain(x: object, longest: int | None = LONGEST) -> object:
    """As JSON can hold it. A number that is none, such as infinity, becomes null."""
    if x is None or isinstance(x, (bool, int)):
        return x
    if isinstance(x, (float, Decimal)):
        return float(x) if math.isfinite(x) else None
    if isinstance(x, dict):
        return {str(k): _plain(v, longest) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v, longest) for v in x]
    return (x.isoformat() if isinstance(x, (datetime.date, datetime.time)) else str(x))[:longest]


def _brief(x: object) -> object:
    """What somebody typed, whole, but for a very long list: its first values, how many there are, and the SHA-256 by which two runs can be compared."""
    if isinstance(x, dict):
        return {str(k): _brief(v) for k, v in x.items()}
    values = listed(x) if isinstance(x, str) and len(x) > LONG else x
    if isinstance(values, (list, tuple)) and len(values) > LONG:
        return {"first": _plain(values[:3], None), "of": len(values), "sha256": hashlib.sha256(json.dumps(values, default=str).encode()).hexdigest()}
    return [_brief(v) for v in x] if isinstance(x, (list, tuple)) else _plain(x, None)


def _sweep() -> None:
    """Runs older than KEEP go, with all that lies beside them under their names."""
    old = f"{now() - datetime.timedelta(days=KEEP):%Y%m%dT%H%M%S}"
    for place in folder().iterdir():
        names = _names(place)
        if len(names) < 2 or names[-1] >= old:
            continue
        good = next((n for n in names if (r := _raw(place / n)) and r.get("state") == GOOD and not r.get("only")), "")
        for name in names[1:]:
            if name < old and name != good:
                for file in place.glob(f"{name.removesuffix('.json')}*"):
                    with contextlib.suppress(OSError):
                        file.unlink()


# ---- reading ----
def _names(place: Path) -> list[str]:
    """The runs in there, the newest first."""
    try:
        return sorted((p.name for p in place.iterdir() if _NAME.fullmatch(p.name)), reverse=True)
    except OSError:
        return []


def _raw(file: Path) -> dict | None:
    """None for one that is gone or damaged."""
    try:
        told = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return told if isinstance(told, dict) else None


def runs(analysis_id: str) -> Iterator[dict]:
    """The records of an analysis, the newest first. Newer for one that this mentat can't read."""
    place = folder() / analysis_id
    for name in _names(place):
        if told := _raw(place / name):
            if told.get("format", 0) > FORMAT:
                raise Newer(f"The run of {told.get('start', name)} was recorded by mentat {told.get('mentat', '')}, which is newer than this one. Update mentat to see it.")
            yield told
