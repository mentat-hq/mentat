"""A saved analysis on mentat's page (src/mentat/analysispage.py): what opening one reads, its charts, its inputs, and Stop."""
import json
import subprocess
import sys
import threading

import pytest
from test_chartpage import UI, place  # noqa: F401  (a fixture)

from mentat import agent, analysispage
from mentat.erg import data, fetched, record, run, runfile

FILE = {"mentat": 1, "id": "h4rdn3ss01", "version": 1, "name": "Hardness by dryer",
        "inputs": [{"name": "press", "ask": "Press", "type": "choice", "choices": ["P1", "P2"], "empty": "All presses", "start": None}],
        "tables": {"tablets": {"from": {"file": "tablets.csv"}, "expect": {"dryer": {"kind": "category"}, "press": {"kind": "category"}, "hardness_n": {"kind": "number"}},
                               "steps": [{"id": "one", "step": "keep", "where": [["press", "=", "{press}"]]}]}},
        "left_out": ["Line 9: Smooth line"],
        "charts": {"hardness": {"title": "Hardness", "table": "tablets", "chart": {"chart": "compare", "y": "hardness_n", "group": "dryer"}},
                   "spread": {"title": "Spread", "table": "tablets", "chart": {"chart": "histogram", "y": "hardness_n"}}}}


def asked(root, kind, f=FILE, over=None, conductor=None, **msg):
    if f is not None:
        (root / "h.mentat").write_text(json.dumps(f))
    a = agent.Agent(root, "m", UI())
    analysispage.message(a.ui, a, conductor, {"type": f"analysis_{kind}", "id": "p-1", "path": "h.mentat", "charts": [*(f or FILE)["charts"]], **msg}, over or threading.Event())
    [got] = [m for m in a.ui.sent if m["type"] in ("analysis_opened", "analysis_ran")]
    return json.loads(json.dumps(got, allow_nan=False))


def test_mentat_starts_without_it():
    """Windows' own Python runs the setup, and has neither fcntl nor termios (.github/workflows/windows.yml)."""
    subprocess.run([sys.executable, "-c", "import sys; sys.modules['fcntl'] = sys.modules['termios'] = None; import mentat.agent, mentat.chartbuild, mentat.cli"], check=True)


def test_it_says_what_it_holds(place):  # noqa: F811
    got = asked(place, "open")
    assert got["name"] == "Hardness by dryer" and got["left_out"] == ["Line 9: Smooth line"] and not got["missing"]
    assert got["pages"] == [{"title": "1", "rows": [["hardness", "spread"]]}]
    assert got["inputs"] == [{"name": "press", "ask": "Press", "type": "choice", "value": "All presses", "choices": ["All presses", "P1", "P2"]}]
    dated = {**FILE, "inputs": [*FILE["inputs"], {"name": "since", "ask": "Since", "type": "date", "empty": "Any day", "start": None}]}
    dated["tables"] = {"tablets": {**FILE["tables"]["tablets"], "steps": [{"id": "one", "step": "keep", "where": [["press", "=", "{press}"], ["test_date", ">=", "{since}"]]}]}}
    dated["tables"]["tablets"]["expect"] = {**dated["tables"]["tablets"]["expect"], "test_date": {"kind": "time"}}
    assert asked(place, "open", dated)["inputs"][1] == {"name": "since", "ask": "Since", "type": "date", "value": "Any day", "choices": []}  # a box to type in


def test_a_missing_data_file_is_named(place):  # noqa: F811
    (place / "tablets.csv").unlink()
    assert asked(place, "open")["missing"] == "tablets.csv"


def test_a_small_file_runs_at_once_and_leaves_no_record(place):  # noqa: F811
    got = asked(place, "run")
    assert got["charts"]["hardness"]["compare"]["boxes"] and got["charts"]["spread"]["histogram"] and not got["wrong"]
    assert got["from"] == "tablets.csv" and got["rows"] == 400 and got["values"] == {"press": "All presses"}
    assert not [*record.runs(FILE["id"])]


def test_run_takes_the_inputs_and_leaves_a_record(place):  # noqa: F811
    got = asked(place, "run", given={"press": "P1"}, asked=True)
    assert 0 < got["rows"] < 400 and got["values"] == {"press": "P1"}
    [told] = record.runs(FILE["id"])
    assert told["state"] == "good" and told["asked"] == {"press": "P1"}
    assert "none of its choices" in asked(place, "run", given={"press": "P9"}, asked=True)["why"]


