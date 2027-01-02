"""Rows from Snowflake (src/mentat/erg/snowflake.py, snowdriver.py) with a stand-in for its driver, which tests/snowflake_check.py replaces by the real one."""
import base64
import datetime
import hashlib
import http.server
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest

from mentat.erg import keep, snowflake
from mentat.erg.address import Address
from mentat.erg.readonly import ReadError
from mentat.erg.snowflake import Login, PageNeeded

FAB = Address("snowflake", "acme-plant1", "fab")
KEY = Login("QC", role="READER", warehouse="WH", key_file="/keys/k.p8", key_password="S3cret")
ME = Login("QC")
# It reads what to do from `plan`, and writes what it was asked into `asked`
DRIVER = '''
import hashlib, json, pathlib, time
here = pathlib.Path(__file__).parents[2]
def plan(): return json.loads((here / "plan").read_text())
def note(**what):
    with open(here / "asked", "a") as f: f.write(json.dumps(what, default=str) + "\\n")
class Error(Exception):
    def __init__(self, said, errno): self.raw_msg, self.errno = said, errno
class Column:
    def __init__(self, name, type_code, precision=None, scale=None): self.name, self.type_code, self.precision, self.scale = name, type_code, precision, scale
def connect(open_external_browser_callback, **how):
    from . import token_cache
    note(connect=how)
    time.sleep(plan().get("hang", 0))
    if "key" in plan(): raise Error(*plan()["key"])
    if how["authenticator"] not in ("SNOWFLAKE_JWT", "OAUTH"):
        short, lasts = (f"v2.{kind}.{hashlib.sha256(how['user'].encode()).hexdigest()}" for kind in ("OauthAccessToken", "OauthRefreshToken"))
        kept = token_cache.kept.get_password("s", short)
        if kept in plan().get("refused", []):
            token_cache.kept.delete_password("s", short)
            kept = None
        if not kept:
            if how["authenticator"] == "OAUTH_AUTHORIZATION_CODE":
                long = token_cache.kept.get_password("s", lasts)
                if long in plan().get("refused", []):
                    token_cache.kept.delete_password("s", lasts)
                    long = None
                if not long: open_external_browser_callback("https://acme.example/the-driver's-own")
            else:
                for _ in range(plan().get("pages", 1)): open_external_browser_callback("https://acme.example/sign-in")
            time.sleep(plan().get("person", 0))
            token_cache.kept.set_password("s", short, "T0ken")
            if how["authenticator"] != "OAUTH_AUTHORIZATION_CODE": token_cache.kept.set_password("s", lasts, "L0ng")
        if how["authenticator"] == "OAUTH_AUTHORIZATION_CODE" and how["user"].upper() != plan().get("user", ["QC"])[0]: raise Error("differs", 390309)
    return Connection()
stopped = False
class Connection:
    def cursor(self): return Cursor()
    def close(self): note(closed=True)
    def is_still_running(self, status): return status
    def get_query_status_throw_if_error(self, query):
        if stopped: raise Error("canceled", 604)
        return time.monotonic() < self.ready if hasattr(self, "ready") else setattr(Connection, "ready", time.monotonic() + plan().get("slow", 0)) or True
class Cursor:
    def execute(self, sql):
        if sql.startswith("USE"):
            note(use=sql)
            if sql in plan().get("closed", []): raise Error("Object does not exist, or operation cannot be performed.", 2043)
            return
        self.rows = [[plan().get("session") or plan().get("user", ["QC"])[0], "READER", "OWN"]] if "CURRENT_USER" in sql else [["NAME", "x"], ["LOGIN_NAME", plan().get("user", ["QC"])[-1]]] if "DESC USER" in sql else [["FAB"]] if "DATABASE" in sql else [[plan().get("secondary", '{"roles":"","value":""}')]]
        if "ended" in plan() and "DATABASE()" in sql and not (here / "again").exists():
            (here / "again").touch()
            raise Error("Authentication token has expired.", plan()["ended"])
        if sql.startswith("SHOW"):
            if "grants" not in plan(): raise Error("no", 3001)
            self.description = [Column(c, 2) for c in ("privilege", "granted_on", "name")]
            if "TO USER" in sql and not plan().get("own"): self.description = [Column("role", 2)]
            self.rows = plan()["grants"].get(sql.removeprefix("SHOW GRANTS TO "), [])
        return self
    def fetchone(self): return self.rows[0]
    def fetchall(self): return self.rows
    def describe(self, sql, values):
        note(describe=sql, values=values)
        if "error" in plan(): raise Error(*plan()["error"])
        return [Column(*c) for c in plan()["columns"]]
    def execute_async(self, sql, values, statement_parameters):
        global stopped
        stopped = False
        Connection.__dict__.get("ready") and delattr(Connection, "ready")
        time.sleep(plan().get("sending", 0))
        note(run=statement_parameters)
        return {"queryId": "q1"}
    def abort_query(self, query):
        global stopped
        note(aborted=query)
        stopped = not plan().get("deaf")
    def query_result(self, query): time.sleep(plan().get("deaf", 0))
    def get_result_batches(self): return [Piece(n) for n in plan().get("pieces", [])]
class Piece:
    def __init__(self, n): self.n, self.rowcount, self.uncompressed_size, self._arrow_stream_ptr = n, n, 60 << 20, 1
    def populate_data(self):
        note(fetch=self.n)
        time.sleep(plan().get("stalls", 0))
        return self
    def to_arrow(self, **how):
        if self.n == 0: raise Error(*plan()["late"])
        return self
    def to_batches(self): return [Rows(self.n, plan()["columns"])]
class Rows:
    def __init__(self, n, columns): self.num_rows, self.columns = n, [Cells(n) for _ in columns]
class Cells:
    def __init__(self, n): self.n = n
    def cast(self, kind, safe): return self
'''
ARROW = '''
class Field:
    def __init__(self, name, type): self.name, self.type = name, type
class schema(list):
    def __init__(self, of): super().__init__(Field(*f) for f in of)
def __getattr__(name): return lambda *a: [name, *a]
class Table:
    nbytes = 30 << 20
    def __init__(self, n): self.num_rows = n
    def __len__(self): return self.num_rows
    @classmethod
    def from_arrays(cls, columns, schema): return cls(columns[0].n)
def concat_tables(some): return Table(sum(t.num_rows for t in some))
'''
PARQUET = '''
import json
class ParquetWriter:
    def __init__(self, file, schema, compression): self.f = file; self.f.write((json.dumps([[[f.name, f.type] for f in schema], compression]) + "\\n").encode())
    def __enter__(self): return self
    def __exit__(self, *_): pass
    def write_table(self, table, row_group_size): self.f.write(f"{row_group_size}\\n".encode())
'''


