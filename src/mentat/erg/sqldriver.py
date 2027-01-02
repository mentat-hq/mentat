"""Asks a SQL Server through Microsoft's driver, as a program of its own: sqlserver.py starts it with `python -I -S`, and nothing of mentat is loaded here.

One query, then it ends. In come one JSON object with where to sign in and the query, and a line once mentat has looked at the columns. Out go "in",
"columns", "rows", then "done" or "error". The Parquet file to write comes as an open one, because its name could lead elsewhere by now.
Nothing is ever committed. Whoever wants it to stop ends this program, and the server rolls back."""
import json
import os
import re
import sys
import threading

GROUP_BYTES, GROUP_ROWS = 48 << 20, 122_880  # the rows that go into the file together: DuckDB's own number, or fewer if they are wide
LONGEST = 16_000_000  # bytes of one text
looked = threading.Event()  # mentat has looked at the columns


def tell(said: str, /, **more) -> None:
    out.write(json.dumps({"is": said, **more}) + "\n")
    out.flush()


def ask(cursor, sql: str, *values: str):
    """All values go as nvarchar. The server reads them by the types that the query says."""
    import mssql_python as driver
    cursor.setinputsizes([(driver.SQL_WVARCHAR, 0, 0)] * len(values))
    return cursor.execute(sql, values) if values else cursor.execute(sql)


def made(said: str):
    """The type in the file for one of SQL Server's, and how a column becomes it."""
    import pyarrow as pa
    import pyarrow.compute as pc
    kind, text = said.partition("(")[0].lower(), pa.large_string()

    def cast(to):
        return to, lambda c: c.cast(to, safe=False)  # only parts of a second get lost: SQL Server keeps seven digits, the file six
    if kind in ("decimal", "numeric"):
        return cast(pa.decimal128(*map(int, re.findall(r"\d+", said))))
    if kind == "real":  # stored with 7 digits: 0.1 stays 0.1, and doesn't become 0.10000000149011612
        return pa.float64(), lambda c: c.cast(pa.float32()).cast(text).cast(pa.float64())
    if kind in ("char", "nchar"):  # the server fills them up with blanks
        return text, lambda c: pc.utf8_rtrim(c.cast(text), characters=" ")
    if kind == "uniqueidentifier":
        return text, lambda c: pc.utf8_lower(c.cast(text))
    if kind in ("binary", "varbinary", "timestamp", "rowversion"):
        return text, lambda c: pa.array([None if v is None else "0x" + v.hex() for v in c.to_pylist()], text)
    return cast({"bit": pa.int16(), "tinyint": pa.int16(), "smallint": pa.int16(), "int": pa.int32(), "bigint": pa.int64(), "money": pa.decimal128(19, 4), "smallmoney": pa.decimal128(10, 4),
                 "float": pa.float64(), "date": pa.date32(), "time": pa.time64("us"), "datetime": pa.timestamp("us"), "datetime2": pa.timestamp("us"), "smalldatetime": pa.timestamp("us"),
                 "datetimeoffset": pa.timestamp("us", "UTC")}.get(kind, text))


def answer(q: dict, file) -> None:
    import mssql_python as driver
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    connection = driver.connect(q["connect"], autocommit=False)
    database, writes = ask(connection.cursor(), q["who"]).fetchone()
    tell("in", database=database, writes=bool(writes))
    found = [list(row) for row in ask(connection.cursor(), q["describe"], *q["look"]).fetchall()]
    tell("columns", columns=found)
    looked.wait()
    kinds = {name: made(said) for name, said, *_ in found}
    schema = pa.schema([(name, kind) for name, (kind, _) in kinds.items()])
    if q["make"]:  # a temporary table for each long list (inputs.py), which goes with the connection
        ask(connection.cursor(), q["make"])
        for sql, listed in q["fill"]:
            ask(connection.cursor(), sql, listed)
    cursor = ask(connection.cursor(), q["query"], *q["values"])
    held, size, rows = [], 0, 0
    with pq.ParquetWriter(file, schema, compression="zstd") as parquet:
        def write():
            table = pa.concat_tables(held)
            parquet.write_table(table, row_group_size=table.num_rows)
            held.clear()
            tell("rows", rows=rows)
        for batch in cursor.arrow_reader(batch_size=64 if any("(max)" in said or said in ("text", "ntext") for _, said, *_ in found) else 8192):
            for column in batch.columns:
                if (pa.types.is_large_string(column.type) or pa.types.is_string(column.type)) and (pc.max(pc.binary_length(column)).as_py() or 0) > LONGEST:
                    return tell("long")
            held.append(pa.Table.from_arrays([how(c) for c, (_, how) in zip(batch.columns, kinds.values(), strict=True)], schema=schema))
            rows, size = rows + batch.num_rows, size + held[-1].nbytes
            if size >= GROUP_BYTES or sum(map(len, held)) >= GROUP_ROWS:
                write()
                size = 0
        if held:
            write()
    file.flush()
    tell("done", rows=rows, more=bool(cursor.nextset()))


def listen() -> None:
    """mentat never closes its end while it waits. If it was ended itself, nobody else would stop this program, at the sign-in or in the query."""
    while sys.stdin.readline():
        looked.set()
    os._exit(1)


def main() -> None:
    q = json.loads(sys.stdin.readline())
    sys.path.insert(0, q["driver"])
    threading.Thread(target=listen, daemon=True).start()
    with os.fdopen(int(sys.argv[1]), "wb") as file:
        try:
            answer(q, file)
        except Exception as e:
            number = -e.errno if isinstance(e, OSError) and e.errno else getattr(e, "native_error", None) or 0
            tell("error", number=number, said=str(getattr(e, "ddbc_error", "") or e))
    out.flush()
    os._exit(0)  # the connection ends here, and with it the query


if __name__ == "__main__":
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # whatever else is said goes past mentat
    main()