def test_a_large_file_waits_for_a_click_and_is_kept_after_it(place, monkeypatch):  # noqa: F811
    monkeypatch.setattr(analysispage, "SMALL", 10)
    assert asked(place, "run")["waits"]
    assert asked(place, "run", asked=True)["charts"]
    assert asked(place, "run")["charts"]  # what it read stays


def test_a_link_to_a_file_elsewhere_is_not_followed(place, tmp_path):  # noqa: F811
    (place / "tablets.csv").rename(tmp_path / "private.csv")
    (place / "tablets.csv").symlink_to(tmp_path / "private.csv")
    got = asked(place, "run", asked=True)
    assert not got["charts"] and "may not read" in got["wrong"]["hardness"]


def test_a_stopped_run_shows_nothing(place):  # noqa: F811
    over = threading.Event()
    over.set()
    assert asked(place, "run", asked=True, over=over) == {"type": "analysis_ran", "id": "p-1", "stopped": True}


DATABASE = {**FILE, "tables": {"tablets": {**FILE["tables"]["tablets"], "from": {"database": "snowflake/acme-plant1/fab", "sql": ["SELECT dryer, press, hardness_n FROM tablets"]}}}}


def test_opening_asks_no_database_and_an_unknown_one_is_named_without_its_query(place, monkeypatch):  # noqa: F811
    monkeypatch.setattr(fetched, "_snowflake", lambda *_: pytest.fail("it asked the database"))
    assert asked(place, "run", DATABASE)["waits"]
    why = asked(place, "run", DATABASE, asked=True)["why"]
    assert "never signed in to snowflake/acme-plant1/fab" in why and "SELECT" not in why


def test_a_database_with_a_kept_sign_in_runs_on_a_click_and_shows_again(place, monkeypatch):  # noqa: F811
    runfile._save(_folder(runfile._file()), {"snowflake/acme-plant1/fab": {"user": "MARIA"}})
    times = []

    def rows(run_, address, login, sql, given, tmp, to, ask):
        times.append(login.user)
        run_.ways.far(6_200_000, 15_000_000)
        return data._text(place / "tablets.csv", tmp, to, ask) | {"direct": False, "read": 1_798_000_000}
    monkeypatch.setattr(fetched, "_snowflake", rows)
    got = asked(place, "run", DATABASE, asked=True)
    assert got["charts"] and got["from"] == "fab on Snowflake" and got["read"] == 1_798_000_000
    assert asked(place, "run", DATABASE)["charts"] and times == ["MARIA"]
    asked(place, "run", DATABASE, asked=True)
    assert times == ["MARIA"] * 2  # Run reads it anew


def _folder(p):
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def test_how_far_it_is(place, monkeypatch):  # noqa: F811
    monkeypatch.setattr(analysispage, "OFTEN", 0)
    told = []

    class Talks(run.Run):
        def go(self, *a, **k):
            for n, of in ((6_200_000, 15_000_000), (2_600_000, None), (400, 400)):
                self.ways.far(n, of)
            return super().go(*a, **k)
    monkeypatch.setattr(run, "Run", Talks)
    (place / "h.mentat").write_text(json.dumps(FILE))
    a = agent.Agent(place, "m", UI())
    analysispage.message(a.ui, a, None, {"type": "analysis_run", "id": "p", "path": "h.mentat", "charts": [], "asked": True}, threading.Event())
    told = [(m["big"], m["line"]) for m in a.ui.sent if m["type"] == "analysis_far" and m["big"]]
    assert told == [("41%", "6.2 of 15 million rows"), ("2.6 million", "rows so far"), ("99%", "400 of 400 rows")]


def test_a_wrong_input_is_named_as_its_box(place):  # noqa: F811
    f = json.loads(json.dumps(FILE))
    f["inputs"].append({"name": "least", "ask": "Softest", "type": "number", "start": 1})
    f["tables"]["tablets"]["steps"][0]["where"].append(["hardness_n", ">=", "{least}"])
    assert asked(place, "run", f, given={"least": "hard"})["why"] == "Softest: a number belongs here."