class Account(http.server.BaseHTTPRequestHandler):
    """Snowflake's OAuth, as the real one answered on December 31 2026."""
    def log_message(self, *_):
        pass

    def say(self, code, answer, **headers):
        self.send_response(code)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(json.dumps(answer).encode())

    def do_GET(self):
        self.say(self.server.plan().get("there", 200), {})

    def do_POST(self):
        said, plan = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode())), self.server.plan()
        self.server.got.append(said)
        right = base64.urlsafe_b64encode(hashlib.sha256(said["code_verifier"].encode()).digest()).decode().rstrip("=") == self.server.page["code_challenge"] and said["code"] == "c0de" and said["redirect_uri"] == self.server.page["redirect_uri"]
        if "elsewhere" in plan:
            return self.say(307, {}, Location=plan["elsewhere"])
        if not right or "refuses" in plan:
            return self.say(400, {"error": plan.get("refuses", "invalid_grant"), "message": "S3cret"})
        new = plan.get("gives", "")
        self.say(200, {"access_token": f"T0ken{new}", "username": plan.get("user", ["QC"])[0]} | ({"refresh_token": f"L0ng{new}"} if self.server.page.get("scope", "").startswith("refresh_token") else {}))


def visit(account, url):
    """What the person's browser does on the page, and the text that it ends on."""
    account.page, plan = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)), account.plan()
    if "person" in plan:
        return ""
    back = {"error": "invalid_scope"} if plan.get("short") and "refresh_token" in account.page["scope"] else {"error": plan["ends"]} if "ends" in plan else {"code": "c0de"}
    for other in ({"code": "theirs", "state": "another"}, {"code": "theirs"}):  # another page of this computer's browser
        assert b"waits" in urllib.request.urlopen(f"{account.page['redirect_uri']}?{urllib.parse.urlencode(other)}").read()
    try:
        return urllib.request.build_opener(Stay).open(f"{account.page['redirect_uri']}?{urllib.parse.urlencode(back | {'state': account.page['state']})}").read().decode()
    except urllib.error.HTTPError as e:
        return visit(account, e.headers["Location"])


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


