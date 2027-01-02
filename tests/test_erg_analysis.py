"""A mentat file is read whole or refused, before there is any data (src/mentat/erg/analysis.py, formula.py)."""
import copy
import json
import os
import random
from pathlib import Path

import pytest

from mentat.erg import analysis, change, formula, spec
from mentat.erg.analysis import Bad, check, meaning, parse, read, table_hashes, text, write

FILES = sorted((Path(__file__).parent / "fixtures" / "analysis").glob("*.mentat"))
A = json.loads(next(p for p in FILES if p.stem == "yield-by-tool").read_text())
BIG = json.loads(next(p for p in FILES if p.stem == "big").read_text())


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_an_example_comes_back_unchanged(path, tmp_path):
    f = read(path)
    write(tmp_path / "again.mentat", f)
    assert (tmp_path / "again.mentat").read_bytes() == path.read_bytes()
    assert os.listdir(tmp_path) == ["again.mentat"]


def test_a_write_that_fails_leaves_the_old_file(tmp_path, monkeypatch):
    to = tmp_path / "a.mentat"
    write(to, A)
    with pytest.raises(Bad):
        write(to, A | {"name": ""})
    monkeypatch.setattr(analysis.os, "replace", lambda *_: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(OSError):
        write(to, A | {"name": "New"})
    assert read(to) == A and os.listdir(tmp_path) == ["a.mentat"]


def put(f, path, value):
    """The file with one place changed; a path that ends in - takes the place away."""
    f = copy.deepcopy(f)
    *way, last = path.split("/")
    box = f
    for p in way:
        box = box[int(p) if isinstance(box, list) else p]
    if last.startswith("-"):
        del box[last[1:]]
    else:
        box[int(last) if isinstance(box, list) else last] = value
    return f


DB = "tables/yield/from/database"
SQL, STEPS, CHART = "tables/yield/from/sql", "tables/yield/steps", "charts/yield_by_tool/chart"
ADD = lambda as_: [{"id": "z", "step": "add", "column": "z", "as": as_}]
HOSTILE = [
    ("a newer version", "mentat", analysis.FORMAT + 1, "newer mentat"), ("no version", "mentat", True, "no mentat file"), ("rows of data", "rows", [[1]], 'no "rows"'), ("a hash that says trust me", "hash", "0", 'no "hash"'),
    ("an id with a path", "id", "../../x", "ten small"), ("a version that isn't one", "version", 0, "whole number"), ("a missing part", "-charts", None, '"charts" is missing'),
    ("a step with code", STEPS, [{"id": "x", "step": "python", "code": "import os"}], "The steps are"), ("a step without a name", STEPS, [{"step": "add", "column": "z", "as": "1"}], '"id"'),
    ("a step of the runner's own", STEPS, [{"id": "x", "step": "matched", "with": "yield", "link": "l"}], "The steps are"), ("a field nobody knows", STEPS, [{"id": "x", "step": "add", "column": "z", "as": "1", "run": "id"}], 'no "run"'),
    ("an input in quotes", SQL, ["SELECT tool FROM w WHERE d > '{from}' AND d < {to}"], "inside quotes"), ("an input in quotes over two lines", SQL, ["SELECT 'a", "{from}' b FROM w WHERE d < {to}"], "inside quotes"),
    ("an input in a comment", SQL, ["SELECT 1 a -- {from}", "WHERE d < {to}"], "comment"), ("an input as a name", SQL, ["SELECT [{from}] FROM w WHERE d < {to}"], "brackets"), ("a quote that stays open", SQL, ["SELECT 'a FROM w WHERE d > {from} AND d < {to}"], "isn't closed"),
    ("an apostrophe in a comment hides nothing", SQL, ["SELECT 1 a -- don't", "FROM w WHERE d > '{from}' AND d < {to}"], "inside quotes"),
    ("an unknown input", SQL, ["SELECT tool FROM w WHERE d > {form} AND d < {to}"], "Did you mean from?"), ("an unclosed bracket", SQL, ["SELECT [/" * 400] * 250, "isn't closed"), ("a text without end", "name", "a:" * 200_000, "too long"),
    ("a password in the address", "tables/yield/from/database", "sqlserver/sa:hunter2@fab/fab", "no sign-in"), ("a connection string", "tables/yield/from/database", "sqlserver/fab;PWD=hunter2/fab", "password"),
    ("a password in the query", SQL, ["SELECT 1 a FROM OPENROWSET('x', 'Server=a;Pwd=hunter2', q)"], "password"), ("a password in a note", "left_out", ["Password=hunter2"], "password"), ("a password in a URL", "name", "postgres://me:hunter2@db/x", "password"),
    ("a server in letters that look alike", DB, "sqlserver/f\u0430b-sql01/fab", "written like"), ("a server written another way", DB, "sqlserver/FAB-SQL01/Fab", "Write it as sqlserver/fab-sql01/fab"), ("a line end behind a database", DB, "sqlserver/fab-sql01/fab\n", ""),
    ("a database nobody knows", DB, "mongodb/a/b", "The kinds are"), ("a second statement", SQL, ["DROP TABLE w; SELECT 1 a WHERE {from} < {to}"], "only reads"), ("a program", SQL, ["SELECT 1 a WHERE {from} < {to} EXEC xp_cmdshell 'x'"], "only reads"), ("a name of the binder's own", SQL, ["SELECT @from a WHERE {from} < {to}"], "no other @name"),
    ("a bracket that goes on", SQL, ["SELECT [a]]{from}] FROM w WHERE d < {to}"], "brackets"), ("comments in comments", SQL, ["SELECT 1 a /* /* */ AND d > {from} */", "WHERE d < {to}"], "comment"),
    *((f"{a} is no file", "tables/yield/from", {"file": a}, "own name") for a in ("*.csv", "[a-z].csv", "NUL", "con.csv", "a\nb.csv", "a.csv.", 'a"b.csv')),
    ("letters nobody sees", "name", "Yield\u200b", "U+200B"), ("a letter of nobody's", "left_out", ["a\U000e0069"], "U+E0069"), ("the order of texts", CHART + "/where", [["tool", ">", "5"]], "by its letters"),
    ("a line along texts", CHART, {"chart": "line", "x": "tool", "y": "yield"}, "has to be a time"), ("a zone of this computer", "zone", "localtime", "no zone"), ("who signs in", "tables/yield/from/user", "me", 'no "user"'), ("a file outside", "tables/yield/from", {"file": "../x.csv"}, "without its folder"), ("a file on a drive", "tables/yield/from", {"file": "C:x.csv"}, "without its folder"),
    ("a hidden file", "tables/yield/from", {"file": ".env"}, "own name"), ("two sources", "tables/yield/from/file", "a.csv", "only one"), ("tables in a circle", "tables", {"a": {"from": {"table": "b"}}, "b": {"from": {"table": "a"}}}, "wait for each other"),
    ("a table made from itself", "tables/yield/from", {"table": "yield"}, "wait for each other"), ("a column that isn't there", CHART + "/y", "yeild", "Did you mean yield?"), ("a chart that isn't there", CHART + "/chart", "pie", "one of"), ("a chart's field", CHART + "/color", "red", 'no "color"'),
    ("a chart of a text", CHART + "/y", "tool", "has to be a number"), ("an empty field", CHART + "/group", None, "Leave it out"), ("a condition with an input inside a text", CHART + "/where", [["tool", "=", "x{from}"]], "stands alone"),
    ("an input in a list", CHART + "/where", [["tool", "in", ["{from}"]]], "list of values"), ("a day held against a text", CHART + "/where", [["tool", "=", "{from}"]], "is a category"), ("a text held against a number", CHART + "/where", [["wafers", ">", "many"]], "isn't"),
    ("letters that turn the text around", "name", "Yield \u202eloot yb", "U+202E"), ("half a character", "name", "\ud800", "U+D800"), ("a line break in a title", "charts/yield_by_tool/title", "a\nb", "one line"), ("a hidden line end", SQL, ["SELECT 1 a --\rFROM w WHERE d > {from} AND d < {to}"], "U+000D"), ("no number", "tables/yield/expect/yield/max", float("inf"), "too large"),
    ("min over max", "tables/yield/expect/yield/min", 101, "above its max"), ("a unit of a text", "tables/yield/expect/tool/unit", "nm", 'no "unit"'), ("an unknown kind", "tables/yield/expect/tool/kind", "blob", "number, category, time"),
    ("a day that isn't", "inputs/0/start", "2026-02-30", "no day"), ("a start that computes", "inputs/0/start", "today+1d", "written like"), ("an input nobody uses", "inputs", [*A["inputs"], {"name": "x", "ask": "X", "type": "text", "start": ""}], "used nowhere"),
    ("an input called now", "inputs/0/name", "now", "meaning of its own"), ("a name with spaces", "charts", {"My Chart": A["charts"]["yield_by_tool"]}, "small letters"), ("a zone that isn't", "zone", "../etc/passwd", "no zone"), ("a zone on Mars", "zone", "Mars/Base", "no zone"),
    ("a time with a zone in a file without", "tables/yield/expect/at", {"kind": "time", "zone": "offset"}, 'the file needs "zone"'), ("lists in lists", "left_out", [[[[[[[[[[[[["x"]]]]]]]]]]]]], "nested too deep"),
    ("running along nothing", STEPS, [{"id": "r", "step": "running", "column": "z", "how": "sum", "of": "yield", "along": [], "within": []}], "list of 1"), ("a rolling mean of no length", STEPS, [{"id": "r", "step": "running", "column": "z", "how": "mean", "of": "yield", "along": ["tool"], "within": []}], '"over"'),
    ("true for one", STEPS, [{"id": "l", "step": "last", "n": True, "of": ["tool"], "by": "wafers"}], "whole number"), ("a date for a count", STEPS, [{"id": "l", "step": "last", "n": "{to}", "of": ["tool"], "by": "wafers"}], "needs a number"),
    *((f"formula {a}", STEPS, ADD(a), say) for a, say in (("__import__('os').system('id')", "can't hold"), ("[tool].__class__", "can't hold"), ("read_text('/etc/passwd')", "can't hold"), ("[nope] + 1", "no column nope"), ("'a' if 1 else 2", "too many"),
                                                         ("lambda: 1", "can't hold"), ("[yield]; DROP TABLE w", "can't hold"), ("'{from}'", "inside quotes"), ("", "belongs here"), ("{from}", "by itself"), ("mean([tool])", "can't hold"))),
]


@pytest.mark.parametrize(("path", "value", "says"), [h[1:] for h in HOSTILE], ids=[h[0] for h in HOSTILE])
def test_a_hostile_file_is_refused(path, value, says):
    with pytest.raises(Bad) as e:
        check(put(A, path, value))
    assert says in str(e.value)


@pytest.mark.parametrize("data", [b"", b"[]", b"7", b"{", b"\xff\xfe{}", b"PAR1", b"[" * 100_000, b'{"mentat": ' + b"1" * 5000 + b"}", b'{"mentat": 1, "mentat": 1}', b" " * (1024 * 1024 + 1), b'{"mentat": NaN}'])
def test_what_is_no_mentat_file_is_refused_in_a_sentence(data):
    with pytest.raises(Bad):
        parse(data)


def test_a_part_that_stands_twice_is_refused():
    with pytest.raises(Bad, match="twice"):
        parse(text(A).replace('"menu"', '"name": "Other",\n  "menu"').encode())


BIG_BAD = [
    ("days with and without a zone", "tables/old_wafers/expect/finished/-zone", None, "has a zone and the other has none"), ("a link's column that a step takes away", "links/wafer/columns/sites", ["site1"], "at its end"),
    ("a mean of a text", "tables/by_lot/steps/0/columns/t", ["mean", "tool"], "needs a number"), ("limits upside down", "limits/all/nm_mean/low", 200, "in that order"), ("a limit of a text", "limits/all/tool", {"low": 1}, "needs a number"),
    ("a filter that doesn't fit", "filters/0/as", "range", "pick or search"), ("a chart on two pages", "pages/0/rows/0/0", "wait", "twice"), ("a chart on no page", "pages/5/rows", [], "on no page"), ("a seventh chart", "pages/5/rows", [["hot_yield", "hot_tool", "new_yield"], ["new_temp", "a", "b", "c"]], "there is no chart a"),
    ("a join that takes what is there", "tables/all/steps/2/take", ["etched_at", "etch_temp", "pressure", "wafer"], None), ("a join with a column twice", "tables/all/steps/3/take", ["nm_mean", "nm_mean"], "twice"), ("a link that doesn't know the table", "links/wafer/columns/-all", None, "doesn't name all"),
    ("a stack of two kinds", "tables/sites/steps/0/columns", ["wafer", "site1"], "is a category"), ("appending other columns", "tables/old_wafers/expect/more", {"kind": "number"}, "same columns"), ("a choice of texts and numbers", "inputs/0", {"name": "since", "ask": "x", "type": "choice", "choices": ["a", 1], "start": "a"}, "all texts")]


@pytest.mark.parametrize(("path", "value", "says"), [h[1:] for h in BIG_BAD], ids=[h[0] for h in BIG_BAD])
def test_what_only_the_steps_show_is_refused(path, value, says):
    if says is None:  # it is fine: the other table's key has another name
        check(put(BIG, path, value))
        return
    with pytest.raises(Bad) as e:
        check(put(BIG, path, value))
    assert says in str(e.value)


def test_every_damaged_place_gets_a_sentence():
    def places(x, way=()):
        for k in x if isinstance(x, dict) else range(len(x)) if isinstance(x, list) else ():
            yield (*way, k)
            yield from places(x[k], (*way, k))
    pick, n = random.Random(1), 0
    for f in (BIG, json.loads(next(p for p in FILES if p.stem == "oven-queue").read_text())):
        for way in places(f):
            for junk in pick.sample([None, 7, -1.5, True, "x", "", "{since}", "all", [], {}, [["a"]], [None], [{}], {"a": 1}, {"kind": []}], 1 if f is BIG else 4):
                g = copy.deepcopy(f)
                box = g
                for k in way[:-1]:
                    box = box[k]
                box[way[-1]] = junk
                n += 1
                try:
                    check(g)
                except Bad as e:
                    assert "\n" not in str(e)
    assert n > 1000


def test_the_hash_of_the_meaning():
    same = [put(BIG, "name", "Other"), put(BIG, "version", 9), put(BIG, "charts/wait/title", "Other"), put(BIG, "tables/all/labels", {"lot": "Lot"}), put(BIG, "filters", BIG["filters"][::-1]),
            put(BIG, "pages", BIG["pages"][::-1]), dict(reversed(BIG.items())), put(BIG, "-left_out", None)]
    other = [put(BIG, "inputs/0/start", "2026-10-02"), put(BIG, "tables/wafers/from/database", "sqlserver/other/fab"), put(BIG, "left_out", ["The average line"]), put(BIG, "zone", "Europe/Berlin"), put(BIG, "limits/all/nm_mean/high", 106),
             put(BIG, "charts/wait/chart/group", "tool"), put(BIG, "tables/all/steps/5/over", 11), put(BIG, "links/wafer/ignore", ["case"])]
    assert all(meaning(f) == meaning(BIG) for f in same)
    assert len({meaning(f) for f in [BIG, *other]}) == len(other) + 1


def test_meaning_ignores_flag_order_and_empty_parts():
    assert meaning(put(BIG, "links/wafer/ignore", ["spaces", "case"])) == meaning(BIG)
    assert meaning(put(BIG, "links/wafer/ignore", ["zeros", "spaces", "case"])) == meaning(put(BIG, "links/wafer/ignore", ["case", "spaces", "zeros"]))
    assert meaning(put(BIG, "links/wafer/ignore", ["case", "zeros"])) != meaning(BIG)
    assert meaning(put(BIG, "links/wafer/ignore", [])) == meaning(put(BIG, "links/wafer/-ignore", None)) != meaning(BIG)
    assert meaning(put(BIG, "tables/wafers/steps", [])) == meaning(BIG)
    assert meaning(change.change(BIG, {"do": "remove", "at": "tables/hot/steps/over"})) == meaning(put(BIG, "tables/hot/-steps", None))
    assert meaning(put(BIG, "tables/sites/steps", BIG["tables"]["sites"]["steps"][::-1])) != meaning(BIG)
    assert meaning(put(BIG, "charts/wait/chart/where", [])) == meaning(BIG)
    assert meaning(put(BIG, "charts/wait/chart/where", [["wait_days", ">", 0]])) != meaning(BIG)
    assert meaning(put(BIG, "limits/hot", {})) == meaning(BIG)
    assert meaning(put(A, "limits", {"yield": {}})) == meaning(put(A, "links", {})) == meaning(A)
    assert meaning(put(A, "limits", {"yield": {"yield": {"low": 80}}})) != meaning(A)


def test_postgres_address_is_checked_like_the_others():
    oven = json.loads(next(p for p in FILES if p.stem == "oven-queue").read_text())
    db = "tables/runs/from/database"
    for addr in ("postgres/OVENS-DB/plant", "postgres/ovens-db./plant", "postgres/ovens-db/ plant", "postgres/ovens-db/plant "):
        with pytest.raises(Bad, match="Write it as postgres/ovens-db/plant."):
            check(put(oven, db, addr))
    for bad in ("postgres/---/   ", "postgres/ovens-db/   ", "postgres/-ovens/plant", "postgres/ovens..db/plant", "postgres/ovens-db,5432/plant", "postgres/ovens-db\\lab/plant",
                "postgres/ovens-db/-plant", "postgres/ovens-db/.plant", "postgres/ovens-db/ -plant", "postgres/ov\u0435ns-db/plant", "postgres/ovens-db/plant\n"):
        with pytest.raises(Bad):
            check(put(oven, db, bad))
    for ok in ("postgres/ovens-db/plant", "postgres/ovens-db/Plant", "postgres/ovens-db/öfen", "postgres/db.corp.example/plant_1", "postgres/10.0.0.1/plant-2", "postgres/localhost/my db", "postgres/not-known/not-known"):
        check(put(oven, db, ok))
    for ok in ("sqlserver/sql01\\lab,1444/my db", "sqlserver/fab-sql01/öfen", "snowflake/xy12345.us-east-2.aws/plant_1", "snowflake/acme-plant1/öfen"):
        check(put(A, DB, ok))


def test_an_input_that_could_stand_in_a_text_of_another_database_is_refused():
    for sql in ("SELECT $$ {since} $$ a", "SELECT 'a\\' {since} \\' b' a", "SELECT 1 a // {since}", "SELECT v['] {since} ['] a", "SELECT 1 /* /* */ ' */ {since} '"):
        with pytest.raises(Bad):
            check(put(BIG, "tables/sensors/from/sql", [sql]))


@pytest.mark.parametrize(("path", "value"), [
    (SQL, ["SELECT 1 yield FROM a JOIN b ON", "  lot_token = b.lot_token AND pwd = 1", "WHERE d > {from} AND d < {to} AND id = '{3F2504E0-4F89}' AND j = '{\"a\":1}'"]), ("charts/yield_by_tool/title", "Yield {%} from {from}"), ("tables/yield/from", {"file": "Bob's lots (1).csv"}),
    (STEPS, [{"id": "g", "step": "group", "by": [], "columns": {"yield": ["mean", "yield"], "tool": ["count"]}}]), ("name", "Ausbeute für größe µm ≤ 5 \u0645\u06cc\u200c\u062e")])
def test_what_only_looks_odd_passes(path, value):
    f = put(A, path, value)
    if "from}" not in json.dumps(f["tables"]):  # its inputs are asked in the title then
        f["charts"]["yield_by_tool"]["title"] = "{from} to {to}"
    check(f)


def test_a_password_in_a_query_is_refused(tmp_path):
    base = A["tables"]["yield"]["from"]["sql"]
    for sql in (["/* Password='' ; Pwd=hunter2 */", *base], ["-- Server=fab;Password=hunter2", *base]):
        f = put(A, SQL, sql)
        with pytest.raises(Bad, match="password"):
            check(f)
        with pytest.raises(Bad, match="password"):
            analysis.shape(f)
        with pytest.raises(Bad, match="password"):
            write(tmp_path / "bad.mentat", f)
    assert not (tmp_path / "bad.mentat").exists()


@pytest.mark.parametrize("note", ["-- password: hunter2", "/* password: value */", "-- pwd: hunter2 for fab", "-- password: $ummer2026", "-- password: <hunter2>", "-- password: int2026", "-- password: varchar(hunter2)", "-- SECRET_KEY = 'x'", "-- AWS_SECRET_KEY=abc", "-- api_key := abc123", '-- {"token": "abc def"}', "-- access_token: a1b2c3", "/* user: me\n password : hunter */"])
def test_a_password_in_a_comment_is_found(note):
    for sql in ([note, "SELECT a FROM b"], ["SELECT a", note, "FROM b"]):
        assert analysis._sql_secret(sql), sql


@pytest.mark.parametrize("note", ["-- password: when it was last changed", "-- token: varchar", "-- token::varchar", "-- password: {from}", "-- Password: @word", "/* secret: the lots of 2026 */", "-- password:", "-- password: ***", "-- token: id of the lot, 12 letters", "-- see pwd://x", "-- token: varchar(64)", "-- password: varchar(255)", "-- account_key: int8", "-- password: <redacted>", "-- password: $DB_PASSWORD"])
def test_a_note_about_a_column_passes(note):
    for sql in ([note, "SELECT a FROM b"], ["SELECT a", note, "FROM b WHERE secret_key = 5 AND v:token::string = 'A' AND event IN ('password:changed', 'password: reset')"]):
        assert not analysis._sql_secret(sql), sql


def test_honest_queries_naming_passwords_pass():
    base = A["tables"]["yield"]["from"]["sql"]
    good = [
        ["SELECT pwd, password, a.pwd AS p FROM wafers a WHERE finished BETWEEN {from} AND {to} GROUP BY pwd, password ORDER BY password"],
        ["SELECT tool FROM wafers WHERE finished < {to} AND password = {from}"],
        ["SELECT tool FROM wafers WHERE finished BETWEEN {from} AND {to} AND password = @@spid"],
        ["SELECT tool FROM wafers WHERE finished BETWEEN {from} AND {to} AND password IS NULL AND pwd IS NOT NULL"],
        ["-- password", *base], ["/* password */", *base], ["-- check password column", "-- password IS NULL means empty", *base], ["/* never store a password in this query */", *base],
        ["SELECT tool, IIF((pwd) = 1, 1, 0) AS flag FROM wafers a JOIN other b ON a.password = b.password WHERE finished BETWEEN {from} AND {to} AND pwd = 0 AND password = '' AND password <> ''"],
        ["SELECT tool FROM wafers WHERE finished BETWEEN {from} AND {to} AND CHARINDEX('Password=', note) > 0 AND kind = 'password'"],
        ["SELECT tool FROM wafers WHERE finished BETWEEN {from} AND {to} AND password_status = 'expired' AND token_count = 5"],
        *[["SELECT tool FROM wafers WHERE finished BETWEEN {from} AND {to} AND " + x] for x in (
            "token = 'ABC'", "'ABC' = lot_token", "d.account_key = 'A-100'", "rf_pwd = 'HIGH'", "url LIKE '%access_token=%'", "note <> REPLACE(note, 'password=', 'password=***')")],
        ["-- join on a.token = b.token", *base], ["/* f.account_key = d.account_key AND a.x = b.x */", *base], ["-- password = b.password", *base],
        ["-- Password=", *base], ["/* Password= */", *base], ["-- WHERE password = @x", *base], ["/* WHERE password = @x */", *base]]
    for sql in good:
        check(put(A, SQL, sql))
    for sql in (["-- WHERE password = {x}", *base], ["/* WHERE password = {x} */", *base], ["-- WHERE password = {x} AND active = 1", *base]):
        assert not analysis._sql_secret(sql)
    with pytest.raises(Bad) as e:
        check(put(A, SQL, ["SELECT tool FROM wafers WHERE finished BETWEEN {from} AND {to} AND password = @x"]))
    assert "no other @name" in str(e.value) and "password" not in str(e.value)
    assert not analysis._sql_secret(["SELECT tool FROM wafers WHERE password = @x"])


def test_a_long_refusal_is_cut():
    with pytest.raises(Bad) as e:
        check(put(A, STEPS, ADD(f"[{'x' * 15_000}]")))
    assert len(str(e.value)) < 750


def test_two_joins_over_one_link_both_count():
    f = put(BIG, "tables/sensors/expect/wafer2", {"kind": "category"})
    g = put(f, "links/wafer/columns/sensors", ["wafer2"])
    v = {"since": "2026-10-01", "roll": 10}
    assert table_hashes(f, v)["all"] != table_hashes(g, v)["all"]


LISTED = {**json.loads(json.dumps(A)), "mentat": 4, "inputs": [*A["inputs"], {"name": "lots", "ask": "Lots", "type": "list", "start": ["L1"]}]}


def with_lots(where, at=SQL, base=LISTED):
    return put(base, at, ["SELECT tool FROM w WHERE d > {from} AND d < {to} AND " + where] if at == SQL else where)


@pytest.mark.parametrize("where", ["lot IN ({lots})", "lot NOT IN ( {lots} )", "lot in\n({lots}) OR sub IN ({lots})"])
def test_a_list_stands_behind_in(where):
    assert "stands in a query only" not in refused(with_lots(where))


@pytest.mark.parametrize("where", ["lot = {lots}", "lot IN ('x', {lots})", "lot IN ({lots}, 'x')", "({lots} IS NULL OR lot IN ({lots}))", "lot IN (UPPER({lots}))", "lot IN {lots}", "lot LIKE ({lots})"])
def test_a_list_stands_nowhere_else_in_a_query(where):
    assert "{lots} is a list, and it stands in a query only as IN ({lots})" in refused(with_lots(where))


@pytest.mark.parametrize(("path", "value", "says"), [
    (STEPS, [{"id": "x", "step": "add", "column": "z", "as": "{lots}"}], "a formula needs one value"), (STEPS, [{"id": "x", "step": "keep", "where": [["tool", "=", "{lots}"]]}], "the input {lots} a list"),
    ("inputs/2/start", "A,B", ""), ("inputs/2/start", [1], ""), ("inputs/2/start", ["x" * 301], ""), ("inputs/2/start", ["x"] * 2001, ""), ("inputs/2/empty", "all", 'no "empty"'), ("inputs/2/choices", ["a"], 'no "choices"')])
def test_a_list_is_checked_like_the_other_inputs(path, value, says):
    assert (text := refused(put(with_lots("lot IN ({lots})"), path, value))) and says in text


def refused(f):
    try:
        check(f)
    except Bad as e:
        return str(e)
    return ""


def test_the_formats_take_the_charts_of_spec():
    """A change here changes which files are right, so it raises FORMAT and goes into format_of(), once a release has the format. Format 2: control, with `within`. Format 3: power, exp and find in a formula, and the count of a column. Format 4: an input that is a list. Format 5: control limits that someone typed in, and phases. Format 6: start and later in a formula. Format 7: a table of the script beside it. Format 8: the fit of a scatter chart. Format 10: a script that gets other tables. Format 11: a heatmap."""
    assert analysis.format_of({"tables": {}, "charts": {"a": {"chart": {"chart": "scatter", "x": "a", "y": "b", "fit": "orthogonal"}}}}) == 8
    assert analysis.FORMAT == 11 and analysis.format_of({"tables": {}, "charts": {"a": {"chart": {"chart": "heatmap", "x": "a", "group": "b"}}}}) == 11 and analysis.format_of({"inputs": [{"type": "list"}], "tables": {}, "charts": {}}) == 4 and [analysis.format_of({"charts": {}, "tables": {"a": {"steps": [s]}}}) for s in (
        {"step": "add", "as": "power([a], 4)"}, {"step": "group", "columns": {"n": ["count", "a"]}}, {"step": "group", "columns": {"n": ["count"]}}, {"step": "add", "as": "'power'"}, {"step": "add", "as": "power(year(start([t], 'week')), 2)"}, {"step": "add", "as": "later([t], 1, 'day')"})] == [3, 3, 1, 1, 6, 6]
    assert spec.NEEDS == {"compare": ("y", "group"), "scatter": ("x", "y"), "histogram": ("y",), "bar": ("x",), "line": ("x", "y"), "why": (), "control": ("x", "y"), "heatmap": ("x", "group")}
    assert {k: set(v) for k, v in spec.MAY.items()} == {"why": {"y", "dates"}, "compare": {"x", "per", "unit"}, "scatter": {"group", "fit"}, "histogram": {"group"}, "bar": {"y", "stat", "group", "per"}, "line": {"group", "stat", "per"}, "control": {"group", "per", "within", "fixed", "phase"}, "heatmap": {"y", "stat", "per"}}
    assert spec.OPS == ("=", "!=", "<", "<=", ">", ">=", "in") and spec.WORDS["stat"] == ("mean", "median", "min", "max", "sum", "count") and spec.WORDS["per"] == ("hour", "day", "week", "month")


def test_only_what_changed_gets_a_new_table_hash():
    values = {"since": "2026-10-01", "roll": 10}

    def again(f, v=values):
        old, new = table_hashes(BIG, values), table_hashes(f, v)
        return {n for n in new if new[n] != old.get(n)}
    down = {"all", "by_lot", "by_tool", "lot_process", "hot", "newest"}
    assert again(put(BIG, "tables/all/labels", {"lot": "Lot"})) == again(put(BIG, "charts/wait/chart/group", "tool")) == set()
    assert again(put(BIG, "tables/all/steps/5/over", 11)) == down
    assert again(BIG, values | {"roll": 5}) == {"by_lot"}
    assert again(BIG, values | {"since": "2026-11-01"}) == {"wafers", "sensors", *down}
    assert again(put(BIG, "links/wafer/ignore", ["case"])) == down
    assert again(put(BIG, "zone", "Europe/Berlin")) == set(BIG["tables"])


COLS = {"a": ("number", ""), "b": ("number", ""), "t": ("category", ""), "in_zone": ("time", "zone"), "bare": ("time", "")}
INPUTS = {"day": ("time", "any"), "n": ("number", ""), "w": ("category", "")}


def said(n):
    return str(n.value) if not n.parts else f"({' '.join([str(n.value), *map(said, n.parts)])})"


@pytest.mark.parametrize(("formula_", "tree"), [
    ("1 + 2 * [a]", "(+ 1.0 (* 2.0 a))"), ("[a] - [b] - 1", "(- (- a b) 1.0)"), ("-[a] * .5e1", "(* (- a) 5.0)"), ("[a] > 1 and [b] < 2 or not [t] = 'x''y'", "(or (and (> a 1.0) (< b 2.0)) (not (= t x'y)))"),
    ("[a] > 1 and not ([b] < 2 or [b] > 3)", "(and (> a 1.0) (not (or (< b 2.0) (> b 3.0))))"), ("if([a]>{n},'or',{w})", "(if (> a n) or w)"), ("days([bare], {day})", "(days bare day)"), ("if([a] > 1, {day}, [in_zone])", "(if (> a 1.0) day in_zone)"),
    ("match([t], 'a', 1, 0)", "(match t a 1.0 0.0)"), ("round([a] / 3, 2)", "(round (/ a 3.0) 2.0)")])
def test_a_formula_is_read(formula_, tree):
    assert said(formula.parse(formula_, COLS, INPUTS)) == tree


@pytest.mark.parametrize(("formula_", "says"), [
    ("1 +", "ends too early"), ("(1", "missing at the end"), ("1 2", "too many"), ("1 < 2 < 3", "a < b and b < c"), ("'a", "quote isn't closed"), ("[a", "[ isn't closed"), ("[a] and [b] > 1", "Write [a] = 1"), ("[t] + 1", "[t] is a text"), ("[t] < 'b'", "can't compare"),
    ("[a] = 'x'", "two of a kind"), ("days([in_zone], [bare])", "[bare] has no zone"), ("days([a], [bare])", "two times"), ("days([bare] + 1, [bare])", "is a time"), ("if([a], 1, 2)", "needs a comparison"), ("if([a] > 1, 1, 'x')", "two of a kind"),
    ("match([t], 'a', 1)", "holds for the rest"), ("part([t], 1)", "how many characters"), ("if([a] > 1, {day}, if([a] > 2, [bare], [in_zone]))", "zone"), ("1e999", "too large"), ("abs", "each with ("), ("ａ", "can't hold"), ("(" * 5000 + "1", "nested too deep"),
    ("-" * 5000 + "1", "nested too deep"), ("not " * 4000 + "[a] = 1", "nested too deep"), ("1" + "+1" * 5000, "nested too deep"), ("1" * 30_000, "too long"), ("{day}[a]", "too many"), ("[A]", "no column A"),
    ("word([t], 1)", "which word"), ("word([t], 1, [t])", "in quotes"), ("year([t])", "takes a time"), ("month([bare], 1)", "takes one time"), ("upper([bare])", "is a time"), ("length()", "can't hold ')'"), ("upper([t], 1)", "takes one value"),
    ("power([a])", "its power"), ("power([t], 2)", "needs a number"), ("exp([t])", "needs a number"), ("find([t])", "what to look for"), ("find([bare], 'x')", "is a time"),
    ("start([bare])", "a time and a unit"), ("start([t], 'week')", "takes a time first"), ("start([bare], 'weeks')", "one of second, minute, hour, day, week, month, quarter, year, sunday"), ("start([bare], [t])", "in quotes"),
    ("start({day}, 'hour')", "one of day, week"), ("later([bare], 1, 'sunday')", "one of second"), ("later([bare], 'a', 'day')", "needs a number"), ("later([bare], 1)", "how many and a unit"), ("start([bare], 'day') + 1", "is a time")])
def test_a_formula_is_refused_with_a_reason(formula_, says):
    with pytest.raises(formula.FormulaError) as e:
        formula.parse(formula_, COLS, INPUTS)
    assert says in str(e.value)


def test_a_new_name_leaves_texts_alone():
    assert formula.renamed("if([a] > {a}, '[a]', [a])", "column", "a", "long_one") == "if([long_one] > {a}, '[a]', [long_one])"
    assert formula.renamed("if([a] > {a}, '[a]', [a])", "input", "a", "n") == "if([a] > {n}, '[a]', [a])"


def test_match_on_a_day_refuses_mixed_time_keys():
    for expr in ("match({day}, [in_zone], 1, [bare], 2, 0)", "match({day}, [bare], 1, [in_zone], 2, 0)", "match({day}, {day}, 1, [in_zone], 2, [bare], 3, 0)"):
        with pytest.raises(formula.FormulaError, match="has no zone"):
            formula.parse(expr, COLS, INPUTS)
    assert formula.parse("match({day}, [in_zone], 1, {day}, 2, 0)", COLS, INPUTS).type == formula.NUMBER
