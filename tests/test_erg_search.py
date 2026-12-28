"""The search for the step, tool or number behind a measurement (src/mentat/erg/search.py), on made-up tablets. The rate of false alarms
over 1,000 files is counted by bench/erg/search_check.py."""
import random
import sys

import pytest

from mentat.erg import data, duck, layout, search

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


@pytest.fixture
def find(tmp_path, duckdb):
    def run(row, n=200, per=1, y="hardness", **more):
        """row(i, r) gives the cells of batch i; `per` tablets are measured of each."""
        r = random.Random(2)
        rows = [{"batch": f"B{i:04}", **row(i, r)} for i in range(n)]
        f = tmp_path / "t.csv"
        f.write_text(",".join('"' + k.replace('"', '""') + '"' for k in rows[0]) + "\n" + "".join(",".join(str(v + r.gauss(0, 1) if k == y else v) for k, v in c.items()) + "\n" for c in rows for _ in range(per)))
        t = data.table(f, tmp_path / "home")
        ask = lambda sql: duck.query(sql, t.files)
        return search.search(t.rows_sql, layout.read(t, ask), y, ask, **more)
    return run


def day(i):
    return f"2026-{3 + i // 28 % 9:02}-{i % 28 + 1:02}"


def test_a_bad_press_is_found_and_ranked(find):
    def row(i, r):
        press = r.choice("1234")
        return {"press": f"P{press}", "coater": r.choice(["C1", "C2"]), "blend": f"{r.uniform(5, 15):.1f}", "made": day(i), "hardness": 100 + i / 50 - 1.5 * (press == "3")}
    seen = find(row)
    best = seen.finds[0]
    assert (seen.units, seen.searched, best.column, best.tools[0].name) == (200, 3, "press", "P3") and seen.clear() == [best] and best.p < 0.01
    assert best.tools[0].gap == pytest.approx(-1.5, abs=0.4) and all(t.p > 0.05 for t in best.tools[1:]) and best.test.p < 0.001 and best.test.share > 0.2
    assert 0.3 < seen.visible < 1.2


def test_a_new_tool_in_a_drift_is_not_blamed(find):
    """The old press ran until hardness was already falling for another reason, the new one after it."""
    seen = find(lambda i, r: {"press": "old" if i < 90 else "new", "coater": r.choice(["C1", "C2"]), "made": day(i), "hardness": 100 - i / 25})
    assert not seen.clear() and seen.turns == ["press"] and seen.searched == 1


def test_a_number_that_moves_with_it(find):
    def row(i, r):
        blend = round(r.uniform(5, 15), 1)
        return {"press": r.choice(["P1", "P2"]), "blend": blend if i % 10 else "", "hardness": 100 - 0.4 * blend if i % 10 else 96}
    best = find(row).finds[0]
    assert best.column == "blend" and best.p < 0.05 and best.line.slope == pytest.approx(-0.4, abs=0.1) and best.tools == []


def test_steps_that_go_together_are_named_together(find):
    def row(i, r):
        press = r.choice("123")
        return {"press": f"P{press}", "feeder": f"F{press}", "coater": r.choice(["C1", "C2"]), "hardness": 100 - 2 * (press == "1")}
    seen = find(row)
    assert {f.column: f.same for f in seen.clear()} == {"press": ["feeder"], "feeder": ["press"]}