@pytest.fixture
def ask(tmp_path, monkeypatch):
    for name, text in {"snowflake/connector/__init__.py": DRIVER, "snowflake/connector/token_cache.py": "def set_token_cache_backend(it):\n    global kept\n    kept = it\n",
                       "snowflake/connector/_internal/arrow_stream_utils.py": "create_table_iterator = None\ndef release_arrow_stream(it): pass\n", "pyarrow/__init__.py": ARROW, "pyarrow/parquet.py": PARQUET}.items():
        (tmp_path / "driver" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "driver" / name).write_text(text)
    monkeypatch.setattr(snowflake, "folder", lambda: tmp_path / "driver")
    monkeypatch.setattr(snowflake, "_helpers", {})
    monkeypatch.setattr(keep, "_known", {})
    monkeypatch.setattr(keep, "_with", lambda do: None)
    monkeypatch.setattr(keep, "_windows", lambda script, text: "")
    (tmp_path / "out").mkdir()
    asked = tmp_path / "driver/asked"
    account = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Account)
    account.plan, account.got = lambda: json.loads((tmp_path / "driver/plan").read_text()), []
    threading.Thread(target=account.serve_forever, daemon=True).start()
    start = snowflake._Helper.start

    def here(helper):
        helper.connect |= {"oauth_authorization_url": f"http://127.0.0.1:{account.server_port}/authorize", "oauth_token_request_url": f"http://127.0.0.1:{account.server_port}/token"}
        start(helper)
    monkeypatch.setattr(snowflake._Helper, "start", here)

    def go(login=KEY, sql="SELECT lot FROM lots", plan=None, at=FAB, to="lots", **options):
        if (page := options.get("page")) and not login.company:
            def person(url):
                page(url)
                threading.Thread(target=lambda: go.ended.append(visit(account, url)), daemon=True).start()
            options["page"] = person
        (tmp_path / f"driver/{to}").write_text(json.dumps({"columns": [["LOT", 2]], "pieces": [3, 3, 3], **(plan or {})}))
        os.replace(tmp_path / f"driver/{to}", tmp_path / "driver/plan")  # whole at any moment, for chats side by side
        asked.unlink(missing_ok=True)
        try:
            return snowflake.read(at, login, sql, tmp_path / f"out/{to}.parquet", **options)
        finally:
            assert not [f for f in os.listdir(tmp_path / "out") if f.startswith(f".{to}.")]
    go.lines = lambda word: [line[word] for line in map(json.loads, asked.read_text().splitlines()) if word in line]
    go.ended, go.account, go.folder = [], account, tmp_path / "driver"
    yield go
    for helper in snowflake._helpers.values():
        helper.end()
    account.shutdown()
    account.server_close()


def test_rows_arrive_with_their_types_and_the_inputs_go_beside_the_query(ask):
    seen = []
    table = ask(sql="SELECT * FROM lots WHERE lot IN (@lots) AND y > @y AND made > @d", inputs={"lots": ["L1", "L2"], "y": 0.5, "d": datetime.date(2026, 2, 1)}, say=lambda *a: seen.append(a), timeout=59.5,
                plan={"columns": [["LOT", 2], ["N", 0, 9, 0], ["BIG", 0, 38, 0], ["Y", 0, 6, 2], ["AT", 7]], "grants": {}})
    assert table.columns == {"LOT": "VARCHAR", "N": "NUMBER(9,0)", "BIG": "NUMBER(38,0)", "Y": "NUMBER(6,2)", "AT": "TIMESTAMP_TZ"}
    assert (table.rows, table.database, table.account, table.writes, seen) == (9, "FAB", "QC", False, [(0, None), (0, 9), (6, 9), (9, 9)])
    assert set(table.spent) == {"snowflake", "waiting", "unpacking", "writing", "megabytes"} and all(v >= 0 for v in table.spent.values())
    head, *rows = table.file.read_text().splitlines()
    assert rows == ["6", "3"] and json.loads(head) == [[["LOT", ["string"]], ["N", ["int64"]], ["BIG", ["decimal128", 38, 0]], ["Y", ["decimal128", 6, 2]], ["AT", ["timestamp", "us", "UTC"]]], "zstd"]
    assert ask.lines("describe") == ["SELECT * FROM lots WHERE lot IN (?, ?) AND y > ? AND made > ?"] and ask.lines("values") == [["L1", "L2", ["FIXED", "0.5"], ["DATE", "2026-02-01"]]]
    [how] = ask.lines("connect")
    assert (how["account"], how["user"], how["role"], how["secondary_roles"], how["authenticator"], how["private_key_file"]) == ("acme-plant1", "QC", "READER", "NONE", "SNOWFLAKE_JWT", "/keys/k.p8")
    assert not how["client_store_temporary_credential"] and ask.lines("run") == [{"STATEMENT_TIMEOUT_IN_SECONDS": 60}] and ask.lines("use") == ["USE DATABASE fab", "USE WAREHOUSE WH"]
    assert table.file.stat().st_mode & 0o777 == 0o600 and "S3cret" not in repr(KEY)


