"""A change to a mentat file touches the part it names and what goes with it, or nothing (src/mentat/erg/change.py)."""
import copy
import json
from pathlib import Path

import pytest

from mentat.erg.analysis import Bad, Walk, check, meaning
from mentat.erg.change import change

FIXTURES = Path(__file__).parent / "fixtures" / "analysis"
BIG, OVEN = (json.loads((FIXTURES / f"{n}.mentat").read_text()) for n in ("big", "oven-queue"))


def put(at, to, **more):
    return {"do": "set", "at": at, "to": to, **more}


def drop(at, **more):
    return {"do": "remove", "at": at, **more}


def flat(x, at=""):
    """Every single value by its path; things in a list of named ones go by their names."""
    if isinstance(x, dict) and x:
        return {k: v for key, one in x.items() for k, v in flat(one, f"{at}/{key}").items()}
    if isinstance(x, list) and x and all(isinstance(o, dict) for o in x):
        return {k: v for o in x for k, v in flat(o, f"{at}/{o.get('id', o.get('name'))}").items()}
    return {at: json.dumps(x)}


def differs(a, b):
    """The parts that aren't the same, two names deep (a table's steps four)."""
    a, b = flat(a), flat(b)
    keys = [k.split("/")[1:] for k in {*a, *b} if a.get(k) != b.get(k)]
    return {"/".join(k[:4 if k[0] == "tables" and k[2:3] == ["steps"] else 2]) for k in keys}


PRESSURE = {"title": "Pressure and yield", "table": "all", "chart": {"chart": "scatter", "x": "pressure", "y": "yield_pct"}}
TOOL = {"ask": "Tool", "type": "choice", "choices": ["ETCH01", "ETCH02"], "empty": "All tools", "start": None}
ONLY = {"step": "keep", "where": [["tool", "=", "{part}"]]}
RIGHT = [  # what is asked, and the only parts that may differ
    ("a field of a chart", put("charts/temp_yield/chart/group", "tool"), {"charts/temp_yield"}),
    ("a new chart on a page", put("charts/pressure_yield", PRESSURE, page="process"), {"charts/pressure_yield", "pages/process"}),
    ("a new step", put("tables/all/steps/off", {"step": "add", "column": "nm_off", "as": "abs([nm_mean] - 100)"}, after="nm"), {"tables/all/steps/off"}),
    ("a field of a step", put("tables/all/steps/rolling/over", 20), {"tables/all/steps/rolling"}),
    ("a chart goes", drop("charts/wait"), {"charts/wait", "pages/process"}), ("an unused step goes", [drop("charts/wait"), drop("tables/all/steps/wait")], {"charts/wait", "pages/process", "tables/all/steps/wait"}),
    ("the same, the other way around", [drop("tables/all/steps/wait"), drop("charts/wait")], {"charts/wait", "pages/process", "tables/all/steps/wait"}),
    ("a start value", put("inputs/since/start", "today-60d"), {"inputs/since"}), ("an input and its use", [put("inputs/part", TOOL), put("tables/all/steps/only", ONLY, after="old")], {"inputs/part", "tables/all/steps/only"}),
    ("a limit", put("limits/all/nm_mean/high", 104), {"limits/all"}), ("a limit of a new table", put("limits/by_lot/lot_yield", {"low": 80}), {"limits/by_lot"}), ("a filter", put("filters/pressure", {"table": "all", "column": "pressure", "as": "range"}), {"filters/pressure"}),
    ("a label where there are none", put("tables/all/labels/etch_temp", "Etch temperature (C)"), {"tables/all"}), ("a table with a chart", [put("tables/slow", {"from": {"table": "all"}}), put("tables/slow/steps/a", {"step": "keep", "where": [["wait_days", ">", 2]]}),
     put("charts/slow", PRESSURE | {"table": "slow"}, page="process")], {"tables/slow", "tables/slow/steps/a", "charts/slow", "pages/process"}), ("the name", put("name", "Etch"), {"name"}),
    ("a chart without its source's old name", [put("charts/lots/table", "lot_process"), put("charts/lots/chart/y", "lot_nm")], {"charts/lots"}),
    ("a new column in place of an old one", [put("charts/wait/chart/y", "nm_sd"), drop("tables/all/steps/wait")], {"charts/wait", "tables/all/steps/wait"})]


