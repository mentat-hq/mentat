"""`mentat convert` and the list of `mentat run` (src/mentat/erg/convertfile.py, runfile.py). Every script here is made up."""
import io
import json
import sys

import pytest

from mentat import cli
from mentat.erg import analysis, convertfile, data, odbc

BASE = 'dt = Open Database( "DSN=FABDB;UID=fab_reader;PWD=brass-otter-52;", "SELECT {} FROM lots", "Lots" ); dt << {};'
BARS = BASE.format("tool, nm", "Oneway( Y( :nm ), X( :tool ) )")
TREND = BASE.format("run, nm", "Graph Builder( Variables( X( :run ), Y( :nm ) ), Elements( Points( X, Y ) ) )")
PLACE = ["--answer", "fabdb=snowflake/acme-plant1/plant"]


def menu(*buttons, title="Fab analyses"):
    return f'New Window( "{title}", V List Box( ' + ", ".join(f'Button Box( "{name}", Include( "{path}" ) )' for name, path in buttons) + " ) );"


@pytest.fixture
def fab(tmp_path):
    def fab(start, **scripts):
        for name, text in {"menu": start, **scripts}.items():
            (tmp_path / f"{name}.jsl").write_text(text)
        return tmp_path
    return fab


@pytest.fixture
def typed(monkeypatch):
    """A person at the terminal with these answers, and the questions that they saw."""
    class Terminal(io.StringIO):
        def isatty(self):
            return True

    def typed(*answers):
        screen, left = Terminal(), list(answers)

        def ask():
            if not left:
                raise EOFError
            return left.pop(0)
        monkeypatch.setattr(sys, "stdin", Terminal())
        monkeypatch.setattr(sys, "stderr", screen)
        monkeypatch.setattr("builtins.input", ask)
        return screen, left
    return typed


def files(folder):
    return {p.name: analysis.read(p) for p in sorted(folder.glob("*.mentat"))}


def test_a_menu_becomes_files_and_the_list_shows_them_under_its_title(fab, capsys):
    folder = fab(menu(("A  Bars", "bars.jsl"), ("B  Trend", "trend.jsl")), bars=BARS, trend=TREND)
    assert cli.main(["convert", str(folder / "menu.jsl")]) == 2 and not files(folder)
    said = capsys.readouterr().out
    assert said.count("--answer fabdb=") == 1 and "--answer 'trend.jsl/column run=number|text|time'" in said
    assert cli.main(["convert", str(folder / "menu.jsl"), *PLACE, "--answer", "trend.jsl/column run=number"]) == 0
    said = capsys.readouterr().out
    assert "A password stood in bars.jsl, trend.jsl." in said and "brass-otter" not in said and "Next: mentat run" in said
    made = files(folder)
    assert {n: (f["name"], f["menu"], "open" in f) for n, f in made.items()} == {"a-bars.mentat": ("A Bars", "Fab analyses", False), "b-trend.mentat": ("B Trend", "Fab analyses", False)}
    assert made["b-trend.mentat"]["tables"]["lots"]["from"]["database"] == "snowflake/acme-plant1/plant"
    (folder / "broken.mentat").write_text("{")
    (folder / ".mentat").mkdir()
    assert cli.main(["run", str(folder)]) == 0
    said = capsys.readouterr().out
    assert said.index("Fab analyses") < said.index("a-bars.mentat") < said.index("b-trend.mentat") < said.index("Not from a menu") < said.index("broken.mentat  can't be read")
    assert cli.main(["run", str(folder), "--again"]) == 2 and "Say which file" in capsys.readouterr().err


def test_the_list_of_an_empty_folder_and_of_this_one(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["run"]) == 2 and "No saved analysis" in capsys.readouterr().err


def test_a_person_is_asked_once_for_a_server_and_again_after_a_wrong_answer(fab, typed, capsys):
    folder = fab(menu(("A", "bars.jsl"), ("B", "trend.jsl")), bars=BARS, trend=TREND)
    screen, left = typed("fabdb", "colour", "", "snowflake/acme-plant1/plant")
    assert cli.main(["convert", str(folder / "menu.jsl")]) == 0 and not left and len(files(folder)) == 2
    asked = screen.getvalue()
    assert asked.count("The script says: dsn FABDB") == 2 and "The answer can't be used" in asked and "Say number, text or time." in asked and "[number]" in asked