def test_one_sign_in_serves_every_query_and_place_of_a_role(ask):
    ask(KEY)
    ask(KEY)
    assert not ask.lines("connect") and not ask.lines("use")
    ask(Login("QC", role="READER", schema="Pilot", key_file="/keys/k.p8", key_password="S3cret"), at=Address("snowflake", "ACME-plant1", "my db"))
    assert not ask.lines("connect") and ask.lines("use") == ['USE DATABASE "my db"', "USE SCHEMA Pilot", 'USE WAREHOUSE "OWN"']
    ask(Login("QC", role="OTHER", key_file="/keys/k.p8"))
    assert len(ask.lines("connect")) == 1
    with pytest.raises(ReadError, match="QC can't open fab or the warehouse WH"):
        ask(KEY, plan={"closed": ["USE WAREHOUSE WH"]})
    assert ask(KEY).rows == 9 and ask.lines("use") == ["USE DATABASE fab", "USE WAREHOUSE WH"]


@pytest.mark.parametrize("said, number, words", [
    ("Failed to login: Authentication failed: Could not load the private key: The passphrase is wrong, or the key is damaged", 0, "^The password of the key file /keys/k.p8 is wrong"),
    ("Failed to login: Authentication failed: Could not load the private key: Private key is encrypted but no passphrase was provided; set `private_key_password`", 0, "^The password of the key file /keys/k.p8 is wrong"),
    ("Failed to login: Authentication failed: Could not load the private key: Unsupported PEM label `PUBLIC KEY` for a private key", 0, "^/keys/k.p8 holds no private key"),
    ("Configuration error: Invalid value '/keys/k.p8' for parameter 'private_key_file' - Could not read private key file: stream did not contain valid UTF-8", 0, "^/keys/k.p8 holds no private key"),
    ("Configuration error: Insecure file permissions on /keys/k.p8: File is writable by group or others", 0, "This helps: chmod 600 /keys/k.p8$"),
    ("JWT token is invalid.", 390144, "^acme-plant1 refuses this key for QC. Check the user name.")])
def test_a_key_that_does_not_open_is_not_blamed_on_snowflake(ask, said, number, words):
    with pytest.raises(ReadError, match=words):
        ask(plan={"key": [said, number]})


def test_words_of_a_query_or_a_path_do_not_make_it_the_key(ask):
    for said in ("Object '\"private_key_file\"' does not exist or not authorized.", "Object 'Insecure file permissions' does not exist."):
        with pytest.raises(ReadError, match="There is no table"):
            ask(plan={"error": [said, 2003]})
    odd = "/keys/no passphrase.p8"
    with pytest.raises(ReadError, match="holds no private key"):
        ask(Login("QC", key_file=odd), plan={"key": [f"Configuration error: Invalid value '{odd}' for parameter 'private_key_file' - Could not read private key file", 0]})


def test_it_signs_off_when_mentat_ends(ask):
    ask()
    [helper] = snowflake._helpers.values()
    snowflake.sign_off()
    assert helper.p.wait(5) == 0 and ask.lines("closed") == [True]
    assert ask().rows == 9 and len(ask.lines("connect")) == 1  # one that has gone is started again


@pytest.mark.parametrize("company, name", [(False, "OAUTH_AUTHORIZATION_CODE"), (True, "EXTERNALBROWSER")])
def test_one_page_and_then_it_is_remembered(ask, company, name):
    me, pages = Login("QC", company=company), []
    with pytest.raises(PageNeeded):
        ask(me)
    assert ask(me, page=pages.append).rows == 9 and len(pages) == 1 and ask.lines("connect")[0]["authenticator"] == name
    keep._known.clear()
    assert ask(me).rows == 9 and not ask.lines("connect")  # nothing is kept, but it is still signed in
    snowflake.sign_off()
    if company:
        with pytest.raises(PageNeeded):
            ask(me, plan={"pages": 3}, page=pages.append)
        assert len(pages) == 2


def again():
    """As after a restart of mentat: only what it kept is left."""
    snowflake.sign_off()
    snowflake._helpers.clear()


@pytest.mark.parametrize("stays", [True, False])
def test_a_sign_in_that_ends_with_mentat_is_said_once(ask, stays, monkeypatch):
    monkeypatch.setattr(keep, "_with", lambda do: "kept" if stays else None)
    assert ask(Login("QC"), page=lambda url: None).forgets is not stays
    assert not ask(Login("QC")).forgets


