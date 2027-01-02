"""A saved analysis on mentat's page (src/mentat/analysispage.py): what opening one reads, its charts, its inputs, and Stop."""
import json
import subprocess
import sys
import threading

import pytest
from test_chartpage import UI, place  # noqa: F401  (a fixture)

from mentat import agent, analysispage
from mentat.erg import data, fetched, record, run, runfile, snowflake, sqlserver

FILE = {"mentat": 1, "id": "h4rdn3ss01", "version": 1, "name": "Hardness by dryer",
        "inputs": [{"name": "press", "ask": "Press", "type": "choice", "choices": ["P1", "P2"], "empty": "All presses", "start": None}],
        "tables": {"tablets": {"from": {"file": "tablets.csv"}, "expect": {"dryer": {"kind": "category"}, "press": {"kind": "category"}, "hardness_n": {"kind": "number"}},
                               "steps": [{"id": "one", "step": "keep", "where": [["press", "=", "{press}"]]}]}},
        "left_out": ["Line 9: Smooth line"],
        "charts": {"hardness": {"title": "Hardness", "table": "tablets", "chart": {"chart": "compare", "y": "hardness_n", "group": "dryer"}},
                   "spread": {"title": "Spread", "table": "tablets", "chart": {"chart": "histogram", "y": "hardness_n"}}}}


def asked(root, kind, f=FILE, over=None, conductor=None, told=None, **msg):
    if f is not None:
        (root / "h.mentat").write_text(json.dumps(f))
    a = agent.Agent(root, "m", UI())
    analysispage.message(a.ui, a, conductor, {"type": f"analysis_{kind}", "id": "p-1", "path": "h.mentat", "charts": [*(f or FILE)["charts"]], **msg}, over or threading.Event())
    if told is not None:
        told += [m["signed"] for m in a.ui.sent if "signed" in m]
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


MINE = "snowflake/acme-plant1/fab"


def test_opening_asks_no_database_and_a_first_sign_in_to_a_sql_server_takes_a_terminal(place, monkeypatch):  # noqa: F811
    monkeypatch.setattr(fetched, "_snowflake", lambda *_: pytest.fail("it asked the database"))
    assert asked(place, "run", DATABASE)["waits"]
    server = {**DATABASE, "tables": {"tablets": {**DATABASE["tables"]["tablets"], "from": {"database": "sqlserver/sql01/fab", "sql": ["SELECT dryer, press, hardness_n FROM tablets"]}}}}
    why = asked(place, "run", server, asked=True)["why"]
    assert "never signed in to sqlserver/sql01/fab" in why and "`mentat run h.mentat`" in why


def test_a_database_with_a_kept_sign_in_runs_on_a_click_and_shows_again(place, monkeypatch):  # noqa: F811
    runfile._save(_folder(runfile._file()), {"snowflake/acme-plant1/fab": {"user": "MARIA"}})
    times = []

    def rows(run_, address, login, sql, given, tmp, to, ask):
        times.append(login.user)
        run_.ways.far(6_200_000, 15_000_000)
        return data._text(place / "tablets.csv", tmp, to, ask) | {"direct": False, "read": 1_798_000_000}
    monkeypatch.setattr(fetched, "_snowflake", rows)
    yes = {"database": MINE, "mark": asked(place, "run", DATABASE, asked=True)["sign"]["mark"]}
    got = asked(place, "run", DATABASE, asked=True, sign=[yes])
    assert got["charts"] and got["from"] == "fab on Snowflake" and got["read"] == 1_798_000_000
    assert asked(place, "run", DATABASE)["charts"] and times == ["MARIA"]
    asked(place, "run", DATABASE, asked=True)
    assert times == ["MARIA"] * 2  # Run reads it anew


def test_a_list_says_which_of_its_values_gave_no_rows(place, monkeypatch):  # noqa: F811
    runfile._save(_folder(runfile._file()), {MINE: {"user": "MARIA"}})
    monkeypatch.setattr(fetched, "_snowflake", lambda run_, address, login, sql, given, tmp, to, ask: data._text(place / "tablets.csv", tmp, to, ask) | {"direct": False, "read": 1_798_000_000})
    f = json.loads(json.dumps(DATABASE).replace("FROM tablets", "FROM tablets WHERE press IN ({presses})"))
    f |= {"mentat": 4, "inputs": [{"name": "presses", "ask": "Presses", "type": "list", "start": ["P1"]}]}
    f["tables"]["tablets"]["steps"] = []
    yes = lambda: {"database": MINE, "mark": asked(place, "run", f, asked=True)["sign"]["mark"]}
    got = asked(place, "run", f, asked=True, given={"presses": "P9\nP1, p2, P3; P4"}, sign=[yes()])
    assert got["values"] == {"presses": "P9, P1, p2, P3, P4"} and got["empty"] == {"presses": ["P9"]}
    assert asked(place, "run", f, asked=True, given={"presses": "P1, P9"})["empty"] == {}  # the result has others too: it isn't the column that the server compared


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


