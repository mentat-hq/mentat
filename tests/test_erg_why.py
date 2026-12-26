"""The sentences that answer "why is this going bad?" (src/mentat/erg/why.py), on made-up tablets."""
import random
import sys

import pytest

from mentat.erg import chart, duck

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")


@pytest.fixture
def why(tmp_path, duckdb):
    def ask(row, n=240, **d):
        r = random.Random(2)
        rows = [{"batch": f"B{i:04}", **row(i, r)} for i in range(n)]
        f = tmp_path / "t.csv"
        f.write_text("\n".join([",".join(rows[0]), *(",".join(str(round(v, 3) if isinstance(v, float) else v) for v in c.values()) for c in rows)]) + "\n")
        return chart.answer(f, {"chart": "why", **d}, tmp_path / "home")
    return ask


def tablets(i, r, bad=2.0, line=0.0):
    press, coater, blend = r.choice("1234"), r.choice(["C1", "C2"]), round(r.uniform(5, 15), 1)
    return {"press": f"P{press}", "coater": coater, "blend": blend, "hardness": 100 + r.gauss(0, 1) - bad * (press == "3") - line * blend}


def test_the_bad_press_is_the_first_sentence(why):
    said = why(tablets, y="hardness").text()
    assert said.startswith("hardness runs ") and " lower with press P3 than with the others around the same time (p < 0.01*)." in said.split("\n")[0]
    assert "so this is significant*. It counts all 3 columns searched" in said and "| press | P3 |" in said


def test_of_two_tools_the_lower_one_is_named(why):
    def row(i, r):
        press = "P1" if r.random() < 0.3 else "P2"
        return {"press": press, "coater": r.choice(["C1", "C2"]), "hardness": 100 + r.gauss(0, 1) + 2 * (press == "P1")}
    assert "lower with press P2 than with P1 (p < 0.01*)" in why(row, y="hardness").head


def test_a_number_and_nothing(why):
    said = why(lambda i, r: tablets(i, r, 0, 0.4), y="hardness").text()
    assert said.startswith("hardness falls by 0.") and "for each 1 more of blend (r = -0." in said and "That doesn't show that blend causes it." in said
    said = why(lambda i, r: tablets(i, r, 0), y="hardness")
    assert said.head.startswith("No step, tool or number stands out behind hardness. The strongest was ") and "above 0.05" in said.head and "*" not in said.text().replace("---", "")
    assert "would have been found from a difference of about" in said.text()


def test_what_only_goes_along_is_said_so(why):
    def row(i, r):
        coater = r.choice(["C1", "C2", "C3"])
        return {"coater": coater, "rack": "R1" if r.random() < (0.75 if coater == "C2" else 0.15) else r.choice(["R2", "R3"]), "oven": coater.replace("C", "O"), "hardness": 100 + r.gauss(0, 1) - 2.5 * (coater == "C2"), "hardness_kg": ""}
    said = why(row, y="hardness").text()
    assert "ran nearly the same rows, so nobody can tell from this file which of them it is" in said.split("\n")[0]
    assert "rack looks bad too, but only because it goes with" in said


def test_what_is_asked_or_missing(why):
    assert why(lambda i, r: {"press": f"P{i % 3}", "a": r.gauss(0, 1), "b": r.gauss(0, 1)}).head == "Ask the user: which measurement do you mean? a, b."
    assert "lower with press P3" in why(lambda i, r: {k: v for k, v in tablets(i, r).items() if k != "blend"}).head
    assert "too few different values of" in why(tablets, n=30, y="hardness").head or "too few rows" in why(tablets, n=30, y="hardness").head
    with pytest.raises(duck.DataError, match='"why" has no "group"'):
        why(tablets, y="hardness", group="press")