def test_only_the_short_one_is_brief(ask, monkeypatch):
    brief = {}
    monkeypatch.setattr(keep, "put", lambda name, secret, brief=False, seen=brief: seen.update({secret: brief}) or True)
    ask(Login(""), plan={"user": ["ANN", "ann@corp.example"]}, page=lambda url: None)
    assert brief == {"L0ng": False, "T0ken": True}


def test_a_short_one_that_can_not_stay_is_no_loss_beside_a_lasting_one(ask, monkeypatch):
    monkeypatch.setattr(keep, "put", lambda name, secret, brief=False: not brief)
    assert not ask(Login(""), plan={"user": ["ANN", "ann@corp.example"]}, page=lambda url: None).forgets


def test_whoever_signs_in_on_the_page_is_the_user_and_stays_it(ask):
    ann, pages, names = {"user": ["ANN", "ann@corp.example"]}, [], []
    with pytest.raises(PageNeeded, match="wants you to sign in"):
        ask(Login(""), plan=ann)
    got = ask(Login("", role="READER"), plan=ann, page=pages.append, hello=names.append)
    assert got.account == "ANN" and names == ["ANN"] and len(pages) == 1 and ask.ended == ["You can close this page and go back to mentat."]
    [how] = ask.lines("connect")  # with the right name at once, so that no sign-in fails at Snowflake
    assert how["user"] == "ANN" and how["oauth_scope"] == ask.account.page["scope"] == "refresh_token session:role:READER" and how["secondary_roles"] == "NONE"
    assert sorted(keep._known.values()) == ["L0ng", "T0ken"] and all('\\"ann\\", \\"READER\\"' in name for name in keep._known)
    assert ask(Login("ANN", role="READER"), plan=ann).rows == 9 and not ask.lines("connect")  # the same helper
    again()
    assert ask(Login("ANN", role="READER"), plan=ann).account == "ANN" and ask.lines("connect")[-1]["user"] == "ANN"
    again()
    with pytest.raises(PageNeeded):  # one role's sign-in is no other's
        ask(Login("ANN", role="OTHER"), plan=ann)
    again()
    assert ask(Login("ann", role="reader"), plan=ann | {"refused": ["T0ken"]}).rows == 9  # the lasting one alone is enough


@pytest.mark.parametrize("login, closed, words", [
    (Login("", warehouse="TYPO"), "WAREHOUSE TYPO", "^ANN can't open fab or the warehouse TYPO: "), (Login("", schema="TYPO"), "SCHEMA TYPO", "^ANN can't open fab, its schema TYPO: "), (Login(""), "DATABASE fab", "^ANN can't open fab: ")])
def test_a_wrong_name_at_the_first_sign_in_still_says_who_it_was(ask, login, closed, words):
    ann, pages, names = {"user": ["ANN", "ann@corp.example"]}, [], []
    with pytest.raises(ReadError, match=words):
        ask(login, plan=ann | {"closed": [f"USE {closed}"]}, page=pages.append, hello=names.append)
    assert names == ["ANN"] and len(pages) == 1
    assert ask(Login("ANN"), plan=ann).rows == 9 and not ask.lines("connect")  # still signed in


def test_an_email_address_is_taken_for_the_user_that_it_signs_in(ask):
    ann, me, pages = {"user": ["ANN", "ANN@CORP.EXAMPLE"]}, Login("ann@corp.example"), []
    assert ask(me, plan=ann, page=pages.append).account == "ANN" and len(pages) == 1
    again()
    assert ask(me, plan=ann).rows == 9 and ask.lines("connect")[-1]["user"] == "ANN"
    again()
    assert ask(Login("Ann@Corp.Example"), plan=ann).rows == 9  # no page
    for name in [name for name in keep._known if name.endswith(" is")]:  # as an older mentat kept it
        keep._known[name.replace("ann@corp.example", "Ann@Corp.Example")] = keep._known.pop(name)
    again()
    assert ask(Login("Ann@Corp.Example"), plan=ann).rows == 9


def test_a_user_whose_name_is_an_email_address(ask):
    al = {"user": ["AL@CORP.EXAMPLE", "al.b@corp.example"]}
    assert ask(Login(""), plan=al, page=lambda url: None).account == "AL@CORP.EXAMPLE"
    again()
    assert ask(Login("AL@CORP.EXAMPLE"), plan=al).rows == 9  # no page
    again()
    keep._known.clear()
    assert ask(Login("al@corp.example"), plan=al, page=lambda url: None).rows == 9