def test_each_chart_names_its_own_files(place):  # noqa: F811
    (place / "one.csv").write_text("dryer,extra\nD1,7\nD2,8\n")
    kinds = {"dryer": {"kind": "category"}, "extra": {"kind": "number"}}
    of = lambda table: {"title": table, "table": table, "chart": {"chart": "histogram", "y": "extra"}}
    f = {**FILE, "links": {"by_dryer": {"columns": {"both": ["dryer"], "notes": ["dryer"]}}},
         "tables": {**FILE["tables"], "notes": {"from": {"file": "one.csv"}, "expect": kinds},
                    "both": {"from": {"table": "tablets"}, "steps": [{"id": "j", "step": "join", "with": "notes", "link": "by_dryer", "take": ["extra"], "unmatched": "drop"}]}},
         "charts": {"hardness": FILE["charts"]["hardness"], "notes": of("notes"), "both": of("both")}}
    got = asked(place, "run", f, asked=True)
    assert {n: c["inside"]["file"] for n, c in got["charts"].items()} == {"hardness": "tablets.csv", "notes": "one.csv", "both": "tablets.csv and one.csv"}
    assert got["from"] == "tablets.csv and one.csv"
    assert asked(place, "run", f, charts=["notes"])["from"] == "one.csv"


def test_of_two_reads_from_one_database_the_older_is_told(place, monkeypatch):  # noqa: F811
    runfile._save(_folder(runfile._file()), {MINE: {"user": "MARIA"}})
    monkeypatch.setattr(fetched, "_snowflake", lambda run_, address, login, sql, given, tmp, to, ask: data._text(place / "tablets.csv", tmp, to, ask) | {"direct": False, "read": 2000 if "1 = 1" in sql else 1000})
    table = lambda more: {"from": {"database": MINE, "sql": ["SELECT hardness_n FROM tablets" + more]}, "expect": {"hardness_n": {"kind": "number"}}}
    of = lambda name: {"title": name, "table": name, "chart": {"chart": "histogram", "y": "hardness_n"}}
    f = {"mentat": 1, "id": "db0rd3r001", "version": 1, "name": "Two reads", "tables": {"old": table(""), "new": table(" WHERE 1 = 1")}, "charts": {"old": of("old"), "new": of("new")}}
    run.Run(place, agent.Agent(place, "m", UI()).ws._data_copies(), ways=fetched.Ways(lambda _: snowflake.Login(user="MARIA"))).go(f)  # both are kept now
    assert asked(place, "run", f)["read"] == 1000
    assert asked(place, "run", f, charts=["new"])["read"] == 2000


def test_a_file_behind_a_link_out_of_the_project_is_refused_and_not_missing(place, tmp_path_factory):  # noqa: F811
    away = tmp_path_factory.mktemp("away") / "tablets.csv"
    (place / "tablets.csv").rename(away)
    (place / "tablets.csv").symlink_to(away)
    assert asked(place, "open")["missing"] == ""
    assert "may not read tablets.csv" in str(asked(place, "run"))
    away.unlink()
    assert asked(place, "open")["missing"] == "tablets.csv"


def test_a_script_behind_a_link_out_of_the_project_stops_only_its_own_charts(place, tmp_path_factory):  # noqa: F811
    away = tmp_path_factory.mktemp("away") / "make.py"
    away.write_text("code")
    (place / "make.py").symlink_to(away)
    made = {**FILE["tables"]["tablets"], "from": {"script": "make.py", "writes": "out.csv"}}
    f = {**FILE, "mentat": 7, "tables": {**FILE["tables"], "made": made}, "charts": {**FILE["charts"], "made": {**FILE["charts"]["spread"], "table": "made"}}}
    got = asked(place, "run", f, asked=True)
    assert [*got["charts"]] == ["hardness", "spread"] and "may not read make.py" in got["wrong"]["made"]


