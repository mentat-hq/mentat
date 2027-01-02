"""What each `mentat run` leaves behind (src/mentat/erg/record.py), and `mentat run FILE --last`."""
import contextlib
import datetime
import io
import json
import stat
import sys

import pytest
from test_erg_runfile import FILE, NAME, server  # noqa: F401 - a fixture

from mentat import cli
from mentat.erg import record, runfile, snowflake, sqlfetch
from mentat.erg.readonly import ReadError

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
CSV = {"mentat": 1, "id": "c1b2c3d4e5", "version": 3, "name": "Widths", "inputs": [{"name": "most", "ask": "At most", "type": "number", "start": 900}],
       "tables": {"r": {"from": {"file": "r.csv"}, "expect": {"tool": {"kind": "category"}, "w": {"kind": "number"}, "h": {"kind": "number"}}, "steps": [{"id": "s1", "step": "keep", "where": [["w", "<", "{most}"]]}]},
                  "gone": {"from": {"file": "gone.csv"}, "expect": {"w": {"kind": "number"}}}},
       "charts": {"box": {"title": "Up to {most}", "table": "r", "chart": {"chart": "compare", "y": "w", "group": "tool"}}, "dots": {"title": "Dots", "table": "r", "chart": {"chart": "scatter", "x": "h", "y": "w"}},
                  "all": {"title": "All", "table": "r", "chart": {"chart": "histogram", "y": "w"}}}}


@pytest.fixture
def go(server, tmp_path, capsys):  # noqa: F811
    """Runs the command on a file, and gives its code, what it printed and the newest record."""
    (tmp_path / "r.csv").write_text("tool,w,h\n" + "".join(f"{'AB'[i % 2]},{100 + i % 7 + i % 2 * 9},{i % 5}\n" for i in range(60)))
    (tmp_path / "gone.csv").write_text("w\n1\n2\n")
    (tmp_path / "c.mentat").write_text(json.dumps(CSV))

    def go(name, *words):
        code = cli.main(["run", str(tmp_path / name), *words])
        return code, capsys.readouterr(), next(record.runs((CSV if name == "c.mentat" else FILE)["id"]), None)
    return go


def files():
    return sorted(record.folder().rglob("*.json"))


def test_a_run_leaves_its_result_and_last_shows_the_same(go, tmp_path):
    assert go("c.mentat", "--last")[0] == 2 and not files()
    code, ran, told = go("c.mentat", "--with", "most=950")
    assert code == 0 and told["format"] == 1 and told["state"] == "good" and told["inputs"] == told["asked"] == {"most": 950} and told["file"] == str(tmp_path / "c.mentat") and told["version"] == 3
    assert told["tables"]["r"] | {"said": 0} == {"from": "", "read": "", "rows": 60, "said": 0} and told["databases"] == {} and told["by"] == "hand"
    box = told["charts"]["box"]
    assert box["title"] == "Up to 950" and [v["g"] for v in box["values"]] == ["B", "A"] and box["values"][1]["m"] == pytest.approx(sum(100 + i % 7 for i in range(0, 60, 2)) / 30)
    assert box["test"]["p"] < 0.05 and box["test"]["pairs"][0]["gap"] == pytest.approx(box["values"][0]["m"] - box["values"][1]["m"])
    assert {"slope", "r", "p"} <= set(told["charts"]["dots"]["values"][0]) and told["charts"]["all"]["values"][0]["n"] == 60
    keys = {n: (c["chart"]["chart"], set(c["values"][0])) for n, c in told["charts"].items()}  # a page and a schedule read these names: one that goes or means something else raises FORMAT
    assert box["from"] == "r" and keys["box"][0] == "compare" and {"g", "n", "k", "m", "v", "low", "mid", "high", "least", "most"} <= keys["box"][1]
    assert {"g", "n", "r", "slope", "low", "high", "p"} <= keys["dots"][1] and {"g", "n", "gaps", "m", "s", "q"} <= keys["all"][1]
    (file,) = files()
    assert stat.S_IMODE(file.stat().st_mode) == 0o400 and stat.S_IMODE(file.parent.stat().st_mode) == stat.S_IMODE(record.folder().stat().st_mode) == 0o700 and list(file.parent.iterdir()) == [file]
    before = file.read_bytes()
    code, again, _ = go("c.mentat", "--last")
    assert code == 0 and again.out.endswith(ran.out) and ": good.\n" in again.out and ran.err.endswith(again.err) and "s1 kept 60 of 60 rows" in again.err and files() == [file] and file.read_bytes() == before


