"""Writes a made-up factory database (SQLite), always the same. The readings are those of readings.csv, two without a thickness."""
import csv
import datetime
import random
import sqlite3
from pathlib import Path


def make(path, other=""):
    """`other`: another word gives other numbers, to see that a page asks for its rows."""
    r, start = random.Random("jsl-ui db" + other), datetime.date(2026, 10, 1)

    def day(i, n):
        return str(start + datetime.timedelta(days=i * 90 // n))
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE wafers (wafer_id text PRIMARY KEY, lot text, tool text, finished date, good_dies int, total_dies int)")
    db.execute("CREATE TABLE readings (run int PRIMARY KEY, lot text, tool text, measured date, thickness real)")
    db.execute("CREATE TABLE defects (id int PRIMARY KEY, lot text, found date, kind text, count int)")
    tools = {"CVD-1": 0.94, "CVD-2": 0.86, "CVD-3": 0.92}
    for i in range(300):
        tool = r.choice(list(tools))
        good = sum(r.random() < tools[tool] for _ in range(200))
        db.execute("INSERT INTO wafers VALUES (?,?,?,?,?,200)", (f"W{i + 1:03}", f"L{101 + i // 25}", tool, day(i, 300), good))
    with (Path(__file__).parent / "readings.csv").open() as f:
        for x in csv.DictReader(f):
            thick = round(float(x["Thickness"]) + bool(other) * r.uniform(-1, 1), 2) if x["Thickness"] else None
            db.execute("INSERT INTO readings VALUES (?,?,?,?,?)", (int(x["Run"]), x["Lot"], x["Tool"], day(int(x["Run"]) - 1, 120), thick))
    for i in range(160):
        kind = r.choices(["particle", "scratch", "residue", "bridge", "edge chip"], [40, 14, 25, 6, 9])[0]
        db.execute("INSERT INTO defects VALUES (?,?,?,?,?)", (i + 1, f"L{101 + i * 12 // 160}", day(i, 160), kind, r.randint(1, 9)))
    db.commit()
    db.close()
