"""JMP tables without JMP (src/mentat/erg/jmp.py). Every file here is made below, byte by byte: none comes from JMP or from anybody's work."""
import gzip
import struct
import sys
import tracemalloc
from array import array

import pytest

from mentat.erg import duck, jmp

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="DuckDB comes for Linux and WSL")
NONE = float("nan")
# The small table in front that tells an older JMP to give up: one row, one column of four letters
WARNING = (b"\xff\xff\0\0" + struct.pack("<IIHHHHI", 3, 1, 1, 1, 0, 4, 0) + b"Note".ljust(32, b"\0")
           + bytes([2, 2, 0, 0, 4, 0, 0, 0]) + struct.pack("<H", 0) + b"old.")


def records(items) -> bytes:
    return b"".join(struct.pack("<HQ", what, len(data)) + data for what, data in items)


def column(name: str, kinds: tuple, data: bytes, said=(), pack=False) -> bytes:
    if pack:
        zipped = gzip.compress(data)
        data = bytes([kinds[0] & 3 or 1]) + b"\1\0\0\xef\xbe\xfe\xca" + struct.pack("<QQ", len(zipped), len(data)) + zipped
        kinds = ({1: 10, 2: 9}[kinds[0]], *kinds[1:])
    about = records(said)
    return (struct.pack("<H", len(name.encode())) + name.encode() + bytes(kinds) + bytes(5 if kinds[0] in (1, 10) else 4)
            + struct.pack("<HQ", len(said), len(about)) + about + struct.pack("<HI", 0, 0) + data)


def table(rows: int, *columns: bytes, version=7, about=(), letters=b"utf-8") -> bytes:
    info = records(about)
    head = (WARNING + struct.pack("<IQIH", version, rows, len(columns), 0) + struct.pack("<HIHI", 1, 0, 6, len(letters) + 1) + letters + b"\0"
            + struct.pack("<HQ", len(about), len(info)) + info + struct.pack("<I", len(columns)))
    starts, at = [], len(head) + 8 * len(columns)
    for c in columns:
        starts.append(at)
        at += len(c)
    return head + struct.pack(f"<{len(starts)}Q", *starts) + b"".join(columns)


def numbers(name, values, shown=0x63, **more):
    return column(name, (1, 0, 10, shown, shown, 8), array("d", values).tobytes(), **more)


def small(name, values, width, **more):
    return column(name, (1, 1, 10, 0x63, 0x63, width), array({1: "b", 2: "h", 4: "i"}[width], values).tobytes(), **more)


def fixed(name, words, width, **more):
    return column(name, (2, 2, 0, 0, width, 0), b"".join(w.encode().ljust(width, b"\0") for w in words), **more)


def text(name, words, version=7, **more):
    words = [w.encode() for w in words]
    if version == 7:  # every length, then every text
        data = b"\2" + struct.pack("<I", max(map(len, words), default=0)) + array("H", map(len, words)).tobytes() + b"".join(words)
        size = len(data)
    else:  # each text once, the first is empty
        pool = list(dict.fromkeys([b"", *words]))
        data = (b"\1\xbb\x76\x98\xff\1\0\0\0" + struct.pack("<QB", len(pool), 1) + bytes(map(pool.index, words)) + b"\1"
                + b"".join(bytes([len(w)]) + w for w in pool[1:]))
        size = len(data) + 8
    return column(name, (2, 2, 0, 0, 0, 0), struct.pack("<Q", size) + data, **more)


def listed(name, places, words):
    return column(name, (2, 2, 0, 0, 1, 0), bytes(places), [(4, struct.pack("<H", len(words)) + b"".join(w.encode() + b"\0" for w in words))])


def prop(*said: str) -> list:
    return [(7, b"".join(struct.pack("<I", len(s.encode())) + s.encode() for s in said))]


@pytest.fixture
def read(tmp_path, duckdb):
    """What the reader says, and every column's real values as DuckDB gives them back."""
    def go(content: bytes) -> tuple[jmp.Jmp, dict]:
        file, to = tmp_path / "lots.jmp", tmp_path / "lots.parquet"
        file.write_bytes(content)
        found = jmp.convert(file, to)
        picked = ", ".join((c.fix or "{}").replace("{}", duck.name(c.name)) + f" c{i}" for i, c in enumerate(found.columns))
        rows = duck.query(f"SELECT {picked} FROM {duck.text(to)}", [to])[0]
        assert len(rows) == found.rows
        return found, {c.name: [r[f"c{i}"] for r in rows] for i, c in enumerate(found.columns)}
    return go


