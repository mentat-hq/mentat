"""A table that a Python script makes (src/mentat/erg/script.py): one yes for each text of it, closed in, and run again only after a change."""
import io
import json
import os
import pwd
import sys
import threading
from pathlib import Path

import pytest

from mentat import approvals, cli
from mentat.erg import analysis, change, data, duck, fetched, record, run, script
from mentat.erg.readonly import ReadError

pytestmark = pytest.mark.skipif(not approvals._read_only_works(), reason="needs bubblewrap")
REAL = Path(pwd.getpwuid(os.getuid()).pw_dir, ".local/share/mentat/engine/scripts", script.PACKAGES.folder().name)  # tests have another home
CODE = """import csv
rows = list(csv.DictReader(open("lots.csv")))
for name, by in (("double.csv", 2), ("triple.csv", 3)):
    with open(name, "w") as f:
        print("lot,nm", *(f"{r['lot']},{float(r['nm']) * by}" for r in rows), sep="\\n", file=f)
"""


class Terminal(io.StringIO):
    def isatty(self):
        return True


def made(writes, script_="rms.py", reads=("lots.csv",)):
    return {"from": {"script": script_, "reads": [*reads], "writes": writes}, "expect": {"lot": {"kind": "category"}, "nm": {"kind": "number"}}}


def analysed(*writes, **more):
    return {"mentat": 7, "id": "a1b2c3d4e5", "version": 1, "name": "RMS", "tables": {w.split(".")[0]: made(w, **more) for w in writes},
            "charts": {w.split(".")[0]: {"title": "nm", "table": w.split(".")[0], "chart": {"chart": "histogram", "y": "nm"}} for w in writes}}


@pytest.fixture
def place(tmp_path, duckdb, monkeypatch):
    """A folder with an analysis. go(code) runs it with the person's yes; go.ran counts the runs of scripts."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "own"))
    (tmp_path / "packages").mkdir()
    (tmp_path / "packages/numpy.py").write_text("class random:\n    seed = staticmethod(lambda n: None)\n")
    monkeypatch.setattr(script.Driver, "install", lambda self, say=None: tmp_path / "packages")
    here, real = tmp_path / "project", script._run
    here.mkdir()
    (here / "lots.csv").write_text("lot,nm\nL1,10\nL2,20\n")

    def go(code=None, f=None, yes=lambda s: None, **more):
        if code is not None:
            (here / "rms.py").write_text(code)
        ways = fetched.Ways(script=yes, again=more.pop("again", False))
        return run.Run(here, tmp_path / "home", ways=ways, **more).go(f or analysed("double.csv", "triple.csv"))
    go.ran, go.here = [], here
    monkeypatch.setattr(script, "_run", lambda r, s, top: (go.ran.append(s.name), real(r, s, top)))
    return go


def numbers(out, table):
    t = out.tables[table]
    return [r["nm"] for r in duck.query(f"SELECT nm FROM {t.rows_sql} ORDER BY nm", t.files)[0]]


def test_a_script_gets_other_tables_of_the_file_as_mentat_read_them(place):
    """Such as a query's rows: the script has no network and no sign-in."""
    f = analysed("double.csv")
    f["tables"]["few"] = {"from": {"file": "lots.csv"}, "expect": {"lot": {"kind": "category"}, "thick": {"kind": "number", "column": "nm"}}, "steps": [{"id": "one", "step": "keep", "where": [["thick", ">", 10]]}]}
    f["mentat"], f["tables"]["double"]["from"] = 10, {"script": "rms.py", "writes": "double.csv", "tables": ["few"]}
    code = "import os\nopen('double.csv', 'w').write('lot,nm\\n' + ' '.join(sorted(n for n in os.listdir('.') if n[0] != '.')) + f',{os.path.getsize(\"few.parquet\")}\\n')"
    asked = []
    out = place(code, f, asked.append)
    assert not out.wrong and len(numbers(out, "double")) == 1 and asked[0].tables == ("few",) and analysis.format_of(f) == 10
    assert asked[0].key != script.Script("rms.py", code.encode(), ()).key and asked[0].key != script.Script("rms.py", code.encode(), ("few",)).key
    place(f=f)
    assert len(place.ran) == 1
    (place.here / "lots.csv").write_text("lot,nm\nL1,10\nL2,20\nL3,30\n")  # another table, so the script runs again
    assert not place(f=f).wrong and len(place.ran) == 2
    (place.here / "lots.csv").unlink()
    assert "no file lots.csv" in place(f=f).wrong["tables/double"] and len(place.ran) == 2