@pytest.mark.parametrize(("wanted", "parts"), [r[1:] for r in RIGHT], ids=[r[0] for r in RIGHT])
def test_a_change_touches_only_its_part(wanted, parts):
    before, asked = copy.deepcopy(BIG), copy.deepcopy(wanted)
    new = change(BIG, wanted)
    check(new)
    assert differs(BIG, new) == parts
    assert (BIG, wanted) == (before, asked)  # what came in stays as it was


WRONG = [
    ("a table in use", drop("tables/sensors"), ["Without tables/sensors", "tables/all/steps/sensors", "filters/temp", "charts/temp_yield", '"users": true']), ("a step in use", drop("tables/all/steps/yield"), ["limits/all/yield_pct", "charts/yield_by_tool"]),
    ("an old name", put("charts/lots/table", "wafer_list"), ["no table wafer_list"]), ("an input without a use", put("inputs/part", TOOL), ["used nowhere"]),
    ("a use without its input", put("tables/all/steps/only", ONLY), ["no input part"]), ("a wrong column", put("tables/sites/steps/bad/where", [["nmm", ">", 500]]), ["Did you mean nm?"]), ("a chart's name", {"do": "rename", "at": "charts/lots", "to": "last_lots"}, ["has a title"]),
    ("a source's column", {"do": "rename", "at": "tables/all/columns/tool", "to": "machine"}, ["labels/tool"]), ("a name that is taken", {"do": "rename", "at": "tables/all", "to": "sites"}, ["already a table"]), ("a column's name that is taken", {"do": "rename", "at": "tables/by_lot/columns/lot_yield", "to": "wafers"}, ["already a column"]),
    ("a column named like a later one", {"do": "rename", "at": "tables/all/columns/yield_pct", "to": "yield_rolling"}, ["already a column"]), ("a name with a capital", {"do": "rename", "at": "tables/all", "to": "All"}, ["small letters"]), ("an id", put("pages/yield/id", "x"), ["this name stays"]),
    ("the version", put("version", 7), ["can't be changed"]), ("where it came from", drop("came_from"), ["can't be changed"]), ("a part nobody knows", put("rows", []), ["can't be changed"]), ("a full page", put("charts/x", PRESSURE, page="yield"), ["is full"]), ("a page that isn't there", put("charts/x", PRESSURE, page="yeild"), ["Did you mean yield?"]),
    ("a page for an old chart", put("charts/lots", PRESSURE, page="process"), ["for a new chart"]), ("after for an old step", put("tables/all/steps/nm", {}, after="old"), ["use move"]), ("after what isn't there", put("filters/x", {"table": "all", "column": "pressure", "as": "range"}, after="tol"), ["Did you mean tool?"]),
    ("a place in a plain list", put("tables/all/steps/rolling/along/0", "lot"), ["Set all of it"]), ("a chart's order", {"do": "move", "at": "charts/lots", "after": None}, ["have an order"]), ("something that isn't there", drop("charts/lot"), ["Did you mean lots?"]), ("a needed part", drop("charts/lots/title"), ['"title" is missing']),
    ("a page with charts", drop("pages/tools"), ["charts/tool_yield"]), ("no path", put("", 1), ["path of names"]), ("an odd path", put("charts//title", 1), ["path of names"]), ("a word too many", put("name", "x", why="so"), ['no "why"']), ("no value", {"do": "set", "at": "name"}, ['needs "to"']),
    ("another verb", {"do": "run", "at": "name"}, ["set, remove, rename or move"]), ("no change", [], ["1 to 20"]), ("text", "remove all", ["is an object"]), ("a step before what it needs", {"do": "move", "at": "tables/all/steps/rolling", "after": None}, ["no column"]),
    ("a removal in a list that breaks something", [put("name", "x"), drop("tables/all/steps/wait")], ["Without tables/all/steps/wait", "charts/wait"]), ("another fault beside a removal", [put("charts/lots/chart/y", "x"), drop("charts/wait")], ["charts/lots", "no column"]),
    ("a removal with users halfway", [put("inputs/part", TOOL), drop("tables/sensors", users=True)], ["first in the list"]), ("a password", put("name", "Pwd=hunter2"), ["password"]), ("a list in a list", [[put("name", "x")]], ["is an object"])]