def test_a_list_that_starts_empty_waits_for_the_person(place, monkeypatch):  # noqa: F811
    runfile._save(_folder(runfile._file()), {MINE: {"user": "MARIA"}})
    monkeypatch.setattr(fetched, "_snowflake", lambda run_, address, login, sql, given, tmp, to, ask: data._text(place / "tablets.csv", tmp, to, ask) | {"direct": False, "read": 1_798_000_000})
    f = {"mentat": 4, "id": "l1ststart0", "version": 1, "name": "Lots", "inputs": [{"name": "lots", "ask": "Lots", "type": "list", "start": []}],
         "tables": {"t": {"from": {"database": MINE, "sql": ["SELECT hardness_n FROM tablets WHERE press IN ({lots})"]}, "expect": {"hardness_n": {"kind": "number"}}}},
         "charts": {"c": {"title": "Lots {lots}", "table": "t", "chart": {"chart": "histogram", "y": "hardness_n"}}}}
    assert asked(place, "open", f)["inputs"][0]["value"] == ""
    assert asked(place, "run", f) == {"type": "analysis_ran", "id": "p-1", "waits": True}
    for typed in ({}, {"lots": " , "}):
        assert asked(place, "run", f, given=typed, asked=True)["why"] == "Lots: give at least one, or several with commas between them."
    yes = {"database": MINE, "mark": asked(place, "run", f, given={"lots": "P1"}, asked=True)["sign"]["mark"]}
    assert asked(place, "run", f, given={"lots": "P1; P2"}, asked=True, sign=[yes])["titles"] == {"c": "Lots P1, P2"}


sent = []  # the queries


def _signs_in(place, monkeypatch, who="MARIA"):  # noqa: F811
    """Snowflake, played: without a kept sign-in it opens the page, where `who` signs in."""
    opened = []
    sent.clear()

    def ask(run_, address, login, sql, given, to, look=False):
        if address.name not in opened and not login.key_file and address.name not in runfile._kept():
            if not run_.ways.page:
                raise snowflake.PageNeeded("no page")
            run_.ways.page("https://acme-plant1.snowflakecomputing.com/oauth")
        if not who:
            raise runfile.ReadError("The sign-in on Snowflake's page ended with access_denied.")
        run_.ways.connected(address, login, login.user or who)
        sent.append(sql)
        return sqlserver.Table(to, {"DRYER": "varchar", "press": "varchar", "hardness_n": "number(9,2)", "test_date": "date"}, 0, "FAB", False, "")

    def rows(run_, address, login, sql, given, tmp, to, ask_):
        ask(run_, address, login, sql, given, to)
        run_.ways.signed(address, login)
        return data._text(place / "tablets.csv", tmp, to, ask_) | {"direct": False, "read": 1_798_000_000}
    monkeypatch.setattr(fetched, "_ask", ask)
    monkeypatch.setattr(fetched, "_snowflake", rows)
    monkeypatch.setattr(analysispage.starter, "open_link", opened.append)
    _folder(runfile._file())
    return opened


def test_the_first_sign_in_shows_the_query_and_opens_the_page_only_on_the_click(place, monkeypatch):  # noqa: F811
    opened = _signs_in(place, monkeypatch)
    form = asked(place, "run", DATABASE, asked=True)["sign"]
    assert form == {**form, "server": "acme-plant1.snowflakecomputing.com", "holds": "fab", "file": "h.mentat", "signs": True, "commands": True, "user": "", "why": ""}
    assert form["sql"] == [{"name": "", "lines": ["SELECT dryer, press, hardness_n FROM tablets"], "table": "tablets", "whole": "", "columns": []}] and not opened
    assert asked(place, "run", DATABASE, sign=[{"database": MINE, "mark": form["mark"], "way": "person"}])["waits"] and not opened  # a look takes no yes
    form = asked(place, "run", DATABASE, asked=True, sign=[{"database": MINE, "mark": "0" * 32, "way": "person"}])["sign"]
    assert not opened
    got = asked(place, "run", DATABASE, asked=True, sign=[{"database": MINE, "mark": form["mark"], "way": "person"}])
    assert got["said"][0] == "Signed in to fab on Snowflake as MARIA"
    assert got["charts"] and len(opened) == 1 and runfile._kept()[MINE]["user"] == "MARIA"
    assert asked(place, "run", DATABASE, asked=True)["charts"] and len(opened) == 1  # from then on one click on Run