def test_a_lasting_sign_in_survives_a_network_that_answers_in_snowflakes_place(ask):
    ask(ME, page=lambda url: None)
    again()
    with pytest.raises(PageNeeded):
        ask(ME, plan={"refused": ["T0ken", "L0ng"]})
    again()
    assert list(keep._known.values()) == ["L0ng"] and ask(ME).rows == 9


@pytest.mark.parametrize("asked", ["BOB", "bob@corp.example", "ann"])
def test_another_person_on_the_page_is_refused_and_nothing_is_kept(ask, asked):
    with pytest.raises(ReadError, match=f"^ANNE signed in on the page, not {asked}, so mentat stopped there"):
        ask(Login(asked), plan={"user": ["ANNE", "ann"]}, page=lambda url: None)
    assert not keep._known
    assert ("@" in asked) == (ask.folder / "asked").exists()  # only an email address takes a session to look


def test_a_kept_sign_in_is_never_replaced_by_another_persons(ask):
    ask(ME, page=lambda url: None)
    before = dict(keep._known)
    again()
    with pytest.raises(ReadError, match="^BOB signed in on the page, not QC"):
        ask(ME, plan={"refused": ["T0ken", "L0ng"], "user": ["BOB"], "gives": "-bob"}, page=lambda url: None)
    assert not set(keep._known.values()) - set(before.values())
    again()
    keep._known.update(before)
    with pytest.raises(PageNeeded):  # kept under this name, but Snowflake says that it is somebody else's
        ask(ME, plan={"user": ["BOB"]})
    assert not keep._known


def test_what_snowflake_says_after_the_sign_in_counts(ask, monkeypatch):
    with pytest.raises(ReadError, match="^EVE signed in on the page, not QC"):
        ask(ME, plan={"session": "EVE"}, page=lambda url: None)
    assert not keep._known


@pytest.mark.parametrize("plan, words", [({"ends": "access_denied"}, "ended with access_denied.*--company --user NAME"), ({"ends": "QC was here"}, "ended with an error"), ({"refuses": "invalid_client"}, "didn't arrive here: invalid_client"),
                                         ({"elsewhere": "http://127.0.0.1:1/"}, "didn't arrive here: HTTP 307"), ({"there": 404}, "There is no Snowflake account at acme-plant1"), ({"there": 403}, "acme-plant1 can't be reached: .* HTTP 403")])
def test_a_page_that_ends_otherwise_says_why_and_keeps_nothing(ask, plan, words):
    pages = []
    with pytest.raises(ReadError, match=words):
        ask(Login(""), plan=plan, page=pages.append)
    assert not keep._known and len(pages) == ("there" not in plan)


def test_an_account_without_lasting_sign_ins_still_gives_a_short_one(ask):
    pages = []
    assert ask(Login("", role="READER"), plan={"short": True}, page=pages.append).rows == 9
    assert len(pages) == 1 and list(keep._known.values()) == ["T0ken"] and ask.account.page["scope"] == "session:role:READER"


@pytest.mark.parametrize("role, scope", [("", ""), ("reader", " session:role:READER"), ('"my ""r"""', " session:role-encoded:my%20%22r%22"), ("QC/READ", " session:role-encoded:QC%2FREAD")])
def test_the_sign_in_is_for_one_role_and_lasts(role, scope):
    assert snowflake._scope(role) == "refresh_token" + scope


def test_a_sign_in_that_ended_gets_one_page_only_if_the_person_asked(ask, tmp_path):
    pages = []
    ask(ME, page=pages.append)
    assert ask(ME, plan={"ended": 390114}).rows == 9 and len(ask.lines("connect")) == 1 and len(pages) == 1  # by the kept one
    for page, more in ((None, 1), (pages.append, 2)):
        (tmp_path / "driver/again").unlink(missing_ok=True)
        try:
            assert ask(ME, plan={"ended": 390114, "refused": ["T0ken", "L0ng"], "gives": "2"}, page=page).rows == 9
        except PageNeeded:
            assert not page
            ask(ME, page=pages.append)  # the lasting one is good after all
        assert len(pages) == more


@pytest.mark.parametrize("company", [False, True])
def test_another_window_that_signed_in_meanwhile_saves_the_page(ask, monkeypatch, company):
    kept = dict.fromkeys(("short", "lasting") if not company else ("",), "old")
    monkeypatch.setattr(keep, "find", lambda name: kept[next(k for k in kept if k in name)])
    monkeypatch.setattr(keep, "drop", lambda name, refused: kept.update({next(k for k in kept if k in name): "new"}) if refused == "old" else pytest.fail(refused))
    assert ask(Login("QC", company=company), plan={"refused": ["old"]}).rows == 9 and len(ask.lines("connect")) == 2