def test_a_step_goes_by_its_own_date(find):
    """Half the batches wait before the press. A bad stretch of the press's calendar hits both its tools and looks like a tool's fault in any other order."""
    def row(i, r):
        at = i + (60 if i % 2 else 0)
        press = "P1" if (at // 6) % 2 else "P2"
        return {"press": press, "press date": f"2026-{3 + at // 28 % 9:02}-{at % 28 + 1:02}", "coater": r.choice(["C1", "C2"]), "test date": day(i), "hardness": 100 - 2 * (100 <= at < 140)}
    assert not find(row).clear()


def test_tablets_of_one_batch_count_once(find):
    """Batches differ, tablets within one don't: 2,000 readings are 200 batches, and a lucky press isn't blamed for them."""
    seen = find(lambda i, r: {"press": r.choice(["P1", "P2", "P3"]), "coater": r.choice(["C1", "C2"]), "hardness": 100 + r.gauss(0, 5)}, per=10)
    assert seen.units == 200 and not seen.clear() and sum(t.units for t in seen.finds[0].tools) == 200


def test_empty_cells_are_a_level_and_too_few_batches_say_so(find):
    seen = find(lambda i, r: {"press": r.choice(["P1", "P2"]), "rework": "yes" if (bad := r.random() < 0.3) else "", "mode": "x" if bad else "z", "hardness": 100 - 2 * bad})
    assert {f.column for f in seen.clear()} == {"rework", "mode"} and {t.name for f in seen.clear() for t in f.tools} == {"yes", search.EMPTY, "x", "z"}
    assert find(lambda i, r: {"press": r.choice(["P1", "P2"]), "hardness": 100}, n=40) is None


@pytest.mark.parametrize("press", ["press", "K", "c0", "press /*old*/", 'pre"ss'])
def test_presses_with_numbers_and_odd_names_are_found(find, press):
    """Press 1 to 5 is a name although it is a number, and no column name gets in the way of the search's own."""
    def row(i, r):
        at = r.randrange(1, 6)
        return {press: at, "coater": r.choice(["C1", "C2"]), "hardness": 100 - 2 * (at == 3)}
    best, = find(row).clear()
    assert (best.column, best.tools[0].name, best.line) == (press, "3", None)


def test_a_press_that_logs_no_date_is_not_blamed(find):
    """Press 3 never writes its date. By the clock of the test, which runs 40 batches later, all its batches would stand elsewhere in the drift."""
    def row(i, r):
        press = r.choice("1234")
        return {"press": f"P{press}", "press date": day(i) if press != "3" else "", "coater": r.choice(["C1", "C2"]), "test date": day(i + 40), "hardness": 100 - i / 15}
    seen = find(row)
    assert not seen.clear() and seen.searched == 2


def test_what_the_search_cannot_judge_is_named(find):
    """With presses in strict turn a shifted calendar looks the same, so a bad one can be missed."""
    seen = find(lambda i, r: {"press": f"P{i % 3}", "coater": r.choice(["C1", "C2"]), "mixer": f"M{i // 2 % 4}", "rare": "" if r.random() < 0.9 else "yes", "seldom": "" if r.random() < 0.9 else "yes", "hardness": 100 - 2 * (i % 3 == 1)})
    assert seen.rounds == ["press", "mixer"] and "rare" in {f.column for f in seen.finds} and seen.of == seen.units == 200
    assert not [f for f in seen.finds if f.same]  # two marks that are nearly always empty aren't the same mark


def test_a_rack_that_got_a_bad_coaters_batches_is_not_blamed_too(find):
    def row(i, r, own=0.0):
        coater = r.choice(["C1", "C2", "C3"])
        rack = "R1" if r.random() < (0.75 if coater == "C2" else 0.15) else r.choice(["R2", "R3"])
        return {"coater": coater, "rack": rack, "mixer": r.choice(["M1", "M2"]), "hardness": 100 - 2 * (coater == "C2") - own * (rack == "R1")}
    seen = find(row, n=300)
    rack = next(f for f in seen.finds if f.column == "rack")
    assert [f.column for f in seen.clear()] == ["coater"] and rack.p < 0.05 and rack.behind == "coater"
    assert {f.column for f in find(lambda i, r: row(i, r, own=1.5), n=300).clear()} == {"coater", "rack"}  # bad by itself as well


def test_a_few_wild_readings_hide_nothing_and_are_looked_into_themselves(find):
    def row(i, r, shift=1.5):
        press = r.choice("1234")
        return {"press": f"P{press}", "coater": (coater := r.choice(["C1", "C2", "C3"])), "hardness": 100 - shift * (press == "3") + 60 * (coater == "C2" and r.random() < 0.12)}
    seen = find(row, n=300)
    first = {f.column: f for f in seen.clear()}
    assert set(first) == {"press", "coater"} and not first["press"].wild and first["press"].tools[0].name == "P3"
    assert first["coater"].wild and first["coater"].tools[0].name == "C2" and first["coater"].tools[0].far >= seen.far - 1 >= 5
    few = find(lambda i, r: {"press": r.choice(["P1", "P2"]), "coater": r.choice(["C1", "C2"]), "hardness": 100 + 60 * (i in (40, 120, 160))})
    assert not few.clear() and few.far == 3


def test_the_measurement_again_is_no_cause_but_a_driver_is(find):
    def row(i, r):
        press, drive = r.choice(["P1", "P2", "P3"]), r.gauss(0, 1000)
        y = 9000 + 3 * drive + 900 * (press == "P2") + r.gauss(0, 800)
        return {"press": press, "blend": round(drive), "hardness_kg": round(y / 9.81, 2), "hardness in": round(y + r.gauss(0, 700)), "load": round(y * 2), "hardness": round(y)}
    seen = find(row, n=300)
    assert {c for c, _ in seen.copies} == {"hardness_kg", "hardness in", "load"} and all(r > 0.9 for _, r in seen.copies)
    assert not {c for c, _ in seen.copies} & {f.column for f in seen.finds}
    assert seen.finds[0].column == "blend" and seen.finds[0].near > 0.9


@pytest.mark.parametrize("y, driver", [("hardness value", "blend value"), ("coating thickness", "coating time"), ("zone 3 temp", "zone 2 temp"), ("hardness", "hardness target")])
def test_a_driver_with_words_of_the_measurement_stays_a_find(find, y, driver):
    seen = find(lambda i, r: {"press": r.choice(["P1", "P2"]), driver: round(d := r.gauss(0, 1000)), y: round(3 * d + r.gauss(0, 900))}, y=y, n=120)
    assert not seen.copies and [(f.column, f.near > 0.9) for f in seen.clear()] == [(driver, True)]


def test_a_rack_with_the_quieter_calendar_does_not_hide_the_coater(find):
    """The rack goes by its own date and hardness drifts along it, so the rack looks sharper than the coater that is the cause."""
    def behind(w):
        drift, x = [], 0.0
        for _ in range(500):
            drift.append(x := x + w.gauss(0, 0.5))

        def row(i, r):
            coater = w.choice(["C1", "C2"])
            rack, at = coater.replace("C", "R") if w.random() < 0.9 else w.choice(["R1", "R2"]), i + w.randrange(80)
            return {"coater": coater, "coater date": day(i), "rack": rack, "rack date": day(at), "mixer": w.choice(["M1", "M2"]), "hardness": 100 - 1.5 * (coater == "C2") + drift[at]}
        return next(f for f in find(row, n=300).finds if f.column == "coater").behind
    assert [behind(random.Random(seed)) for seed in range(6)] == [""] * 6


def test_a_coater_that_ran_only_in_a_wild_stretch_is_not_blamed(find):
    def blamed(w):
        return bool(find(lambda i, r: {"coater": w.choice(["C2", "C3"]) if 200 <= i < 260 else w.choice(["C1", "C2"]), "press": w.choice(["P1", "P2"]),
                                       "hardness": 100 + 40 * (200 <= i < 260 and w.random() < 0.3)}, n=400).clear())
    assert sum(blamed(random.Random(seed)) for seed in range(16)) <= 3  # without the rate around them it is 6 or more


def test_two_searches_share_the_five_percent(find):
    def least(wild):
        def row(i, r):
            press = r.choice(["P1", "P2"])
            return {"press": press, "hardness": 100 - 5 * (press == "P2") + 90 * (wild and i % 30 == 7)}
        return find(row).finds[0].p
    assert least(True) == pytest.approx(2 * least(False))


def test_twins_do_not_shield_what_only_follows_them(find):
    def row(i, r):
        coater = r.choice(["C1", "C2", "C3"])
        return {"coater": coater, "oven": coater.replace("C", "O"), "rack": "R1" if r.random() < (0.75 if coater == "C2" else 0.15) else r.choice(["R2", "R3"]), "hardness": 100 - 2 * (coater == "C2")}
    seen = find(row, n=300)
    assert {f.column: f.same for f in seen.clear()} == {"coater": ["oven"], "oven": ["coater"]} and next(f for f in seen.finds if f.column == "rack").behind in ("coater", "oven")
