"""Asks Snowflake through its Python driver, as a program of its own: snowflake.py starts it with `python -I -S`, and nothing of mentat is loaded here.

It signs in once and then takes one question after the other, so that nobody signs in again for each query. One JSON object per line. In come where
to sign in, the questions, an answer to each "ask" (a kept sign-in, or whether a page could be opened) and a "stop". After a sign-in goes out "who", for each question "in",
"columns", "rows", then "done" or "error". The file to write comes as an open one through a socket, because its name could lead elsewhere by now.
When its input ends, it stops the query on the server, signs off and goes."""
import base64
import collections
import concurrent.futures
import ctypes
import datetime
import hashlib
import itertools
import json
import os
import queue
import re
import secrets
import socket
import sys
import threading
import time

KINDS = {0: "NUMBER", 1: "FLOAT", 2: "VARCHAR", 3: "DATE", 6: "TIMESTAMP_LTZ", 7: "TIMESTAMP_TZ", 8: "TIMESTAMP_NTZ", 11: "BINARY", 12: "TIME", 13: "BOOLEAN"}
HARMLESS = {"SELECT", "USAGE", "REFERENCES", "MONITOR", "READ"}
GROUP_BYTES, GROUP_ROWS = 48 << 20, 122_880  # the rows that go into the file together: DuckDB's own number, or fewer if they are wide
IDLE = 4 * 3600  # seconds without a question, after which Snowflake has ended the sign-in anyway
DIFFERS = 390309  # Snowflake's number for a kept sign-in that is another user's
OTHER, FAILED = 1_000_001, 1_000_002  # mentat's own, beside Snowflake's and the system's: somebody else signed in, and the page or what follows it failed
# An administrator of the account can turn this sign-in off, and then only the page says so, in words of its own
OFF = ("If the page showed an error, this account may not allow this sign-in. Then sign in once through your company, in a terminal: mentat run FILE --company --user NAME. "
       "A key file works too.")
CLIENT = "LOCAL_APPLICATION"  # Snowflake's built-in one for programs on a person's computer. Its secret is its name
questions, answers, one_line, one_ask = queue.Queue(), queue.Queue(), threading.Lock(), threading.Lock()


class Stopped(Exception):
    pass


class Failed(Exception):
    def __init__(self, said: str, errno: int = FAILED):
        super().__init__(said)
        self.errno = errno


class Now:
    """What is going on, for the thread that listens."""
    connection = query = None
    asked = stopped = 0
    wanted = False  # the driver wants a page, and mentat opens its own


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
    """Where the driver keeps a sign-in: with mentat, not in its own file. One from Snowflake's own page has the user and the role in its name instead of the driver's hash of both."""
    who = ""
    new: dict | None = None  # what came of a page, until it is sure that the right person signed in there

    def name(self, name: str) -> str:
        return Kept.who and json.dumps([Kept.who, "lasting" if "refresh" in name.lower() else "short"]) or name

    def get_password(self, service, name):
        return (ask("find", name=self.name(name)) if Kept.new is None else Kept.new.get(self.name(name))) or None

    def set_password(self, service, name, secret):
        if Kept.new is None:
            ask("put", name=self.name(name), secret=secret)
        else:
            Kept.new[self.name(name)] = secret

    def delete_password(self, service, name):
        if Kept.new is not None:
            Kept.new.pop(self.name(name), None)
        elif not (Kept.who and "refresh" in name.lower()):  # the driver also drops a good lasting one when a proxy or a hotel's network answers in Snowflake's place. The next one takes its place
            ask("drop", name=self.name(name))


def page(url: str) -> None:
    if not ask("page", url=url):
        raise RuntimeError("no page")


def no_page(url: str) -> None:
    Now.wanted = True
    raise RuntimeError("mentat opens the page")


def safe(word) -> str:
    """An error's short name. Anything longer could hold a name or a secret."""
    return str(word) if re.fullmatch(r"[a-z_]{1,40}", str(word)) else "an error"