def test_what_went_wrong_is_in_it_and_last_names_the_good_run_before(go, tmp_path):
    go("c.mentat")
    (tmp_path / "gone.csv").unlink()
    code, ran, told = go("c.mentat")
    assert code == 1 and told["state"] == "partly" and "no file gone.csv" in told["wrong"]["tables/gone"] and len(told["charts"]) == 3
    _, again, _ = go("c.mentat", "--last")
    assert ": partly.\n" in again.out and "The last good run was on" in again.out and ran.err.endswith(again.err) and "no file gone.csv" in again.err
    for words in (["--with", "most=many"], ["--with", "most"], ["--chart", "nope"], ["--role", "X"]):  # typed wrong: nothing ran
        assert go("c.mentat", *words)[0] == 2 and len(files()) == 2
    (tmp_path / "c.mentat").write_text(json.dumps(CSV | {"tables": CSV["tables"] | {"gone": CSV["tables"]["gone"] | {"expect": {"w": {"kind": "number", "min": 5}}}}}))
    _, again, _ = go("c.mentat", "--last")
    assert "has been changed since" in again.out


def test_last_is_about_this_file_and_goes_with_no_other_option(go, tmp_path):
    go("c.mentat", "--chart", "all")
    (tmp_path / "copy.mentat").write_text(json.dumps(CSV))
    assert "Only these charts were asked for: all." in go("c.mentat", "--last")[1].out
    assert f"It was a run of {tmp_path / 'c.mentat'}, which has the same id." in cli_out(go, "copy.mentat")
    go("copy.mentat")
    assert "same id" not in cli_out(go, "copy.mentat") and "Only these" in cli_out(go, "c.mentat")
    (tmp_path / "sub").mkdir()
    assert go("sub/../c.mentat", "--last")[1].out == cli_out(go, "c.mentat")
    assert go("c.mentat", "--last", "--again")[0] == 2 and cli.main(["run", str(tmp_path), "--last"]) == 2 and len(files()) == 2


def cli_out(go, name):
    return go(name, "--last")[1].out


def test_a_run_that_is_stopped_or_breaks_off_leaves_one_too(go, monkeypatch):
    for error, why in ((KeyboardInterrupt, "It was stopped."), (RuntimeError, "mentat broke off: RuntimeError.")):
        with monkeypatch.context() as here:
            here.setattr(runfile.run.Run, "go", lambda *a, error=error, **k: (_ for _ in ()).throw(error("with a S3cret")))
            with contextlib.suppress(error):  # cli.py says goodbye after Ctrl+C itself
                go("c.mentat")
        told = next(record.runs(CSV["id"]))
        assert told["state"] == "failed" and told["why"] == why


def test_a_record_that_cannot_be_kept_costs_nobody_the_result(go, tmp_path):
    (tmp_path / "own").mkdir()
    (tmp_path / "own/runs").write_text("")
    code, ran, _ = go("c.mentat")
    assert code == 0 and "Up to 900" in ran.out and "This run left no record" in ran.err


# ---- databases ----
def test_who_read_the_database_and_when_but_no_password(go, server, tmp_path, monkeypatch):  # noqa: F811
    key = tmp_path / "k.p8"
    key.write_text("-----BEGIN ENCRYPTED PRIVATE KEY-----")
    monkeypatch.setenv("PRIVATE_KEY_PASSPHRASE", "S3cret")
    assert go("t.mentat", "--user", "QC", "--role", "READER", "--key-file", str(key))[2]["databases"] == {NAME: {"sign_in": "key file", "user": "QC", "role": "READER", "connected": True}}
    code, _, told = go("t.mentat")  # the password is missing now, and nobody is there to type it
    assert code == 2 and told["state"] == "waits for sign-in" and told["databases"] == {NAME: {"sign_in": "key file", "user": "QC", "role": "READER", "waits": True}} and "has a password" in told["wrong"]["tables/r"]
    assert not [f for f in files() if b"S3cret" in f.read_bytes()]


def test_nobody_has_signed_in_yet(go):
    code, _, told = go("t.mentat")
    assert code == 2 and told["state"] == "waits for sign-in" and "has never signed in" in told["why"]
    assert f"{NAME}: nobody has signed in yet." in cli_out(go, "t.mentat")