def test_what_a_person_leaves_out_is_no_file_and_ctrl_c_writes_nothing(fab, typed, monkeypatch, capsys):
    folder = fab(menu(("A", "a.jsl"), ("B", "bars.jsl")), a='d = Open( "a.csv" ); d << Distribution( Column( :x ) );', bars=BARS)
    typed("")
    assert cli.main(["convert", str(folder / "menu.jsl")]) == 1 and list(files(folder)) == ["a.mentat"]
    said = capsys.readouterr().out
    assert "B: no file, since a question below is open" in said and f"Put a.csv into {folder}" in said
    (folder / "a.mentat").unlink()
    typed()
    monkeypatch.setattr("builtins.input", lambda: (_ for _ in ()).throw(KeyboardInterrupt))
    assert cli.main(["convert", str(folder / "menu.jsl")]) == 2 and not files(folder)


def test_scripts_are_found_below_the_menu_or_asked_for(fab, typed, capsys, tmp_path_factory):
    folder, other = fab(menu(("A", "C:/fab/Bars.JSL"), ("B", "Old/trend.jsl"), ("C", "../lots.jsl"))), tmp_path_factory.mktemp("other")
    (folder / "bars.jsl").write_text(BARS)
    (folder / "trend.jsl").write_text("wrong one")
    (folder / "old").mkdir()
    (folder / "old/trend.jsl").write_text(BARS)
    (folder.parent / "lots.jsl").write_text("never read by itself")
    (other / "lots.jsl").write_text(BARS)
    screen, left = typed(str(other / "none.jsl"), str(other / "lots.jsl"))
    assert cli.main(["convert", str(folder / "menu.jsl"), *PLACE]) == 0 and not left and len(files(folder)) == 3
    assert "Where is lots.jsl, which the button C starts?" in screen.getvalue() and "There is no file" in screen.getvalue()
    (folder / "old/trend.jsl").unlink()
    (folder / "trend.jsl").write_text(BARS)
    assert cli.main(["convert", str(folder / "menu.jsl"), *PLACE, "--answer", f"lots.jsl={other / 'lots.jsl'}"]) == 1
    assert "starts Old/trend.jsl, and there is none in the menu's folder" in capsys.readouterr().out
    monkey = ["convert", str(folder / "menu.jsl"), *PLACE]
    typed("")
    assert cli.main(monkey) == 1 and "lots.jsl isn't there, which the button C starts" in (said := capsys.readouterr().out) and "--answer lots.jsl=PATH" in said


def test_two_scripts_of_one_name_and_two_data_files_of_one_name_are_told_apart(fab, capsys):
    open_ = lambda path: f'dt = Open( "{path}" ); dt << Oneway( Y( :nm ), X( :tool ) );'
    folder = fab(menu(("A", "a.jsl"), ("B", "b.jsl"), ("C", "old/a.jsl"), ("D", "a.jsl")), a=open_("C:/line1/lots.csv"), b=open_("C:/line2/lots.csv"))
    command = ["convert", str(folder / "menu.jsl")]
    assert cli.main(command) == 1 and list(files(folder)) == ["a.mentat"]
    said = capsys.readouterr().out
    assert "a.jsl and b.jsl each read a lots.csv, from different folders" in said and "--answer b.jsl/lots=ANSWER" in said
    assert "The button C names another folder for a.jsl than A does." in said and "The button D starts a.jsl like A" in said
    assert cli.main([*command, "--answer", "b.jsl/lots=D:\\x\\lots-2.csv", "--answer", "c.jsl/lots=x.csv"]) == 1
    assert files(folder)["b.mentat"]["tables"]["lots"]["from"] == {"file": "lots-2.csv"} and "Nothing asked for c.jsl/lots." in capsys.readouterr().out


