"""The file behind `mentat chart --demo`: 400 made-up batches of tablets. Dryer D2 goes bad halfway, and wetter tablets are a little softer."""
from __future__ import annotations

import datetime
import json
import os
import random
import tempfile
from pathlib import Path

from . import data, duck

NAME = "tablets.csv"
SHOWS = (
    {"chart": "compare", "y": "hardness_n", "group": "dryer"},
    {"chart": "histogram", "y": "hardness_n"},
    {"chart": "scatter", "x": "moisture_pct", "y": "hardness_n"},
    {"chart": "bar", "x": "press", "y": "hardness_n"},
    {"chart": "heatmap", "x": "test_date", "group": "press", "y": "hardness_n", "per": "week"},
    {"chart": "line", "x": "test_date", "y": "hardness_n", "per": "week"},
    {"chart": "control", "x": "test_date", "y": "hardness_n", "per": "day"},
)
WHY = {"chart": "why", "y": "hardness_n"}


def command(d: dict) -> str:
    return f"mentat chart --demo '{json.dumps(d)}'"


def rows() -> str:
    r, day, said = random.Random(7), datetime.datetime(2026, 8, 3, 6), ["batch,dryer,press,test_date,moisture_pct,hardness_n"]
    for i in range(400):
        dryer, press, wet = r.randrange(3) + 1, r.randrange(4) + 1, r.gauss(2.4, 0.3)
        hard = r.gauss(98, 5) - 8 * (wet - 2.4) - (12 if dryer == 2 and i >= 200 else 0)
        said.append(f"B{1000 + i},D{dryer},P{press},{day + datetime.timedelta(hours=7 * i + r.uniform(0, 3)):%Y-%m-%d %H:%M},{wet:.2f},{hard:.1f}")
    return "\n".join(said) + "\n"


def file() -> Path:
    """Beside mentat's copies of data files, so that a look leaves nothing in the user's folder. Left alone if it is there, since a new one would be read again."""
    path, text = data.folder() / NAME, rows()
    try:
        if path.read_text(encoding="utf-8") == text:
            return path
    except (OSError, ValueError):
        pass
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, new = tempfile.mkstemp(dir=path.parent, prefix=".tablets-")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(new, path)
    except OSError as e:
        raise duck.DataError(f"The demo's file couldn't be saved: {e}") from None
    return path