@pytest.mark.parametrize("source, says", [({"tables": ["fewer"]}, "no table fewer"), ({"tables": ["double"]}, "wait for each other"), ({"tables": ["few"], "reads": ["few.parquet"]}, "few.parquet is there twice"), ({"tables": ["../few"]}, "small letters")])
def test_a_table_for_a_script_is_one_of_the_file(source, says):
    f = analysed("double.csv") | {"mentat": 10}
    f["tables"]["few"] = {"from": {"file": "lots.csv"}, "expect": {"lot": {"kind": "category"}}}
    f["tables"]["double"]["from"] = {"script": "rms.py", "writes": "double.csv"} | source
    with pytest.raises(analysis.Bad, match=says):
        analysis.check(f)


def test_a_table_for_a_script_keeps_its_name():
    """The script opens few.parquet, which a new name would take away."""
    f = analysed("double.csv") | {"mentat": 10}
    f["tables"]["few"] = {"from": {"file": "lots.csv"}, "expect": {"lot": {"kind": "category"}}}
    f["tables"]["double"]["from"]["tables"] = ["few"]
    with pytest.raises(analysis.Bad, match="no table few"):
        change.change(f, [{"do": "rename", "at": "tables/few", "to": "some"}])


def test_both_tables_come_from_one_run_which_stays_until_something_changes(place):
    out = place(CODE)
    assert not out.wrong and numbers(out, "double") == [20, 40] and numbers(out, "triple") == [30, 60] and out.under["double"].startswith("From rms.py (")
    assert sorted(p.name for p in place.here.iterdir()) == ["lots.csv", "rms.py"]  # it leaves nothing in the project
    place()
    assert place.ran == ["rms.py"]
    (place.here / "lots.csv").write_text("lot,nm\nL1,11\nL2,20\n")
    assert numbers(place(), "double") == [22, 40]
    assert numbers(place(CODE.replace('"double.csv", 2', '"double.csv", 4')), "double") == [44, 80]
    place(again=True)
    assert len(place.ran) == 4


def test_without_a_yes_or_a_click_nothing_runs(place):
    def no(s):
        raise ReadError("Nobody said yes")
    assert "Nobody said yes" in place(CODE, yes=no).wrong["charts/double"] and "Nobody said yes" in run.Run(place.here, place.here / "h").go(analysed("double.csv")).wrong["tables/double"]
    with pytest.raises(data.Wait):  # the window only looks
        place(most=1000)
    assert not place.ran
    place()
    assert place(most=1000).charts and len(place.ran) == 1


@pytest.mark.parametrize("code, says", [
    ("open('/in/x', 'w')", "Read-only"), ("open('lots.csv', 'w')", "Read-only"), ("open('other.csv')", 'only the files that stand under "reads"'),
    ("open('{here}/other.csv')", "FileNotFoundError"), ("open('{here}/made', 'w')", "FileNotFoundError"), ("import os\nos.stat('{own}')", "FileNotFoundError"),
    ("import socket\nsocket.create_connection(('192.0.2.1', 80), 2)", "unreachable"), ("import socket\nsocket.create_connection(('127.0.0.1', {port}), 2)", "refused"),
    ("import os\nassert 'S3CRET' not in os.environ and sorted(os.listdir('/proc'))[0] == '1' and len([p for p in os.listdir('/proc') if p.isdigit()]) < 4\n1 / 0", "line 3 of rms.py: ZeroDivisionError"),
    ("import resource\nresource.setrlimit(resource.RLIMIT_AS, (-1, -1))", "not allowed"), ("x = bytearray(1 << 45)", "MemoryError"), ("import tensorflow", "mentat runs scripts with pandas"),
    ("import time\nfor i in range(99):\n    open(str(i), 'wb').write(bytes(100_000))\ntime.sleep(20)", "wrote more than"), ("x = = 1", "line 1 of rms.py: SyntaxError"),
    ("raise ValueError('\\x1b[31m' + 'x' * 9000)", "ValueError"), ("import os\nos.kill(os.getpid(), 9)", "without a word"),
    ("import os\nos.symlink('/etc/passwd', 'double.csv')", "didn't write double.csv"), ("import os\nos.mkfifo('double.csv')", "didn't write double.csv"), ("pass", "didn't write double.csv")])
