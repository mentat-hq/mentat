"""The small bars over a table's columns (src/mentat/tablebars.py)."""
import sys

import pytest
from test_tablepage import _ask  # noqa: F401 (the fixture `ask`)

from mentat import tablebars, tablepage

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


def bars(ask, text, *columns):
    (ask.root / "b.csv").write_text(text)
    got = ask("table_bars", "b.csv", was=ask("table_open", "b.csv")["stamp"], columns=list(columns))
    return [b for _, b in got["bars"]]


def column(*values):
    return "v,w\n" + "".join(f"{v},x\n" for v in values)


def total(b):
    return sum(b["counts"]) + b.get("below", 0) + b.get("above", 0)


def test_each_word_has_its_bar_and_many_words_have_none(ask):
    [v, many] = bars(ask, "v,w\n" + "".join(f"{'D1' if i % 4 else 'D2'},L{i}\n" for i in range(80)) + ",L1\n", 0, 1)
    assert v == {"values": ["D1", "D2"], "counts": [60, 20]} and many is None


def test_every_reading_is_in_one_bar_and_far_ones_in_one_of_their_own(ask):
    rows = [100 + i * 37 % 200 / 10 for i in range(200)]
    [b] = bars(ask, column(*rows), 0)
    assert len(b["counts"]) == 20 and b["from"] == 100 and abs(b["step"] - 19.9 / 20) < 1e-9 and (b["below"], b["above"]) == (0, 0) and b["counts"] == [10] * 20
    [far] = bars(ask, column(*rows, 400.5, -300.25, 401.5), 0)
    assert (far["below"], far["above"]) == (1, 2) and total(far) == 203 and sum(1 for n in far["counts"] if n) == 20 and far["from"] == 100


def test_a_value_that_counts_as_empty_is_in_no_bar(ask):
    [b] = bars(ask, column(*(-999 if i in (4, 9, 40) else 100 + i * 37 % 80 / 10 for i in range(80))), 0)
    assert total(b) == 77 and b["from"] == 100


def test_whole_numbers_get_steps_of_whole_numbers(ask):
    [b] = bars(ask, column(*(i % 30 + 1 for i in range(300))), 0)
    assert b["counts"] == [20] * 15 and (b["from"], b["step"], b["whole"]) == (1, 2, True)


@pytest.mark.parametrize(("values", "counts"), [([5] * 9, [9]), ([2.5] * 9, [9]), ([5] * 90 + [6, 7], [90, 1, 1]), (["1e300", "-1e300"] * 9, None), ([0.1, 0.1000000000000001] * 9, None)])
def test_odd_numbers_are_counted_whole_too(ask, values, counts):
    [b] = bars(ask, column(*values), 0)
    assert total(b) == len(values) and (counts is None or [n for n in b["counts"] if n] == counts)


def test_dates_get_steps_of_whole_days_or_hours(ask):
    [b] = bars(ask, column(*(f"2026-0{1 + i // 28}-{1 + i % 28:02}" for i in range(84))), 0)
    assert b["unit"] == 86400 and b["step"] == 5 * 86400 and b["from"] == 1767225600 and total(b) == 84
    [b] = bars(ask, column(*(f"2026-01-0{1 + i // 24} {i % 24:02}:30:00" for i in range(72))), 0)
    assert b["unit"] == 3600 and b["from"] == 1767225600 and total(b) == 72 and b["counts"][0] == b["step"] / 3600


def test_a_large_file_takes_its_width_from_a_part_and_counts_every_row(ask, monkeypatch):
    monkeypatch.setattr(tablebars, "SAMPLE", 100)
    [b] = bars(ask, column(*(i * 37 % 1000 / 10 for i in range(3000)), 900.5), 0)
    assert total(b) == 3001 and b["above"] == 1


def test_it_counts_once_and_beside_the_rows(ask, monkeypatch):
    bars(ask, column(1.5, 2.5, 3.5), 0, 1)
    shown, n = tablepage._shown, []
    monkeypatch.setattr(shown.counts, "ask", lambda *a: n.append(a))
    assert len(ask("table_bars", "b.csv", was=shown.stamp, columns=[0, 1])["bars"]) == 2 and not n
    assert shown.cells is None  # the rows have a DuckDB of their own


def test_what_is_no_column_is_refused(ask):
    was = ask("table_open")["stamp"]
    for columns in ([], [99], [-1], ["0"], [True], [0] * 99, None):
        assert set(ask("table_bars", was=was, columns=columns)) == {"why"}
    assert ask("table_bars", was="old", columns=[0]) == {"changed": True}


@pytest.mark.parametrize("values", [[f"{32768.01 + i % 31 / 1000:.3f}" for i in range(310)], [f"{1234.5651 + i % 99 / 10000:.4f}" for i in range(396)], [2 ** 60 + i % 2 * 255 for i in range(60)]])
def test_numbers_with_many_digits_are_in_the_bars_and_not_beyond(ask, values):
    [b] = bars(ask, column(*values), 0)
    assert sum(b["counts"]) == len(values) == total(b)


def test_a_day_that_begins_at_midnight_is_no_day_without_a_clock(ask):
    [b] = bars(ask, column(*(f"2026-01-05 {i // 10:02}:{i % 10 * 6:02}:00" for i in range(240))), 0)
    assert b["unit"] == 3600 and len(b["counts"]) == 12 and b["counts"] == [20] * 12


def test_a_table_that_was_left_starts_no_duckdb_any_more(ask):
    bars(ask, column(1.5, 2.5), 0)
    old = tablepage._shown
    ask("table_open")
    with pytest.raises(tablepage.duck.DataError):
        old.barred([1])
    assert old.cells is old.counts is None
