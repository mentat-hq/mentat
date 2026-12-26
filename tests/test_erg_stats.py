"""The statistics against results from SciPy 1.18 (tails; the tiny ones by integrating finely), pingouin and statsmodels (tests), on R's PlantGrowth numbers."""
import math

import pytest

from mentat.erg import stats

PLANTS = {
    "ctrl": [4.17, 5.58, 5.18, 6.11, 4.50, 4.61, 5.17, 4.53, 5.33, 5.14],
    "trt1": [4.81, 4.17, 4.41, 3.59, 5.87, 3.83, 6.03, 4.89, 4.32, 4.69],
    "trt2": [6.31, 5.12, 5.54, 5.50, 5.37, 5.29, 4.92, 6.15, 5.80, 5.26],
}


def summary(v):
    m = sum(v) / len(v)
    return len(v), m, sum((x - m) ** 2 for x in v) / (len(v) - 1)


@pytest.mark.parametrize("q, k, df, p", [
    (3.5, 3, 10, 0.07710331), (1, 2, 2, 0.55278640), (5, 4, 2, 0.17121893), (3, 20, 30, 0.82192725), (4.2, 6, 57, 0.04742436),
    (8, 5, 9, 0.00216023), (2.5, 3, 1000, 0.18103472), (6, 50, 500, 0.02215078),
    (34, 200, 1.5, 0.057), (120, 100, 1, 0.033), (1000, 5, 1, 0.00185582), (12, 50, 30, 1.7e-6), (12, 2, 1e6, 2.1e-17),
    (20, 3, 2, 0.00905172),
    (5.2, 20, 5, 0.25303177), (12, 8, 4, 0.00864801), (4.5, 2, 3, 0.05001788), (9, 10, 3, 0.05728667)])
def test_range(q, k, df, p):
    assert stats.range_tail(q, k, df) == pytest.approx(p, rel=2e-3 if p > 1e-3 and k < 100 else 0.04)


@pytest.mark.parametrize("f, a, b, p", [
    (4.8461, 2, 27, 0.0159098162), (1, 1, 1, 0.5), (300, 3, 2000, 8.53137740e-161), (0.01, 5, 9, 0.9999583219), (2.2, 7.5, 33.3, 0.0561817992),
    (1.01, 40, 1e6, 0.4525864281), (60, 1, 8, 5.50450717e-05)])
def test_f(f, a, b, p):
    assert stats.f_tail(f, a, b) == pytest.approx(p, rel=1e-7)


def test_t():
    assert stats.t_tail(-2.1, 18) == pytest.approx(0.0500904057, rel=1e-7)
    assert stats.t_tail(12, 1) == pytest.approx(0.0529293521, rel=1e-7)


def test_welch_and_games_howell():
    g = stats.welch({k: summary(v) for k, v in PLANTS.items()})
    assert (g.f, g.df[0], g.df[1], g.p, g.share) == pytest.approx((5.18097241, 2, 17.1284186, 0.0173928215, 0.264148297))
    assert [g.pair(*p).p for p in (("ctrl", "trt1"), ("ctrl", "trt2"), ("trt1", "trt2"))] == pytest.approx([0.47455492, 0.11288918, 0.02370345], rel=1e-3)
    assert g.pair("trt2", "trt1").gap == pytest.approx(0.865) and g.pair("trt1", "trt2").df == pytest.approx(14.1035691)
    assert g.letters() == {"trt2": "A", "ctrl": "AB", "trt1": "B"}


def test_blocks_and_tukey():
    g = stats.blocks(PLANTS)
    assert (g.f, g.p) == pytest.approx((3.651706, 0.046649), rel=1e-5) and g.df == (2, 18)
    assert g.pair("trt1", "trt2").p == pytest.approx(0.03766636, rel=1e-3)
    assert g.span("trt2", "trt1") == pytest.approx((0.865 - 0.81963462, 0.865 + 0.81963462), abs=1e-3)


def test_changes_between_batches():
    cells = {(k, str(i)): summary(v[i::2]) for k, v in PLANTS.items() for i in range(2)}
    f, df, p = stats.changes(cells)
    assert (f, p) == pytest.approx((2.535024, 0.100273), rel=1e-5) and df == (2, 24)
    cells = {(g, b): (n, m, 1.0) for g, b, n, m in ((0, 0, 5, 1.0), (0, 1, 500, 2.0), (0, 2, 40, 1.5), (1, 0, 300, 1.2), (1, 1, 7, 2.9), (1, 2, 60, 1.4))}
    assert stats.changes(cells)[0] == pytest.approx(2.6930752233158337, rel=1e-6)
    cells = {(g, b): (777, 350.1 + i * 3e-12, 0.0) for i, (g, b) in enumerate((g, b) for g in 'ab' for b in 'xy')}
    assert stats.changes(cells)[2] > 0.9
    del cells["a", "x"]
    assert stats.changes(cells) is None