def test_the_address_is_shown_where_no_browser_opens(ask, monkeypatch):
    def none(url):
        raise ValueError("no desktop is open on the computer that mentat runs on")
    with pytest.raises(ReadError, match="can't be opened: no desktop is open"):
        ask(ME, page=none)
    for company in (Login("", company=True), Login("", key_file="/k")):
        with pytest.raises(ReadError, match="Which user name"):
            ask(company, page=none)
    monkeypatch.setattr(snowflake.starter, "open_link", none)
    shown = []
    assert ask(ME, page=snowflake.opens(shown.append)).rows == 9 and len(shown) == 1
    monkeypatch.setattr(snowflake.starter, "open_link", lambda url: None)
    snowflake.opens(pytest.fail)("https://acme.example/sign-in")


def test_a_person_who_does_not_sign_in_and_a_server_that_does_not_answer(ask, monkeypatch):
    monkeypatch.setattr(snowflake, "SIGN_IN", 0.5)
    with pytest.raises(ReadError, match="Nobody signed in to acme-plant1 .*--company --user NAME"):
        ask(ME, page=lambda url: None, plan={"person": 20})
    monkeypatch.setattr(snowflake, "ANSWERS", 0)
    with pytest.raises(ReadError, match="acme-plant1 doesn't answer"):
        ask(plan={"hang": 20})
    monkeypatch.setattr(snowflake, "ANSWERS", 40)
    assert ask().rows == 9


def test_a_server_that_hangs_after_the_page_is_not_blamed_on_the_person(ask, monkeypatch):
    monkeypatch.setattr(snowflake, "ARRIVES", 0.5)
    with pytest.raises(ReadError, match="^You signed in, but acme-plant1 doesn't answer"):
        ask(ME, page=lambda url: None, plan={"hang": 3})
    assert ask(ME, page=lambda url: None).rows == 9


def soon(seconds=1.0):
    end = time.monotonic() + seconds
    return lambda: time.monotonic() > end


@pytest.mark.parametrize("options, plan, words", [({"stopped": soon}, {"slow": 30}, "stopped"), ({"timeout": 0.5}, {"slow": 30}, "The query took over"), ({"stopped": soon}, {"sending": 2}, "stopped")])
def test_a_stop_ends_the_query_on_the_server_and_keeps_the_sign_in(ask, options, plan, words):
    ask()
    options = {k: v() if callable(v) else v for k, v in options.items()}
    with pytest.raises(ReadError, match=words):
        ask(plan=plan, **options)
    assert "q1" in ask.lines("aborted")
    assert ask().rows == 9 and not ask.lines("connect")


def test_a_helper_that_does_not_stop_is_ended(ask, monkeypatch):
    monkeypatch.setattr(snowflake, "STOPS", 0.5)
    with pytest.raises(ReadError, match="stopped"):
        ask(plan={"deaf": 30}, stopped=soon())
    assert ask().rows == 9 and len(ask.lines("connect")) == 1


def test_a_stalled_download_stops_too(ask):
    with pytest.raises(ReadError, match="stopped"):
        ask(plan={"stalls": 12}, stopped=soon())
    assert ask().rows == 9 and not ask.lines("connect")


def test_a_late_stop_does_not_reach_the_next_query(ask):
    late = threading.Event()

    def stopped():  # answers only after its own query has ended
        late.wait(10)
        return True
    ask()
    ask(stopped=stopped)
    threading.Timer(0.5, late.set).start()
    assert ask(plan={"slow": 1.5}).rows == 9


def test_a_wrong_database_keeps_the_new_sign_in(ask):
    pages = []
    with pytest.raises(ReadError, match="can't open fab"):
        ask(ME, plan={"closed": ["USE DATABASE fab"]}, page=pages.append)
    keep._known.clear()
    assert ask(ME).rows == 9 and len(pages) == 1


def test_a_name_with_more_than_a_name_in_it_stays_one_name(ask):
    ask(Login("QC", schema='"P" ->> DELETE FROM LOTS ->> SELECT 1 AS "A"', key_file="/k"), at=Address("snowflake", "xy12345.east-us-2.azure", '"My ""db"""'))
    assert ask.lines("use")[:2] == ['USE DATABASE "My ""db"""', 'USE SCHEMA """P"" ->> DELETE FROM LOTS ->> SELECT 1 AS ""A"""']
    assert ask.lines("connect")[0]["account"] == "xy12345.east-us-2.azure"


