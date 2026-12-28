"""Files of gigabytes: the tools load only the part they show (bigfile.py)."""
import shutil
import subprocess
import tracemalloc

import pytest

from mentat import bigfile, churn, context, outline, plan
from mentat.workspace import MAX_TOOL_OUTPUT, Workspace
from test_agent import FakeUI

CSV = "".join(f"{i},{i * 7}.5,name {i}\n" for i in range(1, 5001))


@pytest.fixture
def ws(tmp_path, monkeypatch):
    monkeypatch.setattr(bigfile, "LIMIT", 1000)
    monkeypatch.setattr(bigfile, "_CHUNK", 256)   # so lines and line ends fall across two of them
    return Workspace(tmp_path.resolve(), FakeUI())


def _numbered(out: str) -> list[str]:
    return [ln for ln in out.splitlines() if not ln.startswith("...")]


@pytest.mark.parametrize("codec", ["utf-8", "utf-8-sig", "utf-16", "utf-32"])
@pytest.mark.parametrize("end", ["\n", "\r\n"])
def test_a_part_far_down_is_the_same_as_in_a_small_file(ws, monkeypatch, codec, end):
    text = "".join(f"é line {i} ઊ一\n" if i % 9 else "\n" for i in range(1, 900))
    (ws.root / "a.txt").write_bytes(text.replace("\n", end).encode(codec))
    for start, stop in ((1, 3), (256, 300), (640, 700), (895, 2000), (899, 899)):
        big = _numbered(ws.read_file("a.txt", start, stop))
        monkeypatch.setattr(bigfile, "LIMIT", 1 << 30)
        assert big == _numbered(ws.read_file("a.txt", start, stop)) and big
        monkeypatch.setattr(bigfile, "LIMIT", 1000)


def test_windows_letters_are_read(ws):
    (ws.root / "a.txt").write_bytes("café “x”\n".encode("cp1252") * 300)
    assert _numbered(ws.read_file("a.txt", 299)) == ["  299 café “x”", "  300 café “x”"]


@pytest.mark.parametrize("tail, count", [("", 5000), ("no line end", 5001)])
def test_past_the_end_says_how_many_lines_there_are(ws, tail, count):
    (ws.root / "a.csv").write_text(CSV + tail)
    assert ws.read_file("a.csv", 5002) == f"error: [fix-arg] a.csv has only {count} lines."
    assert ("no line end" in ws.read_file("a.csv", 4990)) == bool(tail)


def test_the_note_on_what_was_shown_is_never_cut_off(ws):
    (ws.root / "wide.csv").write_text((",".join(["12.5"] * 200) + "\n") * 500)
    (ws.root / "one.json").write_text("[" + "1, " * 100_000 + "1]")
    (ws.root / "short.txt").write_text("a\n" * 2_000_000)
    for name, start, what in (("wide.csv", 1, "lines 1-6"), ("one.json", 1, "only the start of line 1, which is very long"),
                              ("short.txt", 1_999_000, "lines 1999000-1999299")):
        out = ws.read_file(name, start)
        assert len(out) < MAX_TOOL_OUTPUT and f"(showing {what}. {name} is " in out and out.endswith(")")


def test_reads_do_not_load_the_file(ws, monkeypatch):
    monkeypatch.setattr(bigfile, "_CHUNK", 1 << 20)
    (ws.root / "a.csv").write_text("".join(f"{i}{',12.5' * 80}\n" for i in range(1, 40_001)))   # 16 MB
    pins = context.Store(ws.root)
    monkeypatch.setattr(shutil, "which", lambda name: None)   # without ripgrep
    guard = churn.RereadGuard()
    tracemalloc.start()
    ws.read_file("a.csv")
    ws.read_file("a.csv", 39_000, 39_010)
    ws.outline("a.csv")
    ws.search("no such text", "a.csv")
    guard.check({"path": "a.csv", "start": 1, "end": 9}, ws.root / "a.csv")
    pins._pin_text({"path": "a.csv"})
    assert "39000: 39000," in pins._pin_text({"path": "a.csv", "start": 39_000, "end": 39_001})[1]
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert peak < 6 << 20


def test_stop_ends_a_long_look_for_a_line(ws, monkeypatch):
    (ws.root / "a.csv").write_text(CSV)
    monkeypatch.setattr(ws, "_stopped", lambda: True)
    assert ws.read_file("a.csv", 4000).startswith("STOPPED")


def test_outline_of_a_big_file_points_to_search(ws, monkeypatch):
    monkeypatch.setattr(outline, "outline", None)
    (ws.root / "a.csv").write_text("lot,yield\n" + CSV)
    out = ws.outline("a.csv")
    assert "too big for an outline. Use search(" in out and out.endswith("1 lot,yield")


def test_edits_leave_a_big_file_alone(ws, monkeypatch):
    f = ws.root / "a.csv"
    f.write_text(CSV)
    ws.unread.add(f)
    for out in (ws.replace_in_file("a.csv", "1,7.5,name 1\n", "x\n"), ws.replace_lines("a.csv", 1, 1, "1,7.5,name 1", "x"),
                ws.append_file("a.csv", "x\n"), ws.write_file("a.csv", "x\n")):
        assert "nothing written. a.csv is" in out and "too big for the edit tools" in out
    assert f.read_text() == CSV and not ws.undo
    assert not plan.needs_plan(f, "append_file", {"content": "x\n" * 99})   # else it plans first and is refused after that
    ok, why = plan.check(plan.Plan(files=["a.csv"], symbols=[], steps=["add a row"]), lambda name: ws.root / name)
    assert not ok and "leave it out" in why