def test_line():
    n, _, vx = summary(PLANTS["ctrl"])
    vy = summary(PLANTS["trt2"])[2]
    one = stats.line(n, math.sqrt(vx), math.sqrt(vy), -0.4674266962)
    assert (one.slope, one.p) == pytest.approx((-0.3547824155, 0.1731439435))
    assert one.high - one.slope == pytest.approx(0.5470557234, rel=1e-3)
    assert stats.line(5, 1, 2, 1.0).p == 0


def test_groups_without_spread():
    g = stats.welch({"a": (5, 1.0, 0.0), "b": (5, 2.0, 0.0), "c": (5, 1.0, 0.1)})
    assert g.pair("a", "b").p < 1e-6 and g.pair("a", "c").p > 0.9
    same = stats.welch({"a": (5, 1.0, 0.0), "b": (5, 1.0, 0.0)})
    assert same.p == 1 and same.letters() == {}
    summed = stats.welch({"a": (777, 350.1000000000031, 0.0), "b": (1000, 350.0999999999972, 0.0)})
    assert summed.p > 0.5 and stats.welch({"a": (777, 350.1, 0.0), "b": (1000, 350.2, 0.0)}).p < 1e-6
    flat = stats.blocks({"a": [1.0, 2.0], "b": [1.0, 2.0]})
    assert flat.p == 1 and flat.share is None and flat.pair("a", "b").p == 1
    with pytest.raises(ValueError):
        stats.welch({"a": (1, 1.0, 0.0), "b": (5, 1.0, 0.1)})


def test_twenty_groups_are_quick_and_lettered():
    import time
    start = time.monotonic()
    g = stats.welch({f"t{i:02}": (30, i // 5 * 10.0, 1.0) for i in range(20)})
    letters = g.letters()
    assert [letters[f"t{i:02}"] for i in (19, 14, 9, 4)] == ["A", "B", "C", "D"] and time.monotonic() - start < 15
    many = stats.blocks({f"t{i}": [i / 10, i / 10 + 1, i / 10 - 1 + i % 3 / 9] for i in range(120)})
    assert many.p < 0.05 and many.letters() is None


def test_a_mean_with_few_readings_in_one_category_is_known_less_well():
    """statsmodels' fitted means of these cells, their errors scaled to the spread inside the cells."""
    n = {("a", "x"): 3, ("a", "y"): 9, ("a", "z"): 2, ("b", "x"): 7, ("b", "y"): 2, ("b", "z"): 5, ("c", "x"): 1, ("c", "y"): 4, ("c", "z"): 8}
    found = stats.inside({at: (k, 0.0, 4.0 if k > 1 else 0.0) for at, k in n.items()})
    assert [found.errors[g][0] / found.errors["a"][0] for g in "bc"] == pytest.approx([0.52463908 / 0.54577361, 0.5658443 / 0.54577361])
    two = stats.inside({("a", "x"): (25, 13, 1.0), ("a", "y"): (1, 105, 0.0), ("b", "x"): (1, 9, 0.0), ("b", "y"): (25, 101, 1.0)})
    assert two.errors["a"][0] == pytest.approx(0.3863, abs=1e-4)  # the root of 1/26 would be 0.2


def test_two_way_with_the_spread_inside_the_cells():
    """Unequal counts, against statsmodels' type II table and SciPy's studentized range."""
    cells = {("A", "day"): [8.78, 10.38, 10.99], ("B", "day"): [10.69, 9.87, 11.13, 11.68], ("C", "day"): [10.7, 8.38], ("A", "night"): [10.71, 12.71, 12.47, 13.53],
             ("B", "night"): [14.18, 13.1], ("C", "night"): [11.33, 14.17, 11.31, 10.82, 10.46]}
    found = stats.inside({at: summary(v) for at, v in cells.items()})
    assert (found.f, found.df, found.p) == (pytest.approx(2.745754, rel=1e-6), (2, 14), pytest.approx(0.098623, rel=1e-4))
    b_a, c_b = found.pair("B", "A"), found.pair("C", "B")
    assert (b_a.gap, b_a.error, b_a.p) == (pytest.approx(0.9743465), pytest.approx(0.6873126), pytest.approx(0.3589171, rel=1e-5))
    assert (c_b.gap, c_b.error, c_b.p) == (pytest.approx(-1.6570973), pytest.approx(0.7080723), pytest.approx(0.0827378, rel=1e-5))
    assert stats.inside({at: (1, v[0], 0.0) for at, v in cells.items()}) is None


def test_one_way_with_a_shared_spread():
    """Against SciPy's f_oneway and tukey_hsd."""
    found = stats.pooled({"A": summary([5.1, 5.9, 6.4]), "B": summary([7.0, 7.7]), "C": summary([5.0, 4.1, 4.9, 5.5])})
    assert (found.f, found.p) == (pytest.approx(11.6272189), pytest.approx(0.00862737, rel=1e-6))
    assert [found.pair(*p).p for p in ("AB", "AC", "BC")] == [pytest.approx(0.06463101, rel=1e-5), pytest.approx(0.1831893, rel=1e-5), pytest.approx(0.00705252, rel=1e-5)]
    assert found.reach("A") == pytest.approx(2.4469119 * (2.1125 / 6 / 3) ** 0.5, rel=1e-3)  # t for 6 degrees of freedom