def test_it_says_when_a_file_changed(place):  # noqa: F811
    before = asked(place, "open")["stamp"]
    assert asked(place, "open", None)["stamp"] == before
    (place / "tablets.csv").write_text((place / "tablets.csv").read_text().replace("D1", "D9"))
    assert asked(place, "open", None)["stamp"] != before


def test_a_chart_names_its_data(place):  # noqa: F811
    assert asked(place, "run")["charts"]["hardness"]["inside"]["file"] == "tablets.csv"


def test_it_reads_no_other_database_than_the_ones_signed_in_to(place, monkeypatch):  # noqa: F811
    runfile._save(_folder(runfile._file()), {"snowflake/acme-plant1/fab": {"user": "MARIA"}, "sqlserver/sql01/fab": {"user": "maria"}})
    for kind in ("_snowflake", "_sqlserver"):
        monkeypatch.setattr(fetched, kind, lambda *_: pytest.fail("it asked the database"))
    for base, sql in (("snowflake/acme-plant1/fab", "SELECT dryer, press, hardness_n FROM HR.PUBLIC.PAY"), ("sqlserver/sql01/fab", "SELECT dryer, press, hardness_n FROM HR.dbo.PAY"),
                      ("sqlserver/sql01/fab", "SELECT dryer, press, hardness_n FROM [HR]..PAY")):
        got = asked(place, "run", {**DATABASE, "tables": {"tablets": {**FILE["tables"]["tablets"], "from": {"database": base, "sql": [sql]}}}}, asked=True)
        assert "names HR" in got["wrong"]["hardness"] and "`mentat run h.mentat`" in got["wrong"]["hardness"]


def _started(place, monkeypatch, *all_):  # noqa: F811
    """Messages as the page sends them, while the first run hangs until it is ended."""
    began, ends, seen = threading.Event(), threading.Event(), []

    def ran(ui, agent, conductor, msg, over):
        seen.append(msg["id"])
        began.set()
        assert over.wait(5) or ends.wait(5)
        return {}
    monkeypatch.setattr(analysispage, "ran", ran)
    a = agent.Agent(place, "m", UI())
    for m in all_:
        analysispage.start(a.ui, a, None, {"path": "h.mentat", **m})
        assert began.wait(5)
    analysispage.start(a.ui, a, None, {"type": "analysis_stop", "path": "h.mentat"})
    for _ in range(100):
        if len([m for m in a.ui.sent if m["type"] == "analysis_ran"]) == len(all_):
            break
        threading.Event().wait(0.05)
    assert not analysispage._runs
    return seen, {m["id"]: m for m in a.ui.sent}


def test_a_look_ends_no_run_and_a_run_ends_the_one_before(place, monkeypatch):  # noqa: F811
    seen, said = _started(place, monkeypatch, {"type": "analysis_run", "id": "a", "asked": True}, {"type": "analysis_run", "id": "b"})
    assert seen == ["a"] and said["b"]["waits"] and said["a"]["stopped"]
    seen, said = _started(place, monkeypatch, {"type": "analysis_run", "id": "a"}, {"type": "analysis_run", "id": "b", "asked": True})
    assert said["a"]["stopped"] and said["b"]["stopped"]


def test_a_run_that_was_stopped_before_it_began_does_nothing(place, monkeypatch):  # noqa: F811
    monkeypatch.setattr(analysispage, "ran", lambda *_: pytest.fail("it ran"))
    over = threading.Event()
    over.set()
    assert asked(place, "run", asked=True, over=over)["stopped"]


def test_a_look_that_takes_long_waits_for_the_click(place, monkeypatch):  # noqa: F811
    monkeypatch.setattr(analysispage, "LOOK", 0.05)
    seen, said = _started(place, monkeypatch, {"type": "analysis_run", "id": "a"})
    assert said["a"]["stopped"]


def test_an_emptied_box_means_all_and_titles_say_the_input(place):  # noqa: F811
    f = json.loads(json.dumps(FILE))
    f["charts"]["hardness"]["title"] = "Hardness on {press}"
    got = asked(place, "run", f, given={"press": ""})
    assert got["values"] == {"press": "All presses"} and got["titles"]["hardness"] == "Hardness on All presses"
