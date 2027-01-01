"""Asks Snowflake through its Python driver, as a program of its own: snowflake.py starts it with `python -I -S`, and nothing of mentat is loaded here.

It signs in once and then takes one question after the other, so that nobody signs in again for each query. One JSON object per line. In come where
to sign in, the questions, an answer to each "ask" (a kept sign-in, or whether a page could be opened) and a "stop". For each question go out "in",
"columns", "rows", then "done" or "error". The file to write comes as an open one through a socket, because its name could lead elsewhere by now.
When its input ends, it stops the query on the server, signs off and goes."""
import collections
import concurrent.futures
import ctypes
import datetime
import itertools
import json
import os
import queue
import re
import socket
import sys
import threading
import time

KINDS = {0: "NUMBER", 1: "FLOAT", 2: "VARCHAR", 3: "DATE", 6: "TIMESTAMP_LTZ", 7: "TIMESTAMP_TZ", 8: "TIMESTAMP_NTZ", 11: "BINARY", 12: "TIME", 13: "BOOLEAN"}
HARMLESS = {"SELECT", "USAGE", "REFERENCES", "MONITOR", "READ"}
GROUP_BYTES, GROUP_ROWS = 48 << 20, 122_880  # the rows that go into the file together: DuckDB's own number, or fewer if they are wide
IDLE = 4 * 3600  # seconds without a question, after which Snowflake has ended the sign-in anyway
NOBODY = "mentat-first-sign-in"  # for the driver, which keeps a sign-in only with a user name. Snowflake refuses it, and then says who signed in
DIFFERS, OTHER = 390309, 1  # Snowflake's number for a sign-in that is another user's, and mentat's own once it is known whose
questions, answers, one_line, one_ask = queue.Queue(), queue.Queue(), threading.Lock(), threading.Lock()


class Stopped(Exception):
    pass


class Other(Exception):
    """Somebody else signed in on the page than the one who was asked for."""
    errno = OTHER


class Now:
    """What is going on, for the thread that listens."""
    connection = query = None
    asked = stopped = 0


def tell(said: str, /, **more) -> None:
    with one_line:
        out.write(json.dumps({"is": said, **more}) + "\n")
        out.flush()


def ask(what: str, **more):
    with one_ask:
        tell("ask", what=what, **more)
        return answers.get()


def abort() -> None:
    """The query ends on the server too. Called again once its number is known, if the stop came before."""
    if Now.query:
        try:
            Now.connection.cursor().abort_query(Now.query)
        except Exception:  # the server ends it by itself, by the time that was given or some minutes after the connection
            pass


def go_on() -> None:
    if Now.stopped == Now.asked:
        abort()
        raise Stopped


def listen() -> None:
    for line in sys.stdin:
        match json.loads(line):
            case {"answer": it}:
                answers.put(it)
            case {"stop": number}:
                Now.stopped = number
                if number == Now.asked:
                    threading.Thread(target=abort, daemon=True).start()
            case it:
                questions.put(it)
    leave()


def leave() -> None:
    threading.Timer(5, os._exit, [3]).start()
    abort()
    if Now.connection:
        try:
            Now.connection.close()
        except Exception:
            pass
    os._exit(0)  # not after the driver's own threads


class Kept:
    """Where the driver keeps a sign-in: with mentat, not in its own file. Under the user and the role instead of the driver's hash of both, as the user can turn out later."""
    who, new = "", None  # new: what came of a page, until it is known who signed in there

    def name(self, name: str) -> str:
        return f"{Kept.who} {re.sub(r'[^0-9A-Za-z]?[0-9a-f]{64}$', '', name)}"

    def get_password(self, service, name):
        return ask("find", name=self.name(name)) or None

    def set_password(self, service, name, secret):
        if Kept.new is None:
            ask("put", name=self.name(name), secret=secret)
        else:
            Kept.new[name] = secret

    def delete_password(self, service, name):
        ask("drop", name=self.name(name))


def page(url: str) -> None:
    if not ask("page", url=url):
        raise RuntimeError("no page")
    Kept.new = {}