def test_numbers_and_their_gaps(read):
    _, got = read(table(3, numbers("nm", [1.5, NONE, -2e300]), small("a", [-126, -127, 127], 1), small("b", [-32766, -32767, 5], 2),
                        small("c", [2147483647, -2147483647, 0], 4), numbers("packed", [1, 2, NONE], pack=True)))
    assert got == {"nm": [1.5, None, -2e300], "a": [-126, None, 127], "b": [-32766, None, 5], "c": [2147483647, None, 0], "packed": [1, 2, None]}


@pytest.mark.parametrize("version", [7, 8])
def test_text(read, version):
    words = ["Größe", "", "辛口 🚴", "a" * 200]
    _, got = read(table(4, text("t", words, version), text("packed", words, version, pack=True), fixed("f", ["ab", "", "abc", "ä"], 3), version=version))
    want = [w or None for w in words]
    assert got == {"t": want, "packed": want, "f": ["ab", None, "abc", "ä"]}


def test_a_list_of_allowed_words_gives_the_words(read):
    """Another reader gives the place in the list, which looks like a value."""
    assert read(table(4, listed("tool", [1, 0, 255, 2], ["ETCH01", "ETCH02", "ETCH03"])))[1] == {"tool": ["ETCH02", "ETCH01", None, "ETCH03"]}
    with pytest.raises(duck.DataError):
        read(table(1, listed("tool", [3], ["ETCH01", "ETCH02", "ETCH03"])))


def test_dates_are_exact_and_lengths_of_time_stay_seconds(read):
    fixed_decimals = column("two", (1, 0, 10, 2, 0x63, 8), array("d", [1.25, 2]).tobytes())
    assert not read(table(2, fixed_decimals))[0].notes
    found, got = read(table(2, numbers("day", [jmp.EPOCH + 86400.0, NONE], 0x65), numbers("at", [0.0, jmp.EPOCH + 0.25], 0x69),
                            numbers("took", [90.0, 1.0], 0x6B), numbers("odd", [5.0, 6.0], 0xEE), numbers("bad", [1e300, 0.0], 0x65)))
    assert [str(v).replace("T", " ") for v in got["day"]] == ["1970-01-02 00:00:00", "None"]
    assert [str(v).replace("T", " ")[:22] for v in got["at"]] == ["1904-01-01 00:00:00", "1970-01-01 00:00:00.25"]
    assert got["took"] == [90, 1] and got["odd"] == [5, 6] and got["bad"] == [1e300, 0]
    assert [n.split(" ")[0] for n in found.notes] == ["took:", "odd:", "bad:"]


@pytest.mark.parametrize("rows", [0, jmp.PAGE, jmp.PAGE + 1])
def test_pages(read, rows):
    words = [f"L{i % 300}" for i in range(rows)]
    _, got = read(table(rows, numbers("x", range(rows)), text("t", words), text("z", words, pack=True)))
    assert got["x"] == list(range(rows)) and got["t"] == got["z"] == words


def test_long_text_goes_into_several_pages(read, monkeypatch):
    monkeypatch.setattr(jmp, "BIG", 1000)
    words = [f"{i:050}" for i in range(500)]
    assert read(table(500, text("t", words)))[1]["t"] == words
    assert [n for n, _ in jmp._fit([b"a" * 300] * 5)] == [2, 3]


def test_what_jmp_keeps_beside_the_values(read):
    script = 'Open Database("DSN=fab;UID=me;PWD=hunter2", "SELECT a FROM t"); Distribution(Column(:a));'
    parts = b"\2" + b"\4Site\3Fab" + b"\3" + struct.pack("<I", len(script)) + script.encode()
    found, _ = read(table(1, numbers("a", [1], said=prop("Formula(:b * 2)", 'Units("kPa")')), about=[(99, b"?"), (3, struct.pack("<H", 2) + parts)]))
    assert found.columns[0].said == ["Formula(:b * 2)", 'Units("kPa")'] and found.columns[0].kind == "continuous"
    assert found.scripts == ["Site: Fab", script.replace("hunter2", "[removed]")]


def test_a_script_that_cannot_be_made_safe_is_left_out_with_a_note(read):
    script = 'Password("hunter2'
    about = 3, struct.pack("<H", 1) + b"\3" + struct.pack("<I", len(script)) + script.encode()
    found, _ = read(table(1, numbers("a", [1], said=prop(script, 'Units("kPa")')), about=[about]))
    assert found.scripts == [] and found.columns[0].said == ['Units("kPa")'] and found.notes == [jmp.HIDDEN]