def test_two_chats_take_turns(ask):
    ask()
    with next(iter(snowflake._helpers.values())).free, pytest.raises(ReadError, match="stopped"):
        ask(stopped=soon(0.3))
    found = []
    others = [threading.Thread(target=lambda i=i: found.append(ask(to=f"t{i}").rows)) for i in range(3)]
    for t in others:
        t.start()
    for t in others:
        t.join()
    assert found == [9, 9, 9] and len(snowflake._helpers) == 1


def test_a_caller_that_breaks_off_leaves_nothing_for_the_next_query(ask):
    def odd(rows, of):
        raise KeyError("the window has gone")
    with pytest.raises(KeyError):
        ask(say=odd)
    assert ask().rows == 9


@pytest.mark.parametrize("plan, words", [
    ({"error": ["SQL compilation error:\nObject 'LOTS' does not exist or not authorized.", 2003]}, "There is no table LOTS, or this role"), ({"error": ["invalid identifier 'Y'", 904]}, "no column Y"), ({"error": ["No active warehouse", 606]}, "needs a warehouse"),
    ({"error": ["odd\nthing at https://acme.example/?user=QC now", 7]}, r"Snowflake says: odd thing at \(an address\) now"), ({"late": ["Division by zero", 100051], "pieces": [3, 0]}, "Snowflake says: Division by zero"), ({"columns": [["V", 5]]}, "V is no number"),
    ({"columns": [["D", 0, None, None]]}, "D is no number"), ({"columns": [["a", 2], ["A", 2]]}, "called A"), ({"columns": []}, "no table")])
def test_errors_in_words_and_no_half_a_file(ask, tmp_path, plan, words):
    (tmp_path / "out/lots.parquet").write_text("the rows from before")
    with pytest.raises(ReadError, match=words) as e:
        ask(plan=plan)
    assert e.value.__cause__ is None and (e.value.__context__ is None or e.value.__suppress_context__) and (tmp_path / "out/lots.parquet").read_text() == "the rows from before"
    assert ask().rows == 9 and not ask.lines("connect")


def test_a_link_in_place_of_the_unfinished_file_gets_no_rows(ask, tmp_path):
    victim = tmp_path / "victim"
    victim.write_text("theirs")

    def swap(rows, of):
        part = tmp_path / "out/.lots.parquet.part"
        if not part.is_symlink():
            part.unlink()
            part.symlink_to(victim)
    ask(say=swap)
    assert victim.read_text() == "theirs"


def test_pieces_come_side_by_side_within_the_memory(ask):
    assert ask(plan={"pieces": [1, 2, 3, 4, 5]}).rows == 15 and sorted(ask.lines("fetch")) == [1, 2, 3, 4, 5]


READ = [["SELECT", "TABLE", "FAB.S.LOTS"], ["USAGE", "DATABASE", "FAB"], ["INSERT", "TABLE", "OTHER.S.T"]]


@pytest.mark.parametrize("plan, writes", [
    ({"grants": {'ROLE "READER"': READ}}, False), ({"grants": {'ROLE "READER"': [["INSERT", "TABLE", "FAB.S.LOTS"]]}}, True), ({"grants": {'ROLE "PUBLIC"': [["OWNERSHIP", "TABLE", '"FAB".S.LOTS']]}}, True),
    ({"grants": {'ROLE "READER"': [["USAGE", "ROLE", "UP"]], 'ROLE "UP"': [["USAGE", "DATABASE_ROLE", 'FAB."W.x"']], 'DATABASE ROLE "FAB"."W.x"': [["CREATE TABLE", "SCHEMA", "FAB.S"]]}}, True),
    ({"grants": {'ROLE "READER"': [["USAGE", "PROCEDURE", "FAB.S.P()"]]}}, True), ({"grants": {'ROLE "READER"': [["INSERT", "TABLE", '"FAB.S".S.LOTS']]}}, False),
    ({"grants": {'ROLE "READER"': [["MANAGE GRANTS", "ACCOUNT", "ACME"]]}}, True), ({"grants": {'USER "QC"': [["INSERT", "TABLE", "FAB.S.LOTS"]]}, "own": True}, True), ({"grants": {'USER "QC"': [["ACCOUNTADMIN"]]}}, False),
    ({"grants": {}, "secondary": '{"roles":"ACCOUNTADMIN","value":"ALL"}'}, True), ({}, True)])
def test_it_says_when_the_role_could_change_something(ask, plan, writes):
    assert ask(plan=plan).writes is writes