def test_an_answer_for_one_script_never_reaches_a_table_of_the_same_name_in_another(fab):
    folder = fab(menu(("A", "a.jsl"), ("B", "b.jsl")), a='dt = Open( Pick File() ); dt << Distribution( Column( :x ) );',
                 b='dt = Open( Pick File() ); dt << Distribution( Column( :x ) );')
    assert cli.main(["convert", str(folder / "menu.jsl"), "--answer", "a.jsl/table=a.csv"]) == 1 and list(files(folder)) == ["a.mentat"]


def test_two_databases_behind_one_odbc_source_are_two_questions(fab, capsys):
    folder = fab(menu(("A", "a.jsl"), ("B", "b.jsl")), a=BARS.replace("DSN=FABDB", "DSN=FABDB;DATABASE=one"), b=BARS.replace("DSN=FABDB", "DSN=FABDB;DATABASE=two"))
    assert cli.main(["convert", str(folder / "menu.jsl")]) == 2
    said = capsys.readouterr().out
    assert "--answer fabdb/one=" in said and "--answer fabdb/two=" in said


def test_a_file_that_is_there_stays_unless_it_may_be_replaced(fab, capsys):
    folder = fab(menu(("A", "bars.jsl")), bars=BARS)
    command = ["convert", str(folder / "menu.jsl"), *PLACE]
    assert cli.main(command) == 0
    first = files(folder)["a.mentat"]
    assert cli.main(command) == 0 and "(was there already, the same)" in capsys.readouterr().out and files(folder) == {"a.mentat": first}
    mine = {**first, "charts": {n: {**c, "title": "Mine"} for n, c in first["charts"].items()}}
    analysis.write(folder / "a.mentat", mine)
    assert cli.main(command) == 1 and "is there already and differs" in capsys.readouterr().out and files(folder)["a.mentat"] == mine
    assert cli.main([*command, "--replace"]) == 0 and files(folder) == {"a.mentat": {**first, "version": 2}}
    assert analysis.read(folder / "a.mentat.old") == mine
    analysis.write(folder / "a.mentat", {**mine, "came_from": {**first["came_from"], "file": "other.jsl"}})
    assert cli.main([*command, "--replace"]) == 0 and list(files(folder)) == ["a-2.mentat", "a.mentat"] and files(folder)["a.mentat"]["came_from"]["file"] == "other.jsl"


def test_a_database_that_cant_be_run_yet_is_told_and_other_files_are_refused(fab, capsys, tmp_path):
    folder = fab(BARS)
    assert cli.main(["convert", str(folder / "menu.jsl"), "--answer", "fabdb=postgres/fab-pg01/fab"]) == 1
    assert "can't run these on postgres/fab-pg01/fab yet" in (said := capsys.readouterr().out) and "Next:" not in said
    assert cli.main(["convert", str(folder / "menu.jsl"), "--answer", "fabdb=sqlserver/fab-sql01/fab", "--replace"]) == 0 and "Next: mentat run" in capsys.readouterr().out
    for wrong in ("menu.txt", "none.jsl"):
        assert cli.main(["convert", str(tmp_path / wrong)]) == 2
    assert cli.main(["convert", str(folder / "menu.jsl"), "--to", str(tmp_path / "none")]) == 2 and "There is no folder" in capsys.readouterr().err


def test_a_script_of_the_menus_own_name_is_told_and_one_that_cant_be_read_stops_no_other(fab, capsys, monkeypatch):
    folder = fab(menu(("A", "sub/menu.jsl"), ("B", "bars.jsl"), ("C", "big.jsl"), ("D", "gone\x1b[31m.jsl")), bars=BARS.replace("FABDB", "FAB\x1b[31m"), big="x" * 5000)
    monkeypatch.setattr(convertfile, "MOST_BYTES", 4000)
    assert cli.main(["convert", str(folder / "menu.jsl")]) == 2
    said = capsys.readouterr().out
    assert "The button A names another folder for menu.jsl than the menu itself does" in said and "big.jsl is too large" in said and "B: no file" in said and "\x1b" not in said