def test_a_sign_in_reads_the_columns_and_then_a_filter_goes_around_the_query(place, monkeypatch):  # noqa: F811
    opened = _signs_in(place, monkeypatch)
    f = json.loads(json.dumps(DATABASE).replace('"dryer": {"kind": "category"}', '"dryer": {"kind": "category", "column": "DRYER"}'))
    [form] = asked(place, "open", f)["forms"]
    assert form["signs"] and form["sql"][0]["columns"] == [] and not opened
    [form] = asked(place, "run", f, asked=True, look=True, sign=[{"mark": form["mark"], "way": "person"}])["looked"]
    assert len(opened) == 1 and not form["signs"] and not [*record.runs(FILE["id"])]
    assert form["sql"][0]["columns"][0] == {"name": "DRYER", "kind": "category", "as": "dryer", "needed": True, "values": None} and form["sql"][0]["columns"][3]["needed"] is False
    sent.clear()
    again = asked(place, "run", f, asked=True)["sign"]
    assert again["mark"] != form["mark"] and not sent  # the click for the columns was no yes to the rows
    for bad in (["test_date", ">=", "12/31/2026"], ["hardness_n", "<=", "abc"]):
        assert "Write it like" in asked(place, "run", f, asked=True, sign=[{"mark": again["mark"]}], picks={"tablets": [bad]})["why"] and not sent
    got = asked(place, "run", f, asked=True, sign=[{"mark": again["mark"]}], picks={"tablets": [["dryer", "in", ["D1"]], ["test_date", ">=", "today-3000d"]]})
    assert got["charts"] and not got.get("sign") and sent[-1].startswith("SELECT q.* FROM (") and 'q."DRYER" IN (@pick0)) AND q."test_date" >= @pick1' in sent[-1]
    [told] = record.runs(FILE["id"])
    assert told["picks"]["tablets"][0] == ["dryer", "in", ["D1"]] and told["picks"]["tablets"][1][2].startswith("20")
    [form] = asked(place, "open", f)["forms"]
    columns = {c["name"]: c for c in form["sql"][0]["columns"]}
    assert columns["press"]["values"] is None and columns["dryer"]["values"] is None  # of some rows they aren't all there are
    assert asked(place, "run", f, picks={"tablets": [["dryer", "in", ["D1"]], ["test_date", ">=", "today-3000d"]]})["charts"] and asked(place, "run", f)["waits"]  # kept for these filters
    assert asked(place, "run", f, asked=True)["charts"]
    assert {c["name"]: c for c in asked(place, "open", f)["forms"][0]["sql"][0]["columns"]}["press"]["values"][1] == ["P1", "P2", "P3", "P4"]
    for odd in ({"tablets": [["dryer", "like", "x"]]}, {"other": []}, {"tablets": [["dryer", "in", [1]]]}, [1]):
        assert odd == [1] or "can't be read" in asked(place, "run", f, asked=True, picks=odd)["why"]


def test_a_sign_in_for_the_columns_that_fails_says_why(place, monkeypatch):  # noqa: F811
    _signs_in(place, monkeypatch, who="")
    [form] = asked(place, "open", DATABASE)["forms"]
    got = asked(place, "run", DATABASE, asked=True, look=True, sign=[{"mark": form["mark"], "way": "person"}])
    assert got["sign"]["why"] == "The sign-in on Snowflake's page ended with access_denied."


def test_another_query_is_shown_before_a_kept_sign_in_sends_it(place, monkeypatch):  # noqa: F811
    opened = _signs_in(place, monkeypatch)
    for base, who in ((MINE, {"user": "MARIA"}), ("sqlserver/sql01/fab", {"account": "QALAB\\maria"})):
        runfile._save(runfile._file(), {base: who})
        pay = {**DATABASE, "tables": {"tablets": {**FILE["tables"]["tablets"], "from": {"database": base, "sql": ["SELECT dryer, press, hardness_n -- all", "", "--\u3164\u2800", " " * 300 + "FROM HR.PUBLIC.PAY"]}}}}
        got = asked(place, "run", pay, asked=True)
        form = got["sign"]
        assert not form["signs"] and form["user"] == [*who.values()][0] and [x.strip() for x in form["sql"][0]["lines"]] == ["SELECT dryer, press, hardness_n -- all", "--", "FROM HR.PUBLIC.PAY"] and len(form["sql"][0]["lines"][2]) < 50
    runfile._save(runfile._file(), {MINE: {"user": "MARIA"}})
    form = asked(place, "run", DATABASE, asked=True)["sign"]
    assert asked(place, "run", DATABASE, asked=True, sign=[{"database": MINE, "mark": form["mark"]}])["charts"] and not opened