def test_a_table_variable_that_is_a_password(read):
    variables = b"\2\x07api key\x07hunter2\2\4Site\4Site"
    assert read(table(1, numbers("a", [1]), about=[(3, struct.pack("<H", 2) + variables)]))[0].scripts == ["api key: [removed]", "Site: Site"]


def test_old_mac_letters(read):
    assert read(table(1, column("a", (2, 2, 0, 0, 1, 0), b"\x8e"), letters=b"x-mac-roman"))[1] == {"a": ["é"]}


def test_marked_rows_stay_and_are_told(read):
    marks = b"".join(bytes([0, 0, 0, 0, flag, 0, 0, 0]) for flag in (0, 1, 2))
    found, got = read(table(3, numbers("x", [1, 2, 3]), about=[(16, marks)]))
    assert got == {"x": [1, 2, 3], jmp.MARK: [0, 1, 2]} and "1 rows are marked" in found.notes[0]
    assert "couldn't be read" in read(table(3, numbers("x", [1, 2, 3]), about=[(16, marks[:-1])]))[0].notes[0]


@pytest.mark.parametrize("content, why", [
    (b"a,b\n1,2\n" * 9, "isn't a JMP data table"), (b"\0\0\xff\xff" + bytes(99), "very old JMP"), (WARNING, "damaged or cut off"),
    (table(1, numbers("A", [1]), numbers("a", [2])), "same name"), (table(1, numbers("", [1])), "same name"),
    (table(1, numbers("a", [1]), letters=b"shift-jis"), "letters are kept as shift-jis"), (table(1, column("a", (7, 0, 0, 0, 0, 0), b"")), "kind that isn't known"),
    (table(1, numbers("a", [1])) + b"x", "at its end"), (table(1, small("a", [1], 1, said=[(4, b"\0\0")])), "unknown way"),
    (table(1 << 40, numbers("a", [1])), "damaged|add up"),
    (table(1, column("only marks", (3, 0, 0, 0, 0, 0), b"")), "no columns with values"),
    (table(2, column("a", (1, 0, 10, 0x63, 0x63, 8), array("d", [1, 2, 3]).tobytes(), pack=True)), "don't add up"),
    (table(3, column("a", (1, 0, 10, 0x63, 0x63, 8), array("d", [1, 2]).tobytes(), pack=True)), "don't add up"),
    (table(1, numbers("a", [1, 2], pack=True).replace(struct.pack("<Q", 16), struct.pack("<Q", 8))), "damaged"),
    (table(1, numbers("a", [1.5], pack=True)[:-8] + b"\0" * 8), "damaged"),
    (table(1, numbers("a", [1])).replace(struct.pack("<Q", len(table(1)) + 8), struct.pack("<Q", len(table(1)) + 7)), "where the file says"),
    (table(2, column("a", (2, 2, 0, 0, 0, 0), struct.pack("<Q", 8) + b"\1" + struct.pack("<I", 1) + b"\1\1x")), "doesn't add up"),
    (table(1, text("a", ["x"], 8).replace(struct.pack("<QB", 2, 1), struct.pack("<QB", 3, 1)), version=8), "doesn't add up"),
    (table(1, text("a", ["x"], 8).replace(struct.pack("<QB", 2, 1), struct.pack("<QB", 1, 1)), version=8), "doesn't add up"),
    (table(1, listed("a", [0], ["x"]).replace(b"\1\0x\0", b"\2\0x\0")), "doesn't add up")])
def test_refuses_what_it_does_not_know(read, tmp_path, content, why):
    with pytest.raises(duck.DataError, match=why):
        read(content)
    assert not (tmp_path / "lots.parquet").exists()


def test_a_cut_or_changed_file_never_crashes_it(tmp_path):
    rows = 20
    good = table(rows, numbers("x", range(rows)), numbers("z", range(rows), pack=True), text("t", ["ab"] * rows), text("tz", ["ab"] * rows, pack=True),
                 listed("w", [0, 1] * 10, ["red", "blue"]))
    file, to = tmp_path / "x.jmp", tmp_path / "x.parquet"

    def fine(content: bytes) -> bool:
        file.write_bytes(content)
        try:
            return bool(jmp.convert(file, to))
        except duck.DataError:
            return False
    assert fine(good) and not any(fine(good[:n]) for n in range(len(good)))
    for at in range(len(good) - 8):
        fine(good[:at] + b"\xff" * 8 + good[at + 8:])
        fine(good[:at] + bytes([good[at] ^ 4]) + good[at + 1:])