def quoted(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def named(name: str) -> str:
    """As the driver takes it at a sign-in: Snowflake turns a plain name into capitals, any other has to be exact."""
    return name if re.fullmatch(r'[A-Za-z_][\w$]*|"(?:[^"]|"")*"', name, re.ASCII) else quoted(name)


def parts(name: str) -> list[str]:
    """FAB."My.Schema".LOTS as three names, without their quotes."""
    return [p[1:-1].replace('""', '"') if p[0] == '"' else p for p in re.findall(r'"(?:[^"]|"")*"|[^.]+', name)]


def writes(cursor, user: str, role: str, database: str) -> bool:
    """Whether this sign-in could change something in the database, by its role, one that this holds, or a right of its own. Also if that can't be told."""
    others = json.loads(cursor.execute("SELECT CURRENT_SECONDARY_ROLES()").fetchone()[0] or "{}")
    if others.get("roles") or others.get("value") not in (None, "", "NONE"):
        return True
    left, seen = [("ROLE", quoted(role)), ("ROLE", '"PUBLIC"'), ("USER", quoted(user))], set()
    while left:
        who = left.pop()
        if who in seen:
            continue
        seen.add(who)
        if len(seen) > 20:
            return True
        cursor.execute(f"SHOW GRANTS TO {who[0]} {who[1]}")
        at = {c.name.lower(): i for i, c in enumerate(cursor.description)}
        rows = cursor.fetchall()
        if who[0] == "USER" and "privilege" not in at:  # only the roles that the user may take, and this session has taken one
            continue
        for row in rows:
            right, on, what = (str(row[at[c]]) for c in ("privilege", "granted_on", "name"))
            on = on.replace("_", " ")
            if on in ("ROLE", "DATABASE ROLE"):
                # a database role holds rights in its own database only, and PUBLIC has a dozen in SNOWFLAKE that take 13 s to look through
                if right == "USAGE" and who[0] != "USER" and (on == "ROLE" or parts(what)[0] == database or len(parts(what)) != 2):
                    left.append((on, ".".join(map(quoted, parts(what) if on != "ROLE" else [what.strip('"')]))))
            elif right == "MANAGE GRANTS" or parts(what)[:1] == [database] and (right not in HARMLESS or on == "PROCEDURE"):
                return True
    return False


def give_back() -> None:
    """Freed memory goes back to the system, where the C library is one that keeps it otherwise."""
    try:
        ctypes.CDLL(None).malloc_trim(0)
    except (AttributeError, OSError, TypeError):  # not Linux with glibc
        pass


def together(batches):
    """5,000 columns come 3 to 29 rows at a time, and all the small arrays of a piece held ten times what is in them. So a few batches at a time become one."""
    import pyarrow as pa
    while few := list(itertools.islice(batches, 4)):
        few = pa.Table.from_batches(few).combine_chunks().to_batches()
        give_back()
        yield from few


def pieces(left: list, downloads: int, most: int, wide: bool = False):
    """The rows, piece by piece as Snowflake cut them, with the next ones already on their way: so many at once, and no more megabytes than `most`.
    The driver's own way holds twice as many pieces as it has downloads, however large, and doesn't keep to its client_memory_limit."""
    from snowflake.connector._internal.arrow_stream_utils import create_table_iterator, release_arrow_stream
    left, coming, size, pool = left[::-1], collections.deque(), 0, concurrent.futures.ThreadPoolExecutor(downloads)
    try:
        while left or coming:
            while left and len(coming) < downloads and (not coming or size + (left[-1].uncompressed_size or 0) <= most << 20):
                size += left[-1].uncompressed_size or 0
                coming.append(pool.submit(left.pop().populate_data))
            while not concurrent.futures.wait([coming[0]], 0.5).done:
                go_on()
            piece = coming.popleft().result()
            how = {"number_to_decimal": True, "force_microsecond_precision": True}
            if wide:
                yield from together(create_table_iterator(piece._take_arrow_stream_ptr(), context=piece._arrow_context, use_core_arrow=piece._use_core_arrow, **how))
            else:
                yield from piece.to_arrow(**how).to_batches()
            size -= piece.uncompressed_size or 0
            del piece
    finally:  # the driver doesn't free by itself what was fetched and never unpacked
        pool.shutdown(wait=False, cancel_futures=True)
        for f in coming:
            f.add_done_callback(lambda f: f.cancelled() or f.exception() or release_arrow_stream(f.result()._arrow_stream_ptr))
        concurrent.futures.wait(coming, 2)  # so that they don't add to the next query's


def most_memory(again: bool = False) -> int:
    """The most megabytes that this program held since it was last asked to begin again. 0 where the system doesn't say."""
    try:
        if again:
            with open("/proc/self/clear_refs", "w") as f:
                f.write("5")
        with open("/proc/self/status") as f:
            return next((int(line.split()[1]) >> 10 for line in f if line.startswith("VmHWM")), 0)
    except OSError:
        return 0


def sign_in(connect: dict) -> dict:
    """Where the session stands: who it is, its role, and the warehouse that it has by itself."""
    import snowflake.connector as driver
    from snowflake.connector.token_cache import set_token_cache_backend
    asked, role, token = connect["user"], connect.get("role", ""), ""
    own = connect["authenticator"] == "OAUTH_AUTHORIZATION_CODE"  # Snowflake's own page, which takes the user's name and not the login name, often an email address
    name = own and "@" in asked and ask("find", name=f"{asked} is") or asked or NOBODY
    Kept.who, kept, how = f"{name} {role}", Kept(), {"open_external_browser_callback": page, "paramstyle": "qmark", "autocommit": False, "arrow_number_to_decimal": True, "server_session_keep_alive": False}
    set_token_cache_backend(kept)
    try:
        Now.connection = driver.connect(**connect | {"user": name}, **how)
    except Exception as e:
        token = next((secret for name, secret in (Kept.new or {}).items() if "AccessToken" in name), "")
        if not own or getattr(e, "errno", None) != DIFFERS or not token:
            raise
        Now.connection = driver.connect(**{k: v for k, v in connect.items() if k not in ("user", "oauth_scope")} | {"authenticator": "OAUTH", "token": token, "client_store_temporary_credential": False}, **how)
    user, role, warehouse = Now.connection.cursor().execute("SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE()").fetchone()
    if token and asked:
        if "@" not in asked or login_name(Now.connection.cursor(), user).casefold() != asked.casefold():
            raise Other(user)
        ask("put", name=f"{asked} is", secret=user)
    if token:
        Kept.who = f"{user} {connect.get('role', '')}"
    new, Kept.new = Kept.new or {}, None
    for name, secret in new.items():
        kept.set_password("", name, secret)
    return {"user": user, "role": role, "own": quoted(warehouse) if warehouse else "", "at": None}


def login_name(cursor, user: str) -> str:
    """Everyone may see their own."""
    return next((str(value) for what, value, *_ in cursor.execute(f"DESC USER {quoted(user)}").fetchall() if str(what).upper() == "LOGIN_NAME"), "")


def use(cursor, where: dict, q: dict) -> str:
    """Goes to the database, schema and warehouse of this question, and says the database as the server spells it."""
    at = (q["database"], q["schema"], q["warehouse"])
    if where["at"] != at:
        where["at"] = None
        for kind, name in (("DATABASE", q["database"]), ("SCHEMA", q["schema"]), ("WAREHOUSE", q["warehouse"] or where["own"])):
            if name:
                cursor.execute(f"USE {kind} {named(name)}")
        where["at"] = at
    return cursor.execute("SELECT CURRENT_DATABASE()").fetchone()[0]


def answer(q: dict, where: dict, file) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq
    give_back()  # what a stopped query held
    most_memory(again=True)
    cursor, spent, clock = Now.connection.cursor(), {}, time.monotonic
    database = use(cursor, where, q)
    tell("in", database=database, account=where["user"])
    make = {"date": lambda s: ("DATE", datetime.date.fromisoformat(s)), "datetime": lambda s: ("TIMESTAMP_NTZ", datetime.datetime.fromisoformat(s)),
            "varchar": str, "nvarchar": str}
    values = [make.get(kind, lambda s: ("FIXED", s))(text) for kind, text in q["values"]]
    found = [(c.name, KINDS.get(c.type_code) if c.type_code or c.scale is not None else None, c.precision, c.scale) for c in cursor.describe(q["sql"], values) or []]
    if not ask("columns", columns=[(name, f"NUMBER({p},{s})" if kind == "NUMBER" else kind) for name, kind, p, s in found]):
        raise Stopped
    kinds = {"FLOAT": pa.float64(), "VARCHAR": pa.string(), "DATE": pa.date32(), "TIMESTAMP_LTZ": pa.timestamp("us", "UTC"), "TIMESTAMP_TZ": pa.timestamp("us", "UTC"),
             "TIMESTAMP_NTZ": pa.timestamp("us"), "BINARY": pa.binary(), "TIME": pa.time64("us"), "BOOLEAN": pa.bool_()}
    schema = pa.schema([(name, kinds.get(kind) or (pa.int64() if not s and p <= 18 else pa.decimal128(p, s))) for name, kind, p, s in found])  # not by batch, whose numbers have the smallest type that fits
    go_on()
    began, wait = clock(), 0.05
    Now.query = cursor.execute_async(q["sql"], values, statement_parameters={"STATEMENT_TIMEOUT_IN_SECONDS": q["timeout"]})["queryId"]
    go_on()
    while Now.connection.is_still_running(Now.connection.get_query_status_throw_if_error(Now.query)):  # the driver's own waiting looks again only after up to 5 s
        time.sleep(wait)
        wait = min(max(wait, (clock() - began) / 10), 1)  # at most a tenth late
        go_on()
    cursor.query_result(Now.query)
    spent["snowflake"] = clock() - began
    rows, waited, wrote, held, size, others = 0, 0.0, 0.0, [], 0, time.process_time() - time.thread_time()
    left = cursor.get_result_batches() or []
    of = sum(b.rowcount or 0 for b in left)
    tell("rows", rows=0, of=of)
    wide = len(schema) > 1000
    batches = pieces(left, q["downloads"], q["waiting"] // (4 if wide else 1), wide)
    with pq.ParquetWriter(file, schema, compression="zstd") as parquet:
        def write():
            table = pa.concat_tables(held)
            parquet.write_table(table, row_group_size=table.num_rows)
            held.clear()
            tell("rows", rows=rows, of=of)
        while True:
            began = clock()
            batch = next(batches, None)
            waited += (now := clock()) - began
            go_on()
            if batch is not None:
                # Snowflake keeps nine digits of a second, the file six
                held.append(pa.Table.from_arrays([c.cast(f.type, safe=f.type != kinds["TIME"]) for c, f in zip(batch.columns, schema, strict=True)], schema=schema))
                rows, size = rows + batch.num_rows, size + held[-1].nbytes
            if held and (batch is None or size >= GROUP_BYTES or sum(map(len, held)) >= GROUP_ROWS):
                write()
                size = 0
            wrote += clock() - now
            if batch is None:
                break
    file.flush()
    Now.query = None
    # Downloads and unpacking run side by side in the driver's threads. What these computed is the unpacking
    spent |= {"waiting": waited, "unpacking": time.process_time() - time.thread_time() - others, "writing": wrote, "megabytes": most_memory()}
    try:
        could = writes(cursor, where["user"], where["role"], database)
    except Exception:  # not every role may see its rights
        could = True
    tell("done", rows=rows, writes=could, spent=spent)


def main() -> None:
    first, files = json.loads(sys.stdin.readline()), socket.socket(fileno=int(sys.argv[1]))
    sys.path.insert(0, first["driver"])
    threading.Thread(target=listen, daemon=True).start()
    where = None
    while True:
        try:
            q = questions.get(timeout=IDLE)
        except queue.Empty:
            leave()
        with os.fdopen(socket.recv_fds(files, 1, 1)[1][0], "wb") as file:
            Now.asked = q["number"]
            try:
                where = where or sign_in(first["connect"])
                answer(q, where, file)
            except Exception as e:
                tell("error", signed=bool(where), number=(getattr(e, "errno", None) or 0) * (-1 if isinstance(e, OSError) else 1), said=str(getattr(e, "raw_msg", "") or e))
                if not where:
                    leave()
            finally:
                Now.query = None


if __name__ == "__main__":
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # whatever else is said, such as the address to sign in, goes past mentat
    main()