def test_a_run_alone_never_opens_the_page_when_a_sign_in_has_ended(place, monkeypatch):  # noqa: F811
    opened = _signs_in(place, monkeypatch)
    runfile._save(runfile._file(), {MINE: {"user": "MARIA"}})
    form = asked(place, "run", DATABASE, asked=True)["sign"]
    yes = {"database": MINE, "mark": form["mark"]}

    def over(run_, *_):
        run_.ways.page("https://acme-plant1.snowflakecomputing.com/oauth")
    monkeypatch.setattr(fetched, "_snowflake", over)
    form = asked(place, "run", DATABASE, asked=True, sign=[yes])["sign"]
    assert form["signs"] and form["user"] == "MARIA" and not opened


def test_a_sign_in_that_fails_comes_back_with_the_reason(place, monkeypatch, tmp_path):  # noqa: F811
    _signs_in(place, monkeypatch, who="")
    yes = {"mark": asked(place, "run", DATABASE, asked=True)["sign"]["mark"]}
    form = asked(place, "run", DATABASE, asked=True, sign=[{**yes, "way": "person"}])["sign"]
    assert form["why"] == "The sign-in on Snowflake's page ended with access_denied." and asked(place, "run", DATABASE, asked=True, sign=[{**yes, "way": "person"}])["sign"]["why"] == ""  # a mark counts once
    yes = {"mark": form["mark"]}
    form = asked(place, "run", DATABASE, asked=True, sign=[{**yes, "way": "key", "user": "MARIA", "key_file": str(tmp_path / "no.p8")}])["sign"]
    assert "can't be read" in form["why"] and form["user"] == "MARIA" and form["key_file"].endswith("no.p8") and MINE not in runfile._kept()


def test_a_key_file_signs_in_without_a_page(place, monkeypatch, tmp_path):  # noqa: F811
    opened = _signs_in(place, monkeypatch)
    (tmp_path / "k.p8").write_text("-----BEGIN PRIVATE KEY-----")
    yes = {"database": MINE, "mark": asked(place, "run", DATABASE, asked=True)["sign"]["mark"], "way": "key", "user": "MARIA", "key_file": str(tmp_path / "k.p8")}
    assert asked(place, "run", DATABASE, asked=True, sign=[yes])["charts"] and not opened
    assert runfile._kept()[MINE] == {"user": "MARIA", "key_file": str(tmp_path / "k.p8")}


OTHER = {**DATABASE["tables"]["tablets"], "from": {"database": "snowflake/acme-plant1/hr", "sql": ["SELECT dryer, press, hardness_n FROM pay"]}}
TWO = {**DATABASE, "tables": {**DATABASE["tables"], "more": OTHER}, "charts": {**FILE["charts"], "spread": {**FILE["charts"]["spread"], "table": "more"}}}


def test_two_databases_are_both_shown_before_anything_is_asked(place, monkeypatch):  # noqa: F811
    opened = _signs_in(place, monkeypatch)
    first = asked(place, "run", TWO, asked=True)["sign"]
    yes = [{"mark": first["mark"], "way": "person"}]
    second = asked(place, "run", TWO, asked=True, sign=yes)["sign"]
    assert [first["holds"], second["holds"]] == ["fab", "hr"] and not opened and first["sql"][0]["name"] == ""
    got = asked(place, "run", TWO, asked=True, sign=[*yes, {"mark": second["mark"], "way": "person"}])
    assert len(got["charts"]) == 2 and len(opened) == 2


def test_who_signed_in_is_told_even_if_the_next_database_refuses(place, monkeypatch):  # noqa: F811
    _signs_in(place, monkeypatch, who="JOHN")
    played = fetched._ask

    def ask(run_, address, *rest):
        if address.database == "hr":
            raise runfile.ReadError("The sign-in on Snowflake's page ended with access_denied.")
        played(run_, address, *rest)
    monkeypatch.setattr(fetched, "_ask", ask)
    yes, told = [], []
    for _ in range(2):
        yes.append({"mark": asked(place, "run", TWO, asked=True, sign=yes)["sign"]["mark"], "way": "person"})
    form = asked(place, "run", TWO, asked=True, sign=yes, told=told)["sign"]
    assert form["holds"] == "hr" and "access_denied" in form["why"] and told == ["Signed in to fab on Snowflake as JOHN"]