def test_a_script_is_read_in_the_ways_that_windows_writes_text(tmp_path):
    text = 'x = "Größe µm";\n'
    for how in ("utf-8", "utf-8-sig", "utf-16", "cp1252"):
        (tmp_path / "x.jsl").write_bytes(text.replace("\n", "\r\n").encode(how))
        assert convertfile.script(tmp_path / "x.jsl") == text


@pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
def test_a_converted_file_runs_on_its_data_file(fab, duckdb, capsys, tmp_path, monkeypatch):
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "own" / "data")
    folder = fab(menu(("A  Tools", "a.jsl")), a='dt = Open( "C:/fab/lots.csv" ); dt << Oneway( Y( :nm ), X( :tool ) );')
    (folder / "lots.csv").write_text("tool,nm\n" + "".join(f"{'AB'[i % 2]},{100 + i % 5 + 3 * (i % 2)}\n" for i in range(20)))
    assert cli.main(["convert", str(folder / "menu.jsl")]) == 0 and cli.main(["run", str(folder / "a-tools.mentat")]) == 0
    said = capsys.readouterr().out
    assert "| A | 10 | 102 |" in said and "| B | 10 | 105 |" in said and json.loads((folder / "a-tools.mentat").read_text())["menu"] == "Fab analyses"


@pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
def test_the_data_files_tell_which_joined_table_has_a_column(fab, duckdb, capsys, tmp_path, monkeypatch):
    monkeypatch.setattr(data, "folder", lambda: tmp_path / "own" / "data")
    folder = fab('a = Open( "C:/fab/a.csv" ); b = Open( "C:/fab/b.csv" ); j = a << Join( With( b ), By Matching Columns( :lot = :lot ) ); j << Oneway( Y( :nm ), X( :tool ) );')
    (folder / "a.csv").write_text("lot,N m\n" + "".join(f"L{i},{100 + i % 5 + 3 * (i % 2)}\n" for i in range(20)))
    assert cli.main(["convert", str(folder / "menu.jsl")]) == 1
    said = capsys.readouterr().out
    assert "Which of the joined tables holds nm" in said and "holds tool" not in said and "Put b.csv into" in said and "Then convert again: its columns may settle" in said
    (folder / "b.csv").write_text("lot,tool\n" + "".join(f"L{i},{'AB'[i % 2]}\n" for i in range(20)))
    assert cli.main(["convert", str(folder / "menu.jsl"), "--replace"]) == 0 and "Which of" not in capsys.readouterr().out
    assert cli.main(["run", str(folder / "menu.mentat")]) == 0 and "| B | 10 | 105 |" in capsys.readouterr().out


def test_a_script_that_others_include_is_found_or_asked_for_once(fab, typed, tmp_path_factory, capsys):
    use = 'Include( "lib/conn.jsl" ); ' + BARS.replace('"DSN=FABDB;UID=fab_reader;PWD=brass-otter-52;"', "conn")
    folder = fab(menu(("A", "a.jsl"), ("B", "b.jsl")), a=use, b=use.replace("lots", "bins"))
    conn = tmp_path_factory.mktemp("lib") / "conn.jsl"
    conn.write_text('conn = "DSN=FABDB;UID=fab_reader;PWD=brass-otter-52;";')
    assert cli.main(["convert", str(folder / "menu.jsl"), *PLACE]) != 0 and "--answer conn.jsl=PATH" in capsys.readouterr().out
    screen, left = typed(str(conn))
    assert cli.main(["convert", str(folder / "menu.jsl"), *PLACE, "--replace"]) == 0 and not left and len(files(folder)) == 2
    assert screen.getvalue().count("Where is conn.jsl, which a.jsl includes?") == 1 and "A password stood in conn.jsl." in capsys.readouterr().out
    (folder / "lib").mkdir()
    conn.rename(folder / "lib/conn.jsl")
    typed()
    assert cli.main(["convert", str(folder / "menu.jsl"), *PLACE]) == 0