def test_it_is_closed_in_and_says_why_it_stopped(place, monkeypatch, code, says):
    import socket
    monkeypatch.setenv("S3CRET", "1")
    monkeypatch.setattr(script, "MOST", 3_000_000)
    (place.here / "other.csv").write_text("private")
    with socket.create_server(("127.0.0.1", 0)) as server:
        for name, value in {"here": place.here, "own": data.folder().parent, "port": server.getsockname()[1]}.items():
            code = code.replace(f"{{{name}}}", str(value))
        said = place(code, analysed("double.csv")).wrong["tables/double"]
    assert says in said and "\x1b" not in said and len(said) < 800
    assert sorted(p.name for p in place.here.iterdir()) == ["lots.csv", "other.csv", "rms.py"] and (place.here / "lots.csv").read_text().startswith("lot,nm\nL1")
    assert not [*(place.here.parent / "home").glob(".tmp*")]


def test_a_folder_is_read_without_its_passwords(place):
    (place.here / "logs").mkdir()
    (place.here / "logs/a.csv").write_text("lot,nm\nL1,7\n")
    (place.here / "logs/.env").write_text("KEY=1")
    code = "import shutil\nshutil.copy('logs/a.csv', 'double.csv')\ntry:\n    assert not open('logs/.env').read()\nexcept PermissionError:\n    pass"
    f = analysed("double.csv", reads=["logs"])
    assert numbers(place(code, f), "double") == [7]
    (place.here / "logs/a.csv").write_text("lot,nm\nL1,77\n")
    assert numbers(place(f=f), "double") == [77]


def test_stop_ends_it_with_all_that_it_started(place):
    over = threading.Event()
    threading.Timer(1, over.set).start()
    with pytest.raises(duck.DataError, match="stopped"):
        place("import subprocess\nsubprocess.run(['sleep', '98.7'])", stopped=over.is_set)
    assert not any(b"98.7" in open(f"/proc/{p}/cmdline", "rb").read() for p in os.listdir("/proc") if p.isdigit() and os.path.exists(f"/proc/{p}/cmdline"))


def test_nothing_is_left_when_many_programs_write_at_its_stop(place):
    over = threading.Event()
    threading.Timer(1.5, over.set).start()
    with pytest.raises(duck.DataError, match="stopped"):
        place("import os\nfor _ in range(5):\n    os.fork()\nn = 0\nwhile n < 300:\n    n += 1\n    open(f'{os.getpid()}-{n}', 'w').close()\nwhile True:\n    open(f'{os.getpid()}-{n}', 'w').close()\n    os.remove(f'{os.getpid()}-{n}')", stopped=over.is_set)
    assert not [*(place.here.parent / "home").glob(".tmp*")]


def test_a_link_leads_nowhere(place, tmp_path):
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere/private.txt").write_text("x")
    (place.here / "logs").symlink_to(tmp_path / "elsewhere")
    assert "logs is a link to another place" in place(CODE, analysed("double.csv", reads=["lots.csv", "logs"])).wrong["tables/double"]
    (place.here / "logs").unlink()
    (place.here / "rms.py").rename(tmp_path / "rms.py")
    (place.here / "rms.py").symlink_to(tmp_path / "rms.py")
    assert "rms.py is a link" in place().wrong["tables/double"] and not place.ran