def sign_in_page(connect: dict) -> tuple[str, dict]:
    """The user who signs in on Snowflake's own page, and the tokens for them, by the steps of OAuth with PKCE. Not by the driver: it doesn't say who signed in, and
    keeps nothing unless it knows the name before."""
    import http.server  # here, as mentat itself reads the numbers above
    import ssl
    import urllib.error
    import urllib.parse
    import urllib.request

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *_):  # a code or a token goes to the account's own address and no other
            return None
    at = f"https://{connect['account'].replace('_', '-')}.snowflakecomputing.com/oauth/"
    trust = ssl.create_default_context(cafile=connect.get("custom_root_store_path"))
    # Python 3.13 and newer also refuse a trusted root, or a certificate under it, that doesn't follow RFC 5280 to the letter, as many companies' own don't.
    # The driver takes them, so the sign-in would be all that fails
    trust.verify_flags &= ~ssl.VERIFY_X509_STRICT
    opener = urllib.request.build_opener(Stay, urllib.request.HTTPSHandler(context=trust))
    authorize, exchange = connect.get("oauth_authorization_url", f"{at}authorize"), connect.get("oauth_token_request_url", f"{at}token-request")  # others only in tests/snowflake_check.py
    try:  # before the person signs in for nothing
        opener.open(authorize, timeout=15).close()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise Failed(f"There is no Snowflake account at {connect['account']}.") from None
        if e.code in (401, 403, 407) or e.code >= 500:
            raise Failed(f"{connect['account']} can't be reached: something on the way there, or Snowflake, answers with HTTP {e.code}. Check the VPN or the proxy.") from None
    except OSError as e:
        if isinstance(getattr(e, "reason", e), ssl.SSLCertVerificationError):
            raise Failed(f"{connect['account']} shows a certificate that this computer doesn't trust. If your company looks into encrypted connections, "
                         "set the variable SSL_CERT_FILE to the file with its root certificates.") from None
        raise Failed(f"{connect['account']} can't be reached: {getattr(e, 'reason', e)}. Check the VPN or the address.") from None
    state, proof, got, came = secrets.token_urlsafe(24), secrets.token_urlsafe(48), {}, threading.Event()
    asks = {"response_type": "code", "client_id": CLIENT, "scope": connect["oauth_scope"], "state": state, "code_challenge_method": "S256",
            "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(proof.encode()).digest()).decode().rstrip("=")}

    class Back(http.server.BaseHTTPRequestHandler):
        timeout = 5

        def do_GET(self):
            said = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            ours = secrets.compare_digest(said.get("state", "").encode(), state.encode()) and ("code" in said or "error" in said)
            if ours and said.get("error") == "invalid_scope" and asks["scope"].startswith("refresh_token"):  # an account that gives no lasting ones: the same page again, for a short one
                asks["scope"] = asks["scope"].removeprefix("refresh_token").strip()
                self.send_response(302)
                self.send_header("Location", f"{authorize}?{urllib.parse.urlencode({k: v for k, v in asks.items() if v})}")
                return self.end_headers()
            if ours and not got:
                got.update(said)
            text = b"You can close this page and go back to mentat." if ours else b"mentat waits for the sign-in."
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(text)))
            self.end_headers()
            self.wfile.write(text)
            if ours:
                came.set()

        def log_message(self, *_):
            pass
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Back) as server:
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        asks["redirect_uri"] = f"http://127.0.0.1:{server.server_port}/"
        try:
            page(f"{authorize}?{urllib.parse.urlencode(asks)}")
            while not came.wait(0.2):  # mentat ends this program after its own time
                go_on()
        finally:
            server.shutdown()
    if "code" not in got:
        raise Failed(f"The sign-in on Snowflake's page ended with {safe(got.get('error'))}. {OFF}")
    tell("came")  # the time for the person ends here
    body = urllib.parse.urlencode({"grant_type": "authorization_code", "code": got["code"], "redirect_uri": asks["redirect_uri"], "code_verifier": proof}).encode()
    headers = {"Authorization": f"Basic {base64.b64encode(f'{CLIENT}:{CLIENT}'.encode()).decode()}", "Accept": "application/json"}
    for _ in range(2):
        try:
            with opener.open(urllib.request.Request(exchange, body, headers), timeout=30) as r:
                said = json.load(r)
            return said["username"], {"lasting": said.get("refresh_token", ""), "short": said["access_token"]}
        except urllib.error.HTTPError as e:
            try:
                why = safe(json.load(e)["error"])
            except (ValueError, KeyError, TypeError, OSError):
                why = f"HTTP {e.code}"
            break
        except OSError as e:  # once more, as the code still counts
            why = type(getattr(e, "reason", e)).__name__
        except (ValueError, KeyError, TypeError):
            why = "an answer that mentat doesn't know"
            break
    raise Failed(f"Snowflake's page signed somebody in, but the sign-in didn't arrive here: {why}.")