def test_a_small_file_cannot_fill_the_disk(read, monkeypatch):
    monkeypatch.setattr(jmp, "PAGE", 1000)
    monkeypatch.setattr(jmp._Parquet, "write", lambda self, *a, write=jmp._Parquet.write: (setattr(self, "most", 20 * 1000), write(self, *a)))
    with pytest.raises(duck.DataError, match="far more"):
        read(table(50_000, numbers("x", [0] * 50_000, pack=True)))


def packed(name: str, kinds: tuple, kind: int, data: bytes) -> bytes:
    zipped = gzip.compress(data, 1)
    return column(name, kinds, bytes([kind]) + b"\1\0\0\xef\xbe\xfe\xca" + struct.pack("<QQ", len(zipped), len(data)) + zipped)


def test_a_place_in_an_empty_list_of_words_is_refused(read):
    with pytest.raises(duck.DataError):
        read(table(1, listed("tool", [0], [])))
    assert read(table(1, listed("tool", [255], [])))[1] == {"tool": [None]}


def test_small_numbers_have_the_width_of_their_kind_packed_or_not(read):
    raw = bytes([1, 2, 3, 4, 5, 6, 7, 8])
    for content in (column("a", (255, 1, 10, 0x63, 4, 1), raw), packed("a", (10, 1, 10, 0x63, 4, 1), 255, raw)):
        with pytest.raises(duck.DataError):
            read(table(2, content))
    assert read(table(8, packed("a", (10, 1, 10, 0x63, 1, 1), 255, raw)))[1] == {"a": list(raw)}


@pytest.mark.parametrize("version", [7, 8])
def test_a_small_file_cannot_fill_the_memory(tmp_path, monkeypatch, version):
    monkeypatch.setattr(jmp, "MOST", 1 << 24)
    monkeypatch.setattr(jmp, "BIG", 1 << 21)
    many, long = 60, 1_000_000
    if version == 8:
        text = b"\1\xbb\x76\x98\xff\1\0\0\0" + struct.pack("<QBBB", many + 1, 1, 1, 4) + (struct.pack("<I", long) + b"\xf0" * long) * many
        rows, text = 1, struct.pack("<Q", len(text) + 8) + text
    else:
        rows, text = 1, struct.pack("<QBII", 0, 4, 0, many * long) + b"\xf0" * (many * long)
    file = tmp_path / "bomb.jmp"
    file.write_bytes(table(rows, packed("t", (9, 2, 0, 0, 0, 0), 2, text), version=version, letters=b"x-mac-roman"))
    tracemalloc.start()
    try:
        with pytest.raises(duck.DataError, match="larger than mentat reads at once|don't add up"):
            jmp.convert(file, tmp_path / "bomb.parquet")
        assert tracemalloc.get_traced_memory()[1] < 5 * jmp.MOST
    finally:
        tracemalloc.stop()


def test_many_empty_texts_count_as_memory_too(tmp_path, monkeypatch):
    monkeypatch.setattr(jmp, "MOST", 1 << 22)
    rows = 200_000
    text = b"\1\xbb\x76\x98\xff\1\0\0\0" + struct.pack("<QB", rows + 1, 4) + bytes(4 * rows) + b"\1" + bytes(rows)
    file = tmp_path / "many.jmp"
    file.write_bytes(table(rows, packed("t", (9, 2, 0, 0, 0, 0), 2, struct.pack("<Q", len(text) + 8) + text), version=8))
    with pytest.raises(duck.DataError, match="larger than mentat reads at once"):
        jmp.convert(file, tmp_path / "many.parquet")


def test_a_skipped_packed_column_cannot_unpack_to_gigabytes(read, tmp_path, monkeypatch):
    raw_len = 500 * 1024 * 1024
    zipped = gzip.compress(b"\0" * raw_len, compresslevel=9)
    bomb = column("marks", (10, 0, 0, 0, 0, 0), bytes([3]) + b"\1\0\0\xef\xbe\xfe\xca" + struct.pack("<QQ", len(zipped), raw_len) + zipped)
    jmp_bytes = table(1, bomb, numbers("x", [1.0]))
    unpacked, orig_more = 0, jmp._Packed._more

    def count_more(self, n):
        nonlocal unpacked
        got = orig_more(self, n)
        unpacked += len(got)
        return got
    monkeypatch.setattr(jmp._Packed, "_more", count_more)
    with pytest.raises(duck.DataError, match="far more"):
        read(jmp_bytes)
    assert unpacked <= 20 * len(jmp_bytes)
    assert read(table(1, packed("marks", (10, 0, 0, 0, 0, 0), 3, bytes(8)), numbers("x", [1.0])))[1] == {"x": [1.0]}