def test_a_menu_whose_buttons_open_a_jmp_table_and_run_its_script(fab, typed, tmp_path_factory, capsys):
    import test_erg_jmp as made
    import test_erg_jmp_table as table
    jmp = made.table(2, made.numbers("nm", [1, 2]), made.text("tool", ["a", "b"]), about=[table.scripts("Yield( Oneway( Y( :nm ), X( :tool ) ) )")])
    folder = fab('New Window( "Fab", Button Box( "A", Open( "lots.jmp" ) << Run Script( "Yield" ) ), Button Box( "B", Open( "more.jmp" ) << Run Script( "Yield" ) ) );')
    (folder / "lots.jmp").write_bytes(jmp)
    away = tmp_path_factory.mktemp("away") / "more.jmp"
    away.write_bytes(jmp)
    screen, left = typed(str(away))
    assert cli.main(["convert", str(folder / "menu.jsl")]) == 0 and not left and list(files(folder)) == ["a.mentat", "b.mentat"]
    assert "Where is more.jmp, which menu.jsl includes?" in screen.getvalue() and f"Put more.jmp into {folder}" in capsys.readouterr().out
    (folder / "lots.jmp").write_bytes(b"no table")
    typed("")
    assert cli.main(["convert", str(folder / "menu.jsl"), "--replace"]) != 0


def test_windows_says_where_an_odbc_source_leads_and_the_person_confirms(fab, typed, monkeypatch, capsys):
    known = [odbc.Source("FABDB", "ODBC Driver 18 for SQL Server", "fab-sql01", "fab"), odbc.Source("Snow", "SnowflakeDSIIDriver", "acme-plant1.snowflakecomputing.com", "PLANT"), odbc.Source("Odd", "Oracle", "x", "y")]
    monkeypatch.setattr(odbc, "_sources", lambda: known)
    convertfile._behind.cache_clear()
    folder = fab(BARS)
    assert cli.main(["convert", str(folder / "menu.jsl")]) == 2 and "--answer fabdb=sqlserver/fab-sql01/fab" in capsys.readouterr().out
    screen, left = typed("")
    assert cli.main(["convert", str(folder / "menu.jsl")]) == 0 and "[sqlserver/fab-sql01/fab]" in screen.getvalue()
    assert next(iter(files(folder).values()))["tables"]["lots"]["from"]["database"] == "sqlserver/fab-sql01/fab"
    assert [convertfile._behind(*said) for said in (("FABDB", "Pilot", ""), ("snow", "", "snowflake"), ("FABDB", "", "snowflake"), ("Odd", "", ""), ("Gone", "", ""))] == ["sqlserver/fab-sql01/pilot", "snowflake/acme-plant1/plant", "", "", ""]
    (folder / "menu.jsl").write_text(BARS.replace("DSN=FABDB", "DSN=FABDB;Server=fab-sql02"))
    assert cli.main(["convert", str(folder / "menu.jsl"), "--replace"]) == 2 and "=ANSWER" in capsys.readouterr().out
    convertfile._behind.cache_clear()


def test_two_jmp_tables_of_one_name_never_share_a_script(fab, capsys):
    import test_erg_jmp as made
    import test_erg_jmp_table as table
    jmp = lambda *held: made.table(2, made.numbers("nm", [1, 2]), made.text("tool", ["a", "b"]), about=[table.scripts(*held)])
    thin = "OnOpen( Current Data Table() << Select Where( :nm > 5 ); Current Data Table() << Delete Rows() )"
    folder = fab('a = Open( "nov/lots.jmp" ); a << Oneway( Y( :nm ), X( :tool ) ); b = Open( "dec/lots.jmp" ); b << Distribution( Column( :nm ) );')
    for month, held in (("nov", [thin]), ("dec", [])):
        (folder / month).mkdir()
        (folder / month / "lots.jmp").write_bytes(jmp(*held))
    cli.main(["convert", str(folder / "menu.jsl"), "--answer", "menu.jsl/lots_2=lots_dec.jmp"])
    tables = files(folder)["menu.mentat"]["tables"]
    assert [(t["from"]["file"], len(t.get("steps", []))) for t in tables.values()] == [("lots.jmp", 1), ("lots_dec.jmp", 0)]