def quoted(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def named(name: str) -> str:
    """As the driver takes it at a sign-in: Snowflake turns a plain name into capitals, any other has to be exact."""
    return name if re.fullmatch(r'[A-Za-z_][\w$]*|"(?:[^"]|"")*"', name, re.ASCII) else quoted(name)


def spelled(name: str) -> str:
    """The database that named() opens, as Snowflake spells it: in capitals, unless it goes there in quotes."""
    return name.upper() if named(name) == name else name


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
    own, kept = connect["authenticator"] == "OAUTH_AUTHORIZATION_CODE", Kept()
    set_token_cache_backend(kept)

    def start(**who):
        Now.connection = driver.connect(**connect | who, open_external_browser_callback=no_page if own else page, paramstyle="qmark", autocommit=False, arrow_number_to_decimal=True,
                                        server_session_keep_alive=False)
    if own:
        on_page(start, connect)
    else:
        start()
    user, role, warehouse = Now.connection.cursor().execute("SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE()").fetchone()
    if own:
        right_one(connect["user"], user)
    for name, secret in (Kept.new or {}).items():
        ask("put", name=name, secret=secret)
    Kept.new = None
    return {"user": user, "role": role, "own": quoted(warehouse) if warehouse else "", "at": None}


def on_page(start, connect: dict) -> None:
    """Signs in by what is kept of Snowflake's own page, else by the page. Snowflake takes the user's name here and not the login name, often an email address, so `is` keeps whose that is."""
    asked, role = connect["user"], connect.get("role", "")
    who = lambda user: json.dumps([user.casefold(), role.upper() if re.fullmatch(r"[A-Za-z_][\w$]*", role, re.ASCII) else role])
    if name := "@" in asked and whose(asked) or asked:
        Kept.who, sorts = who(name), ("refresh", "access")
        if any([Kept().get_password("", sort) for sort in sorts]):
            try:
                return start(user=name)
            except Exception as e:
                if getattr(e, "errno", None) == DIFFERS:  # the driver leaves these where they are
                    for sort in sorts:
                        ask("drop", name=Kept().name(sort))
                elif not Now.wanted:
                    raise
    user, new = sign_in_page(connect)
    if "@" not in asked:
        right_one(asked, user)
    Kept.who = who(user)
    Kept.new = {json.dumps([Kept.who, sort]): secret for sort, secret in new.items() if secret}
    start(user=user)


def right_one(asked: str, user: str) -> None:
    """Whether this user is the one who was asked for. An email address counts for the user whose login name it is, and can be a user's name too."""
    if not asked or asked.casefold() == user.casefold():
        return
    if "@" not in asked:
        raise Failed(user, OTHER)
    if whose(asked) != user:
        if login_name(Now.connection.cursor(), user).casefold() != asked.casefold():
            raise Failed(user, OTHER)
        ask("put", name=f"{asked.casefold()} is", secret=user)


def whose(email: str) -> str:
    """The user that an email address signed in before, in whatever letters it was typed. An older mentat kept it as it was typed."""
    return ask("find", name=f"{email.casefold()} is") or email != email.casefold() and ask("find", name=f"{email} is") or ""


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
    if q.get("look"):
        return tell("done", rows=0, writes=True, spent={})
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
                if not where:
                    where = sign_in(first["connect"])
                    tell("who", account=where["user"])  # before the database and the warehouse, which can be wrong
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