@pytest.mark.parametrize("rg", [True, False])
def test_search_in_a_file_that_is_one_long_line(ws, monkeypatch, rg):
    if rg and not shutil.which("rg"):
        pytest.skip("no ripgrep here")
    if not rg:
        monkeypatch.setattr(shutil, "which", lambda name: None)
    (ws.root / "one.json").write_text("[" + "1, " * 700_000 + "1]\nnext\n")
    assert ws.search("1, 1", "one.json").startswith(("1:[1, 1", "one.json:1:"))
    if rg:   # rg hands over no more than fits, whatever the line holds
        real, sizes = subprocess.run, []
        monkeypatch.setattr(subprocess, "run", lambda *a, **k: (r := real(*a, **k), sizes.append(len(r.stdout)))[0])
        ws.search("1, 1", "one.json")
        assert sizes[0] < 2 * MAX_TOOL_OUTPUT
    assert "2:next" in ws.search("next", "one.json").replace(" ", "")


def test_a_search_that_takes_too_long_says_so(ws, monkeypatch):
    def slow(cmd, **k):
        raise subprocess.TimeoutExpired(cmd, 60)
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/rg")
    monkeypatch.setattr(subprocess, "run", slow)
    assert "took over 60 seconds" in ws.search("x")


def test_paging_through_wide_rows_is_no_re_read(ws):
    f = ws.root / "wide.csv"
    f.write_text((",".join(["12.5"] * 300) + "\n") * 500)
    guard, start = churn.RereadGuard(), 1
    for _ in range(5):
        args = {"path": "wide.csv", "start": start, "end": 150}
        assert not guard.check(args, f)
        out = ws.read_file(**args)
        guard.record(args, f, out)
        start += len(_numbered(out))
    assert start == 21
    guard.check({"path": "wide.csv", "start": 1, "end": 10**12}, f)   # and a huge end is no endless count


def test_a_changed_big_file_may_be_read_again(ws):
    f = ws.root / "a.csv"
    f.write_text(CSV)
    guard, args = churn.RereadGuard(), {"path": "a.csv", "start": 1, "end": 9}
    for _ in range(2):
        assert not guard.check(args, f)
        guard.record(args, f, ws.read_file("a.csv", 1, 9))
    assert guard.check(args, f).startswith("NOT READ")
    f.write_text(CSV + "one more\n")
    assert not guard.check(args, f)


def test_windows_letters_that_come_late_are_read(ws):
    (ws.root / "a.txt").write_bytes(b"plain\n" * 300 + "café “x”\n".encode("cp1252") * 3)
    assert _numbered(ws.read_file("a.txt", 300)) == ["  300 plain", *(f"  {n} café “x”" for n in (301, 302, 303))]
    (ws.root / "b.txt").write_bytes(b"plain\n" * 300 + "caf\u00e9 \u4e00\n".encode() * 3)
    assert _numbered(ws.read_file("b.txt", 302)) == ["  302 café 一", "  303 café 一"]
    (ws.root / "c.txt").write_bytes(b"plain\n" * 300 + "café".encode() + b"\xff\n")   # one stray byte
    assert _numbered(ws.read_file("c.txt", 301)) == ["  301 café\ufffd"]


def test_utf_16_without_a_mark_is_read(ws):
    (ws.root / "a.txt").write_bytes(CSV.encode("utf-16-le"))
    assert _numbered(ws.read_file("a.txt", 4999)) == [f" {n} {n},{n * 7}.5,name {n}" for n in (4999, 5000)]


def test_search_without_ripgrep_in_very_long_lines(ws, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name, **kw: None)
    part = 1 << 20
    (ws.root / "a.txt").write_text("needle " + ("x" * part + " needle ") * 60 + "\nneedle two\n")
    assert [h.split(": ")[0] for h in ws.search("needle", "a.txt").splitlines()] == ["a.txt:1", "a.txt:2"]
    (ws.root / "b.txt").write_text("x" * (part - 3) + "needle" + "x" * 10 + "\n")   # across two parts
    assert ws.search("needle", "b.txt").startswith("b.txt:1: ")
    assert ws.search("^needle", "b.txt") == ws.search("^x{3}n", "b.txt") == "(no matches)"


def test_the_same_wide_rows_are_not_read_again_and_again(ws):
    p = ws.root / "wide.csv"
    p.write_text((",".join(["12.5"] * 200) + "\n") * 500)
    guard, args = churn.RereadGuard(), {"path": "wide.csv", "start": 1, "end": 300}   # shows lines 1 to 6
    for _ in range(2):
        assert not guard.check(args, p)
        guard.record(args, p, ws.read_file("wide.csv", 1, 300))
    assert "lines 1-6 2 times" in guard.check(args, p)
    assert not guard.check(args, p)   # asked again right after the note
    assert not guard.check({**args, "start": 7}, p)