@pytest.mark.parametrize(("wanted", "says"), [w[1:] for w in WRONG], ids=[w[0] for w in WRONG])
def test_a_change_that_does_not_fit_is_refused(wanted, says):
    before = copy.deepcopy(BIG)
    with pytest.raises(Bad) as e:
        change(BIG, wanted)
    assert all(s in str(e.value) for s in says), str(e.value)
    assert BIG == before


def test_an_input_that_nothing_uses_any_more_goes_only_when_asked():
    f = change(BIG, put("charts/lots/title", "Last lots"))  # the step is now the only one that uses {roll}
    with pytest.raises(Bad, match=r"nothing uses inputs/roll any more"):
        change(f, drop("tables/by_lot/steps/recent"))
    new = change(f, drop("tables/by_lot/steps/recent", users=True))
    assert differs(f, new) == {"tables/by_lot/steps/recent", "inputs/roll"}


def test_removing_with_users_takes_those_and_no_others():
    new = change(BIG, drop("tables/all/steps/yield", users=True))
    assert "nm_mean" in new["limits"]["all"] and "yield_pct" not in new["limits"]["all"]
    assert set(new["charts"]) >= {"wait", "nm_by_tool", "temp_by_tool"} and "yield_by_tool" not in new["charts"]
    gone = change(BIG, drop("tables/sensors", users=True))
    assert "sensors" not in gone["links"]["wafer"]["columns"] and "temp" not in {s["id"] for s in gone["filters"]} and gone["tables"]["sites"] == BIG["tables"]["sites"]


def test_a_renamed_column_is_followed_through_tables():
    new = change(BIG, {"do": "rename", "at": "tables/all/columns/yield_pct", "to": "yield"})
    assert "yield_pct" not in json.dumps(new) and new["limits"]["all"]["yield"] == {"low": 80} and list(new["tables"]["by_lot"]["steps"][0]["columns"].values())[1] == ["mean", "yield"]
    assert new["tables"]["all"]["steps"][1]["column"] == "yield" and new["charts"]["hot_yield"]["chart"]["y"] == "yield"
    assert change(new, {"do": "rename", "at": "tables/hot/columns/yield", "to": "yield_pct"}) == BIG  # back, by way of a table made from it
    nm = change(BIG, {"do": "rename", "at": "tables/nm_by_wafer/columns/nm_mean", "to": "thick"})
    assert nm["tables"]["all"]["steps"][3]["take"] == ["thick", "nm_sd"] and nm["charts"]["nm_yield"]["chart"]["x"] == "thick"


@pytest.mark.parametrize(("f", "at", "to"), [(BIG, "tables/all", "wafer_list"), (BIG, "inputs/since", "start"), (BIG, "inputs/roll", "how_many"), (BIG, "tables/sites/columns/nm", "thick"), (BIG, "tables/sites/columns/site", "place"), (OVEN, "inputs/slow", "late"), (OVEN, "tables/runs/columns/wait_days", "queue"),
                                                 (OVEN, "tables/runs/columns/family", "kin"), (OVEN, "tables/per_group/columns/boards", "plates"), (OVEN, "tables/by_oven", "ovens"), (OVEN, "tables/by_oven/columns/slow", "late_ones")])
def test_a_new_name_and_back_is_the_same_file(f, at, to):
    new = change(f, {"do": "rename", "at": at, "to": to})
    *way, old = at.split("/")
    names = {**dict.fromkeys(Walk(new).cols), **Walk(new).inputs} if len(way) == 1 else Walk(new).cols[way[1]]
    assert to in names and old not in names
    assert json.dumps(change(new, {"do": "rename", "at": "/".join([*way, to]), "to": old})) == json.dumps(f)  # the order too


def test_both_sides_of_an_append_are_renamed_together():
    old = {"step": "add", "column": "share", "as": "[good_dies] / [total_dies]"}
    f = change(BIG, [put("tables/old_wafers/steps/s", old), put("tables/wafers/steps/s", old)])
    one = [{"do": "rename", "at": f"tables/{t}/columns/share", "to": "part"} for t in ("wafers", "old_wafers")]
    with pytest.raises(Bad, match="same columns"):
        change(f, one[0])
    new = change(f, one)
    assert "share" not in json.dumps(new) and "part" in Walk(new).cols["all"]