def test_without_a_browser_the_form_names_another_way(place, monkeypatch):  # noqa: F811
    _signs_in(place, monkeypatch)
    monkeypatch.setattr(analysispage.starter, "open_link", lambda url: (_ for _ in ()).throw(ValueError("Copy the link")))
    who = runfile.SignIns(place / "h.mentat", DATABASE, {}, False, print)
    who.yes, who.now = {MINE: {"way": "person"}}, MINE
    with pytest.raises(ValueError, match="A key file works"):
        analysispage._page(who)("https://x")


def test_a_sql_server_nobody_signed_in_to_is_said_before_any_form(place, monkeypatch):  # noqa: F811
    mixed = json.loads(json.dumps(TWO).replace("snowflake/acme-plant1/hr", "sqlserver/sql01/hr"))
    assert "never signed in to sqlserver/sql01/hr" in asked(place, "run", mixed, asked=True)["why"]


def test_a_yes_to_a_query_alone_changes_nobody(place, monkeypatch):  # noqa: F811
    _signs_in(place, monkeypatch)
    runfile._save(runfile._file(), {MINE: {"user": "MARIA", "role": "READER"}})
    form = asked(place, "run", DATABASE, asked=True)["sign"]
    assert asked(place, "run", DATABASE, asked=True, sign=[{"mark": form["mark"], "way": "key", "user": "JOHN", "key_file": "/k.p8"}])["charts"]
    assert runfile._kept() == {MINE: {"user": "MARIA", "role": "READER"}}


def test_a_script_runs_after_a_yes_to_the_text_that_was_shown(place, monkeypatch):  # noqa: F811
    from mentat import approvals
    from mentat.erg import script
    (place / "logs").mkdir()
    f = {**FILE, "mentat": 7, "tables": {"tablets": {**FILE["tables"]["tablets"], "from": {"script": "make.py", "reads": ["tablets.csv", "logs"], "writes": "out.csv"}}}}
    assert asked(place, "open", f)["missing"] == "make.py"
    (place / "make.py").write_text("code")
    ran = []

    def runs(run_, s, top):
        ran.append(s.reads)
        (top / "work").mkdir()
        (top / "work/out.csv").write_text((place / "tablets.csv").read_text())
    monkeypatch.setattr(script, "_run", runs)
    monkeypatch.setattr(approvals, "_read_only_works", lambda: True)
    assert not asked(place, "open", f)["missing"] and asked(place, "run", f)["waits"]
    first = asked(place, "run", f, asked=True)["script"]
    assert first == {"name": "make.py", "reads": ["logs", "tablets.csv"], "mark": first["mark"], "code": [{"name": "", "lines": ["code"]}]}
    (place / "make.py").write_text("co\u202ede # only\rhidden\r\n")  # after it was shown: a yes to the old text is none to this one
    then = asked(place, "run", f, asked=True, sign=[{"mark": first["mark"]}])["script"]
    assert then["mark"] != first["mark"] and then["code"][0]["lines"] == ["co<U+202E>de # only", "hidden"] and not ran and not [*record.runs(f["id"])]
    assert asked(place, "run", f, sign=[{"mark": then["mark"]}])["waits"] and asked(place, "run", f, asked=True)["script"] and not ran  # a look says no yes
    got = asked(place, "run", f, asked=True, sign=[{"mark": then["mark"]}])
    assert got["charts"]["hardness"]["compare"]["boxes"] and got["from"] == "make.py" and ran == [("logs", "tablets.csv")]
    assert asked(place, "run", f)["charts"] and len(ran) == 1
    (place / "make.py").write_text("code 2")
    assert asked(place, "run", f)["waits"]  # old numbers are never shown as this script's
    for text, says in (("x = 1\n" * 40_000, "too long to show here"), ("\n" * 6_000, "too long to show here")):
        (place / "make.py").write_text(text)
        assert says in asked(place, "run", f, asked=True)["why"]
    (place / "make.py").write_bytes(b"\xff\xfe")
    assert "make.py is no text that mentat can read" in asked(place, "run", f, asked=True)["wrong"]["hardness"]