def test_since_when_a_sign_in_on_the_page_is_remembered(go, server, tmp_path, monkeypatch):  # noqa: F811
    class Terminal(io.StringIO):
        def isatty(self):
            return True
    answers, remembered = snowflake.read, []

    def read(address, login, sql, to, *, page, **more):
        if not remembered:
            if not page:
                raise snowflake.PageNeeded("Snowflake wants QC to sign in in the browser.")
            page("https://acme.example/?token=S3cret")
            remembered.append(1)
            more["hello"]("QC")
            more["say"](0, None)
            raise ReadError("There is no column x.")
        return answers(address, login, sql, to, page=page, **more)
    monkeypatch.setattr(snowflake, "read", read)
    monkeypatch.setattr(snowflake.starter, "open_link", lambda url: None)
    with monkeypatch.context() as here:
        here.setattr(sys, "stdin", Terminal())
        here.setattr(sys, "stderr", Terminal())
        since = go("t.mentat", "--user", "QC")[2]["databases"][NAME]["since"]
        assert next(record.runs(FILE["id"]))["state"] == "failed"  # the query did, not the sign-in
        assert go("t.mentat", "--user", "QC")[2]["databases"][NAME]["since"] == since
    assert abs(datetime.datetime.now(datetime.UTC) - datetime.datetime.fromisoformat(since)) < datetime.timedelta(minutes=5)
    # that day long ago
    kept = record.folder().with_name("signins.json")
    assert list(json.loads(kept.read_text()).values()) == [since] and stat.S_IMODE(kept.stat().st_mode) == 0o600
    kept.write_text(json.dumps({json.dumps([NAME, "QC", "", False]): "2026-11-01T08:00:00+00:00"}))
    told = go("t.mentat", "--again")[2]
    assert told["state"] == "good" and told["databases"][NAME] == {"sign_in": "page", "user": "QC", "role": "", "since": "2026-11-01T08:00:00+00:00", "connected": True} and told["tables"]["r"]["read"] >= since
    told = go("t.mentat")[2]  # the rows that are still here
    assert told["state"] == "good" and "connected" not in told["databases"][NAME]
    remembered.clear()
    code, _, told = go("t.mentat", "--again")
    assert code == 2 and told["state"] == "waits for sign-in" and told["databases"][NAME]["waits"] and told["databases"][NAME]["since"] == "2026-11-01T08:00:00+00:00"
    assert "signed in there on 2026-11-01" in cli_out(go, "t.mentat")
    assert go("t.mentat", "--again", "--role", "R2")[2]["databases"][NAME]["since"] == ""
    assert not [f for f in files() if b"S3cret" in f.read_bytes()]


@pytest.mark.parametrize("why, state", [(sqlfetch.NoPassword("x"), "waits for sign-in"), (ReadError("x"), "failed")])
def test_only_what_the_person_can_mend_by_signing_in_waits(go, server, monkeypatch, why, state):  # noqa: F811
    monkeypatch.setattr(snowflake, "read", lambda *a, **k: (_ for _ in ()).throw(why))
    assert go("t.mentat", "--user", "QC")[2]["state"] == state


# ---- keeping and reading ----
def at(days, **more):
    return record.write(record.folder().parent.parent / "c.mentat", CSV, record.now() - datetime.timedelta(days=days), **{"state": "failed"} | more)


def test_old_records_go_with_all_beside_them_but_not_the_newest_and_the_newest_good_one(server):  # noqa: F811
    good, part, lost = at(200, state="good"), at(150, state="good", only=["box"]), at(120)
    other = record.write(record.folder() / "x", CSV | {"id": "z1b2c3d4e5"}, record.now() - datetime.timedelta(days=300), state="failed")
    beside = lost.with_suffix(".note.json")
    beside.write_text("{}")
    assert set(files()) == {good, lost, other, beside} and not part.exists()  # lost is still the newest
    new = at(1)
    assert set(files()) == {good, other, new}
    better = at(0, state="good")
    assert set(files()) == {other, new, better}


def test_a_reader_passes_over_what_it_does_not_know(go, server, capsys):  # noqa: F811
    slot = at(0, state=record.SKIPPED, why="a newer one is due", slot="2027-01-04T06:00", by="schedule")
    told = next(record.runs(CSV["id"]))
    assert told["state"] == "skipped" and told["slot"] == "2027-01-04T06:00" and ": skipped.\n" in cli_out(go, "c.mentat")
    slot.with_name("20990101T000000000000Z-abcd.json").write_text('{"cut off')
    slot.with_name("20980101T000000000000Z-abcd.json").write_text(json.dumps({"format": 1, "start": "2098-01-01T00:00:00+00:00", "file": told["file"], "new": {"a": 1}, "charts": {"x": {"text": "H.", "new": 2}}}))
    assert "H." in cli_out(go, "c.mentat")
    slot.with_name("20980201T000000000000Z-abcd.json").write_text(json.dumps({"format": 2, "start": "2098-02-01T00:00:00+00:00", "mentat": "0.3.1"}))
    assert cli.main(["run", told["file"], "--last"]) == 2 and "recorded by mentat 0.3.1, which is newer" in capsys.readouterr().err


def test_the_values_of_a_chart_are_plain_and_not_too_many():
    found = record.chart.Answer("h", rows=[{"g": "x" * 200, "v": float("inf"), "x": datetime.datetime(2027, 1, 1)}] + [{"v": i} for i in range(9000)])
    told = record._chart(found)
    assert told["of"] == 9001 and len(told["values"]) == record.VALUES and told["values"][0] == {"g": "x" * 80, "v": None, "x": "2027-01-01T00:00:00"} and told["values"][-1] == {"v": 8999}


def test_a_very_long_list_is_kept_as_its_first_values_and_a_hash():
    lots = [f"L{i}" for i in range(2001)]
    told = record._brief({"lots": lots, "typed": ", ".join(lots), "few": lots[:2000], "picks": [["lot", "in", lots]], "n": 5})
    assert told["lots"] == told["typed"] == told["picks"][0][2] and (told["lots"]["first"], told["lots"]["of"], len(told["lots"]["sha256"])) == (lots[:3], 2001, 64)
    assert told["few"] == lots[:2000] and told["n"] == 5