def test_renaming_the_same_column_twice_in_one_list_is_refused():
    old = {"step": "add", "column": "share", "as": "[good_dies] / [total_dies]"}
    f = change(BIG, [put("tables/old_wafers/steps/s", old), put("tables/wafers/steps/s", old)])
    twice = [{"do": "rename", "at": "tables/wafers/columns/share", "to": to} for to in ("part", "other")]
    with pytest.raises(Bad, match="no column share any more"):
        change(f, twice)
    with pytest.raises(Bad, match="no column share any more"):
        change(f, [twice[0], {"do": "rename", "at": "tables/wafers", "to": "w2"}, {"do": "rename", "at": "tables/all/columns/share", "to": "other"}])
    grp = lambda: {"step": "group", "by": ["wafer_id", "lot", "tool", "finished", "good_dies", "total_dies"], "columns": {"share": ["count"]}}
    g = change(BIG, [put("tables/old_wafers/steps/s", grp()), put("tables/wafers/steps/s", grp())])
    with pytest.raises(Bad, match="no column share any more"):
        change(g, twice)
    with pytest.raises(Bad, match="no column boards any more"):
        change(OVEN, [{"do": "rename", "at": "tables/per_group/columns/boards", "to": to} for to in ("place", "other")])


def test_the_zone_does_not_take_tables_along():
    for users in (False, True):
        with pytest.raises(Bad, match='the file needs "zone"'):
            change(BIG, drop("zone", users=users))
        with pytest.raises(Bad) as e:
            change(BIG, drop("tables/old_wafers/expect/finished/zone", users=users))
        assert "zone" in str(e.value) and "Without" not in str(e.value)


def test_a_file_of_the_wrong_shape_is_refused():
    with pytest.raises(Bad):
        change({"inputs": [1]}, put("name", "x"))


def test_a_name_in_quotes_stays():
    f = change(OVEN, put("tables/runs/steps/place/as", "join('[family] ', [family])"))
    assert change(f, {"do": "rename", "at": "tables/runs/columns/family", "to": "kin"})["tables"]["runs"]["steps"][1]["as"] == "join('[family] ', [kin])"


def test_the_order_of_things():
    ids = lambda f: [p["id"] for p in f["pages"]]
    assert ids(change(BIG, {"do": "move", "at": "pages/lots", "after": None})) == ["lots", "yield", "process", "tools", "thickness", "newest"]
    assert ids(change(BIG, {"do": "move", "at": "pages/yield", "after": "tools"})) == ["process", "tools", "yield", "lots", "thickness", "newest"]
    assert [s["id"] for s in change(BIG, put("filters/p", {"table": "all", "column": "pressure", "as": "range"}, after=None))["filters"]][0] == "p"
    assert meaning(change(BIG, {"do": "move", "at": "filters/temp", "after": None})) == meaning(BIG)


def test_a_list_that_lays_out_the_page_of_its_new_chart_itself():
    chart, row = put("charts/slow", PRESSURE), ["pressure_spread", "slow"]
    page = next(p for p in BIG["pages"] if p["id"] == "process")
    whole = put("pages/process", page | {"rows": [row, ["nm_by_tool", "nm_by_site", "wait"], ["temp_by_tool"]]})
    for rows in (put("pages/process/rows", whole["to"]["rows"]), whole):
        for changes in ([chart, rows], [rows, chart]):
            new = change(BIG, changes)
            assert [p["id"] for p in new["pages"] if any("slow" in r for r in p["rows"])] == ["process"]
    titled = change(BIG, [chart, put("pages/process/title", "slow")])  # a title is no place
    assert "slow" in titled["pages"][-1]["rows"][-1]


def test_a_list_that_sets_all_pages_for_its_new_chart():
    full = change(BIG, [put("pages/process/rows", [["pressure_spread", "nm_by_tool"], ["nm_by_site"]]), put("pages/newest/rows", [["hot_yield", "hot_tool", "new_yield"], ["new_temp", "wait", "temp_by_tool"]])])
    pages = [p | {"rows": [*p["rows"], ["slow"]]} if p["id"] == "process" else p for p in full["pages"]]
    for changes in ([put("charts/slow", PRESSURE), put("pages", pages)], [put("pages", pages), put("charts/slow", PRESSURE)]):
        new = change(full, changes)
        assert [p["id"] for p in new["pages"] if any("slow" in r for r in p["rows"])] == ["process"]
