"""Placeholders (src/mentat/erg/missing.py): found in measured columns even behind wider readings, without touching IDs or near-code values."""
import random
import sys

import pytest

from mentat.erg import chart, data, missing

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


def _write(tmp_path, name, rows):
    f = tmp_path / name
    f.write_text("\n".join(rows) + "\n")
    return f


def test_placeholders_in_named_measurements_not_id_columns(tmp_path, duckdb):
    r = random.Random(1)
    rows = ["tool,wafer_thickness,lot_yield,run_temp,wafer,lot_id,run_no"]
    for i in range(200):
        v = -999 if i % 40 == 0 else round(100.0 - 2.0 * (i % 2) + r.gauss(0, 1), 3)
        idv = 9999 if i % 40 == 0 else 100 + i
        rows.append(f"T{i % 2},{v},{v},{v},{idv},{idv},{idv}")
    f = _write(tmp_path, "named.csv", rows)
    for col in ("wafer_thickness", "lot_yield", "run_temp"):
        found = chart.answer(f, {"chart": "compare", "y": col, "group": "tool"}, tmp_path / "home")
        assert sum(row["n"] for row in found.rows) == 195 and "-999" in found.text()
    t = data.table(f, tmp_path / "home")
    for col in ("wafer", "lot_id", "run_no"):
        assert t.columns[col].empty == 0 and t.columns[col].high == "9999"


def test_placeholder_behind_a_wider_reading_and_real_codes_in_a_skewed_column(tmp_path, duckdb):
    r = random.Random(1)
    rows = ["tool,thickness"]
    for i in range(200):
        v = -1500.0 if i == 0 else (-999.0 if i <= 20 else round(100.0 + r.gauss(0, 1), 3))
        rows.append(f"T{i % 2},{v}")
    found = chart.answer(_write(tmp_path, "behind.csv", rows), {"chart": "histogram", "y": "thickness"}, tmp_path / "home")
    assert found.table[1][1] == "180" and "-999" in found.text()
    skewed = ["tool,counts"] + [f"T{i % 2},{int(1 + 4999 * (i / 199) ** 3)}" for i in range(200)] + ["T0,999", "T1,999", "T0,999"]
    kept = chart.answer(_write(tmp_path, "skewed.csv", skewed), {"chart": "histogram", "y": "counts"}, tmp_path / "home")
    assert kept.table[1][1] == "203" and "missing value" not in kept.text()


def test_near_code_readings_stay_while_exact_code_counts_as_empty(tmp_path, duckdb):
    base = ["tool,resistance"] + [f"T{i % 2},{100.0 + i * 0.5:.2f}" for i in range(100)]
    near = chart.answer(_write(tmp_path, "near.csv", [*base, "T0,9999998.7", "T1,9999999.3"]), {"chart": "histogram", "y": "resistance"}, tmp_path / "home")
    assert near.table[1][1] == "102" and "missing value" not in near.text()
    exact = chart.answer(_write(tmp_path, "exact.csv", [*base, "T0,9999999", "T1,9999999"]), {"chart": "histogram", "y": "resistance"}, tmp_path / "home")
    assert exact.table[1][1] == "100" and "9999999" in exact.text()


def test_a_real_999_in_a_long_tail_stays(tmp_path, duckdb):
    """Counts with zeros, where 999 comes as often as 998 and 1000 do."""
    r = random.Random(3)
    rows = ["tool,defects"] + [f"T{i % 2},{0 if i % 10 == 0 else int(r.lognormvariate(3, 1.6))}" for i in range(40_000)] + ["T0,999", "T1,999"]
    kept = chart.answer(_write(tmp_path, "tail.csv", rows), {"chart": "histogram", "y": "defects"}, tmp_path / "home")
    assert kept.table[1][1] == "40,002" and "missing value" not in kept.text()


@pytest.mark.parametrize("values", [[round(5 + 195 * (i / 299) ** 2, 2) for i in range(300)] + [999, 999, 999, 999.99, 999.99, 1499, 2500],  # prices
                                    [i % 200 for i in range(39_600)] + [-int(400 + 3 * i) for i in range(400)] + [-999, -999]])  # losses, some of -998 and -1000
def test_a_real_reading_between_others_stays(tmp_path, duckdb, values):
    kept = chart.answer(_write(tmp_path, "real.csv", ["tool,price"] + [f"T{i % 2},{v}" for i, v in enumerate(values)]), {"chart": "histogram", "y": "price"}, tmp_path / "home")
    assert kept.table[1][1] == f"{len(values):,}" and "missing value" not in kept.text()


def test_two_codes_in_one_column(tmp_path, duckdb):
    rows = ["tool,y"] + [f"T{i % 2},{5 + i / 100}" for i in range(200)] + ["T0,999", "T1,999", "T0,9999", "T1,9999"]
    found = chart.answer(_write(tmp_path, "two.csv", rows), {"chart": "histogram", "y": "y"}, tmp_path / "home")
    assert found.table[1][1] == "200" and "4 of its values are 999 or 9999," in found.text()


def test_a_code_that_came_through_single_precision(tmp_path, duckdb):
    base = ["tool,resistance"] + [f"T{i % 2},{100.0 + i * 0.5:.2f}" for i in range(100)]
    found = chart.answer(_write(tmp_path, "single.csv", [*base, "T0,-999.9000244140625", "T1,-999.9"]), {"chart": "histogram", "y": "resistance"}, tmp_path / "home")
    assert found.table[1][1] == "100" and "2 of its values are -999.9," in found.text()


@pytest.mark.parametrize("name, yes", [("wafer", True), ("lot_id", True), ("LOTID", True), ("lot_id_old", True), ("run_no", True), ("wafer_a", True), ("start_date", True), ("week", True), ("part_code", True), ("lot_number_old", True), ("PartNumberOld", True),
                                       ("wafer_thickness", False), ("lot_yield", False), ("run_temp", False), ("order_qty", False), ("power_kw", False), ("weekYield", False), ("num_defects", False), ("x", False), ("1", False)])
def test_which_columns_hold_names(name, yes):
    assert missing.named(name) is yes