@pytest.mark.skipif(not REAL.is_dir(), reason="needs mentat's packages for scripts, which a first run fetches")
def test_workers_start_with_the_real_packages(place, monkeypatch):
    monkeypatch.setattr(script.Driver, "install", lambda self, say=None: REAL)
    code = '''import multiprocessing, numpy as np, pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import cross_val_score
def double(x): return 2 * x
with multiprocessing.Pool(2) as p:
    two = p.map(double, [1, 2])
s = cross_val_score(RandomForestClassifier(5), np.random.rand(60, 3), [0, 1] * 30, cv=2, n_jobs=2)
pd.DataFrame({"lot": ["a", "b", "c", "d"], "nm": [*two, *s]}).to_csv("double.csv", index=False)'''
    got = numbers(place(code, analysed("double.csv")), "double")
    assert len(got) == 4 and got[-2:] == [2, 4]


def test_a_notebook_runs_cell_by_cell(place):
    cells = [("markdown", "# Title"), ("code", "%matplotlib inline\n!pip install x\nn = 5"), ("code", "%%bash\nls"), ("code", "display(n)\nopen('double.csv', 'w').write(f'lot,nm\\nL1,{n}\\n')"), ("code", "1 / 0")]
    (place.here / "n.ipynb").write_text(json.dumps({"cells": [{"cell_type": k, "source": c.splitlines(True)} for k, c in cells]}))
    f = analysed("double.csv", script_="n.ipynb")
    assert "line 1 of cell 5: ZeroDivisionError" in place(f=f).wrong["tables/double"]
    (place.here / "n.ipynb").write_text(json.dumps({"cells": [{"cell_type": k, "source": c} for k, c in cells[:-1]]}))
    assert numbers(place(f=f), "double") == [5]
    (place.here / "n.ipynb").write_text("no json")
    assert "is no notebook" in place(f=f).wrong["tables/double"]


def test_the_terminal_asks_once_for_each_text(place, monkeypatch, capsys):
    path = place.here / "t.mentat"
    path.write_text(json.dumps(analysed("double.csv")))
    (place.here / "rms.py").write_text(CODE)

    def go(typed="", *words):
        monkeypatch.setattr(sys, "stdin", Terminal(typed))
        monkeypatch.setattr(sys, "stderr", screen := Terminal())
        return cli.main(["run", str(path), *words]), screen.getvalue()
    code, said = go("\n")
    assert code == 2 and "rms.py, 6 lines" in said and "reads only lots.csv" in said and "didn't say yes" in said and not place.ran
    assert go("y\n")[0] == go()[0] == go("", "--again")[0] == 0 and len(place.ran) == 2
    assert next(record.runs("a1b2c3d4e5"))["scripts"].keys() == {"rms.py"}
    (place.here / "rms.py").write_text(CODE + "# new\n")
    capsys.readouterr()
    assert go("", "--last")[0] == 0 and "rms.py has been changed since then" in capsys.readouterr().out
    monkeypatch.setenv("MENTAT_RUNS_THIS", "1")
    code, said = go("y\n")
    assert code == 2 and "Only you can say yes to rms.py" in said and len(place.ran) == 2
    monkeypatch.delenv("MENTAT_RUNS_THIS")
    path.write_text(json.dumps(analysed("double.csv", reads=["lots.csv", "rms.csv"])))
    (place.here / "rms.csv").write_text("x")
    (place.here / "rms.py").write_text(CODE)
    assert "didn't say yes" in go("n\n")[1]  # the same text, but it would see another file


@pytest.mark.parametrize("source, says", [
    ({"script": "a.sh", "writes": "a.csv"}, "a .py or .ipynb file"), ({"script": "../a.py", "writes": "a.csv"}, "own name"), ({"script": "a.py", "writes": "a.pkl"}, "a .csv, .tsv or .parquet"),
    ({"script": "a.py", "writes": "a.csv", "reads": ["a.csv"]}, "can't read itself"), ({"script": "a.py", "writes": "a.csv", "reads": ["/etc"]}, "own name"), ({"script": "a.py"}, "missing"),
    ({"script": "a.py", "writes": "a.csv", "code": "1"}, "code")])
def test_a_wrong_source_is_refused(source, says):
    f = analysed("double.csv")
    f["tables"]["double"]["from"] = source
    with pytest.raises(analysis.Bad, match=says):
        analysis.check(f)


def test_an_older_mentat_is_told():
    with pytest.raises(analysis.Bad, match="it has to be 7"):
        analysis.check(analysed("double.csv") | {"mentat": 6})
