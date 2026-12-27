"""What counts as one point (src/mentat/erg/points.py): wafers of one lot, or readings by one operator, are no evidence of their own."""
import random
import sys

import pytest

from mentat.erg import columns, duck, points


@pytest.mark.parametrize("name, holds, level", [("lot_id", True, True), ("LOTID", True, True), ("WaferNo", True, True), ("operators", True, True), ("api_batch", False, False), ("day", False, True), ("shift", False, False)])
def test_names_that_hold_readings_together(name, holds, level):
    assert (points.holds(name), points.level(name)) == (holds, level)


@pytest.fixture
def find(tmp_path, duckdb):
    def one(head, rows, **d):
        f = tmp_path / "t.csv"
        f.write_text("\n".join([head, *(",".join(map(str, r)) for r in rows)]) + "\n")
        about = {c: columns.Column("category", False, len({r[i] for r in rows}), 0, "", "", None) for i, c in enumerate(head.split(",")[:-1])}
        source = f"read_csv({duck.file(f)}, types={{'y': 'DOUBLE'}})"
        return points.find({"y": "y", "group": "tool", **d}, about, len(rows), lambda h: f"(SELECT CAST(tool AS VARCHAR) g, y, {duck.name(d['x']) if d.get('x') else 0} x, {h} h FROM {source})",
                           lambda sql: duck.query(sql, [f]))
    return one


def made(*, operator, lot, per=4):
    r = random.Random(3)
    level = {}
    return [(t, operator(t, k), lot(t, k), round(level.setdefault((t, k), r.gauss(20, 2)) + r.gauss(0, .3), 2)) for t in "AB" for k in range(8) for _ in range(per)]


@pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
def test_what_counts_once(find):
    head = "tool,operator,lot,y"
    own = find(head, made(operator=lambda t, k: f"O{k % 2}", lot=lambda t, k: f"{t}{k}"))
    assert (own.by, own.within) == (["lot"], "operator")  # both operators ran lots of their own on both tools
    lone = find(head, made(operator=lambda t, k: f"O{k % 2}" if t == "A" else "O9", lot=lambda t, k: f"{t}{k}"))
    assert (lone.by, lone.within) == (["lot"], "") and "the operator alone" in lone.first
    assert find(head, made(operator=lambda t, k: t, lot=lambda t, k: t)).alone
    assert find(head, made(operator=lambda t, k: "O1", lot=lambda t, k: f"{t}{k}"), unit="reading").by == []
