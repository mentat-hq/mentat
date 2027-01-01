"""Snowflake's real driver, fetched as mentat fetches it (src/mentat/erg/snowflake.py), against fakesnow, a stand-in for the server that runs here.
Made-up data, no account. It can't show what a real account allows, or how it takes the query. Run by .github/workflows/snowflake.yml.

  PYTHONPATH=src uv run --with 'fakesnow[server]==0.15.1' python tests/snowflake_check.py"""
import contextlib
import datetime
import gzip
import http.server
import io
import json
import logging
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from base64 import b64decode, b64encode
from pathlib import Path

import fakesnow
import pyarrow as pa
import snowflake.connector as snowflake_connector

from mentat import cli
from mentat.erg import duck, fetched, keep, run, snowflake
from mentat.erg.address import Address
from mentat.erg.readonly import ReadError
from mentat.erg.snowflake import Login, PageNeeded

HERE, failed, logins, pieces, asked, pages, fake = Path(tempfile.mkdtemp()), [], [], [], [], [], {}
theirs = ["QC", "QC"]  # the user who signs in on the page: the name, and the login name
PIECE, MANY = 1_000_003, 20
BIG = f"SELECT SEQ4()::number(9,0) id, UNIFORM(0::float, 1::float, RANDOM()) y, 'L' || (SEQ4() % 997) lot, '2026-01-01'::timestamp_ntz at FROM TABLE(GENERATOR(ROWCOUNT => {PIECE}))"
FAB, TO = Address("snowflake", "fakesnow", "FAB"), HERE / "rows.parquet"
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def say(ok, name, detail=""):
    print("PASS" if ok else "FAIL", name, detail, flush=True)
    if not ok:
        failed.append(name)


class Front(http.server.BaseHTTPRequestHandler):
    """Before fakesnow: what it lacks for the two browser sign-ins."""
    def log_message(self, *_):
        pass

    def do_POST(self):
        if self.path.startswith("/piece"):
            self.send_response(200)
            self.send_header("Content-Length", str(len(pieces[0])))
            self.end_headers()
            return self.wfile.write(pieces[0])
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        text = gzip.decompress(body) if self.headers.get("Content-Encoding") == "gzip" else body
        if "authenticator-request" in self.path:
            port = json.loads(text)["data"]["BROWSER_MODE_REDIRECT_PORT"]
            answer = {"success": True, "data": {"ssoUrl": f"https://localhost:{self.server.server_port}/sso?port={port}", "proofKey": "proof"}}
        elif self.path == "/token":
            answer = {"access_token": "AT", "refresh_token": "RT", "token_type": "Bearer", "expires_in": 600, "username": theirs[0]}
        elif self.path == "/authorize":  # whether it is there
            answer = {}
        else:
            if "login-request" in self.path:
                logins.append(who := json.loads(text)["data"])
                if who.get("AUTHENTICATOR") == "OAUTH" and who.get("LOGIN_NAME", "").upper() not in ("", theirs[0]):  # as the real one on December 31
                    return self.say({"success": False, "code": "390309", "message": "The user you were trying to authenticate as differs from the user tied to the access token.", "data": {}})
            if "query-request" in self.path:
                sql = json.loads(text)
                sql["sqlText"] = f"SELECT 'LOGIN_NAME' a, '{theirs[1]}' b" if sql["sqlText"].startswith("DESC USER") else sql["sqlText"].replace("CURRENT_USER()", f"'{theirs[0]}'")
                text = json.dumps(sql).encode()
                body = gzip.compress(text) if body[:2] == b"\x1f\x8b" else text
            if b"CURRENT_WAREHOUSE()" in text:  # it knows no warehouse
                body = gzip.compress(text.replace(b"CURRENT_WAREHOUSE()", b"'OWN'")) if text != body else text.replace(b"CURRENT_WAREHOUSE()", b"'OWN'")
            if "query-request" in self.path:
                asked.append(json.loads(text)["sqlText"])
            headers = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length", "accept-encoding")}
            try:
                with direct.open(urllib.request.Request(f"http://127.0.0.1:{fake['port']}{self.path}", body or None, headers)) as r:
                    raw = r.read()
            except urllib.error.HTTPError as e:  # it doesn't know every address
                return self.send_error(e.code)
            answer = json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
            if "login-request" in self.path and answer.get("data"):
                answer["data"]["idToken"] = "ID"
            if (answer.get("data") or {}).get("total") == PIECE:
                self.many(answer["data"])
        return self.say(answer)

    def say(self, answer):
        out = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def many(self, data):
        """A large result as Snowflake gives it: links to pieces, each fetched by itself. Here MANY times the same one."""
        table = pa.ipc.open_stream(b64decode(data["rowsetBase64"])).read_all()
        def packed(some, rows=8192):
            with pa.ipc.new_stream(out := pa.BufferOutputStream(), table.schema) as f:
                f.write_table(some, max_chunksize=rows)
            return out.getvalue().to_pybytes()
        pieces[:] = [gzip.compress(raw := packed(table), 1)]
        data |= {"rowsetBase64": b64encode(packed(table.slice(0, 0))).decode(), "total": PIECE * MANY, "returned": PIECE * MANY, "chunkHeaders": {},
                 "chunks": [{"url": f"https://localhost:{self.server.server_port}/piece/{i}", "rowCount": PIECE, "uncompressedSize": len(raw), "compressedSize": len(pieces[0])} for i in range(MANY)]}
        print("     a piece is", len(raw) >> 20, "MB,", len(pieces[0]) >> 20, "MB compressed", flush=True)

    do_GET = do_POST


def certificate():
    def run(*a):
        subprocess.run(["openssl", *a], cwd=HERE, check=True, capture_output=True)
    # a bare root on purpose, with no key usage in it, like some companies' own: Python 3.13 and newer refuse it unless told otherwise
    run("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.pem", "-days", "2", "-subj", "/CN=mentat test")
    run("req", "-newkey", "rsa:2048", "-nodes", "-keyout", "key.pem", "-out", "csr.pem", "-subj", "/CN=localhost")
    (HERE / "ext").write_text("subjectAltName=DNS:localhost\nbasicConstraints=CA:FALSE\nextendedKeyUsage=serverAuth\n")
    run("x509", "-req", "-in", "csr.pem", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-days", "2", "-extfile", "ext", "-out", "cert.pem")
    run("genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", "user.p8")


def person(url):
    """Signs in on the page at once: the browser goes back to the address that the driver waits at."""
    pages.append(url)
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}
    back = f"http://127.0.0.1:{q['port']}/?token=SAML" if "port" in q else f"{q['redirect_uri']}?{urllib.parse.urlencode({'code': 'c', 'state': q['state']})}"
    threading.Thread(target=lambda: direct.open(back).read()).start()


def read(login, sql="SELECT 1 a", at=FAB, **options):
    try:
        return snowflake.read(at, login, sql, TO, **options)
    except ReadError as e:
        return e


class Terminal(io.StringIO):
    def isatty(self):
        return True


def analysis(login):
    """`mentat run` on a mentat file: 15 million rows to a trend and a box plot. The server works out the same numbers by itself, over one of the 15 equal pieces."""
    global MANY
    MANY = 15
    rows = (f"SELECT DATEADD(minute, n % 43200, '2026-01-01'::timestamp_ntz) made, 'E' || (n % 4) tool, 100 + (n * 7919 % 1000) / 100 + IFF(n % 4 = 3, 2, 0) + (n % 43200) / 1440 nm "
            f"FROM (SELECT SEQ4()::number(18,0) n FROM TABLE(GENERATOR(ROWCOUNT => {PIECE})))")
    f = {"mentat": 1, "id": "a1b2c3d4e5", "version": 1, "name": "Thickness", "inputs": [{"name": "since", "ask": "Since", "type": "date", "start": "2026-01-01"}],
         "tables": {"r": {"from": {"database": "snowflake/fakesnow/fab", "sql": [f"SELECT made, tool, nm FROM ({rows})", "WHERE made >= {since}"]},
                          "expect": {"made": {"kind": "time", "column": "MADE"}, "tool": {"kind": "category", "column": "TOOL"}, "nm": {"kind": "number", "column": "NM", "min": 90, "max": 150}}}},
         "charts": {"trend": {"title": "Trend", "table": "r", "chart": {"chart": "line", "x": "made", "y": "nm", "per": "day"}}, "box": {"title": "By tool", "table": "r", "chart": {"chart": "compare", "y": "nm", "group": "tool"}}}}
    path = HERE / "t.mentat"
    path.write_text(json.dumps(f))
    began, sys.stderr, sys.stdout = time.monotonic(), Terminal(), io.StringIO()
    try:
        code = cli.main(["run", str(path), "--user", login.user, "--role", login.role, "--warehouse", login.warehouse, "--key-file", login.key_file])
    finally:
        (out, sys.stdout), (err, sys.stderr) = (sys.stdout.getvalue(), sys.__stdout__), (sys.stderr.getvalue(), sys.__stderr__)
    say(code == 0 and f"{PIECE * MANY:,} rows." in out, f"mentat run: {PIECE * MANY:,} rows to two charts", f"{time.monotonic() - began:.1f} s {err[-300:] if code else ''}")
    lines = err.split("\r\x1b[K")
    say(any("Snowflake is working" in x for x in lines) and any(x.startswith("0 of 15,0") for x in lines) and "100%" in err, "the line that shows how far it is", " | ".join(lines[:4] + lines[-4:]))
    fetched_before = len(asked)
    got = run.Run(HERE, ways=fetched.Ways(lambda address: login)).go(f, picture=True)
    say(not got.wrong and not got.made and not [q for q in asked[fetched_before:] if "GENERATOR" in q], "a second run fetches nothing", str(got.wrong))
    before = sorted(p.name for p in (HERE / "own/mentat/data").iterdir())

    def leaves(text):  # Ctrl+C in the middle of the rows
        if "%" in text and not text.startswith("0 "):
            raise KeyboardInterrupt
    try:
        run.Run(HERE, ways=fetched.Ways(lambda address: login, progress=leaves, again=True)).go(f)
        broke = False
    except KeyboardInterrupt:
        broke = True
    say(broke and before == sorted(p.name for p in (HERE / "own/mentat/data").iterdir()), "Ctrl+C leaves nothing behind, and the rows from before stay")
    lone = f"SELECT WHAT FROM ({rows}) GROUP BY 1 ORDER BY 1"
    read(login, lone.replace("WHAT", "DATE_TRUNC('day', made) d, AVG(nm)::float m, COUNT(*) n"))
    days = duck.query(f"SELECT d::VARCHAR AS d, m AS m, n AS n FROM read_parquet({duck.file(TO)})", [TO])[0]
    here = got.charts["trend"].rows
    say(len(here) == len(days) == 30 and all(a["x"][:10] == b["d"][:10] and abs(a["v"] - b["m"]) < 1e-9 and a["n"] == int(b["n"]) * MANY for a, b in zip(here, days)), "the trend is what the server says", f"{here[:1]} {days[:1]}")
    read(login, lone.replace("WHAT", "tool, MIN(nm)::float a, PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY nm)::float b, MEDIAN(nm)::float c, PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY nm)::float d, MAX(nm)::float e, AVG(nm)::float m, COUNT(*) n"))
    tools = duck.query(f"SELECT tool AS tool, [a, b, c, d, e, m] AS box, n AS n FROM read_parquet({duck.file(TO)})", [TO])[0]
    boxes = {b["name"]: [*b["box"], b["n"]] for b in got.charts["box"].plot["boxes"]}
    say(set(boxes) == {t["tool"] for t in tools} and all(abs(a - b) < 1e-3 for t in tools for a, b in zip(boxes[t["tool"]], [*t["box"][:5], int(t["n"]) * MANY])), "so is the box plot", f"{boxes} {tools}")


def main():
    say(True, "driver fetched", str(snowflake.folder().name))
    key = Login("QC", role="READER", warehouse="WH", key_file=str(HERE / "user.p8"))
    odd = "it's ?, µ \"晶\"\n"
    table = read(key, "SELECT @t t, @d::date d, 12345678901234567::number(38,0) big, 5::number(9,0) n, 1.25::number(6,2) y, 1.5::float f, true b, '2026-01-01 10:00:00.123'::timestamp_ntz made, "
                 "'2026-01-01 10:00:00 -0500'::timestamp_tz tz, '9999-12-31'::timestamp_ntz(9) open, NULL::varchar none WHERE 'L2' IN (@l) AND @n = 0.5", inputs={"t": odd, "d": datetime.date(2026, 2, 1), "l": ["L1", "L2"], "n": 0.5})
    say(getattr(table, "rows", 0) == 1, "key file: one row", str(table))
    kinds = {r["column_name"]: r["column_type"] for r in duck.query(f"DESCRIBE SELECT * FROM read_parquet({duck.file(TO)})", [TO])[0]}
    say(kinds == {"T": "VARCHAR", "D": "DATE", "BIG": "DECIMAL(38,0)", "N": "BIGINT", "Y": "DECIMAL(6,2)", "F": "DOUBLE", "B": "BOOLEAN", "MADE": "TIMESTAMP", "TZ": "TIMESTAMP WITH TIME ZONE", "OPEN": "TIMESTAMP", "NONE": "VARCHAR"}, "types in the file", str(kinds))
    row = duck.query(f"SELECT t, d::VARCHAR d, big::VARCHAR big, n, y::VARCHAR y, f, b, made::VARCHAR a, tz::VARCHAR z, open::VARCHAR o, none IS NULL e FROM read_parquet({duck.file(TO)})", [TO])[0][0]
    want = {"T": odd, "D": "2026-02-01", "BIG": "12345678901234567", "N": 5, "Y": "1.25", "F": 1.5, "B": True, "a": "2026-01-01 10:00:00.123", "z": "2026-01-01 15:00:00+00", "o": "9999-12-31 00:00:00", "e": True}
    say({k.lower(): v for k, v in row.items()} == {k.lower(): v for k, v in want.items()}, "values in the file", str(row))
    table = read(key, "SELECT SEQ4() a FROM TABLE(GENERATOR(ROWCOUNT => 10)) WHERE 1 = 0")
    say(getattr(table, "rows", 1) == 0 and TO.exists(), "no rows is a file with columns", str(table))
    table = read(Login("QC", role="READER", schema="PILOT", key_file=str(HERE / "user.p8")), "SELECT '10:20:30.123456789'::time(9) t", at=Address("snowflake", "fakesnow", "my db"))
    row = duck.query(f"SELECT x.t::VARCHAR t FROM read_parquet({duck.file(TO)}) x", [TO])[0] if getattr(table, "rows", 0) else ""
    say(getattr(table, "database", "") == "my db" and row == [{"t": "10:20:30.123456"}], "another database, a schema and a time with nine digits", f"{row} {getattr(table, 'database', table)}")
    table = read(key, "SELECT " + ", ".join(f"{i}::number(9,2) c{i}" for i in range(1200)) + ", 'x' word FROM TABLE(GENERATOR(ROWCOUNT => 7))")
    row = duck.query(f"SELECT COUNT(*) n, SUM(c1199)::DOUBLE last, MAX(word) word FROM read_parquet({duck.file(TO)})", [TO])[0]
    say(row == [{"n": 7, "last": 7 * 1199.0, "word": "x"}], "over 1,000 columns, whose rows are put together", f"{row} {getattr(table, 'spent', table)}")
    say("no number" in str(read(key, "SELECT PARSE_JSON('{}') v")), "a column that is no number, text or date")
    from cryptography.hazmat.primitives import serialization as made
    whole = made.load_pem_private_key((HERE / "user.p8").read_bytes(), None)
    (HERE / "locked.p8").write_bytes(whole.private_bytes(made.Encoding.PEM, made.PrivateFormat.PKCS8, made.BestAvailableEncryption(b"right")))
    (HERE / "public.pem").write_bytes(whole.public_key().public_bytes(made.Encoding.PEM, made.PublicFormat.SubjectPublicKeyInfo))
    shutil.copy(HERE / "user.p8", HERE / "loose.p8")
    for file, mode in (("locked.p8", 0o600), ("public.pem", 0o600), ("loose.p8", 0o664)):
        (HERE / file).chmod(mode)
    for file, secret, words in (("loose.p8", "", "chmod 600"), ("locked.p8", "wrong", "The password of the key file"), ("locked.p8", "", "The password of the key file"), ("public.pem", "", "holds no private key")):
        found = str(read(Login("QC", key_file=str(HERE / file), key_password=secret), "SELECT 1 a"))
        say(words in found, f"{file} with {'a wrong' if secret else 'no'} password", found)
    pids = {h.p.pid for h in snowflake._helpers.values() if h.p}
    say(len(logins) == 1 and len(pids) == 1, "one sign-in for all of them", str(len(logins)))
    began = time.monotonic()
    table = read(key, BIG)
    say(getattr(table, "rows", 0) == PIECE * MANY, f"{PIECE * MANY:,} rows in {MANY} pieces", f"{time.monotonic() - began:.1f} s {getattr(table, 'spent', table)}")
    say(getattr(table, "spent", {}).get("megabytes", 999) < 500, "under 500 MB")
    for _ in range(4):
        seen = []
        read(key, BIG, say=lambda rows, of, seen=seen: seen.append(rows), stopped=lambda seen=seen: bool(seen) and seen[-1] > 2 * PIECE)
    again = read(key, BIG)
    say(getattr(again, "rows", 0) == PIECE * MANY and again.spent["megabytes"] < 500 and {h.p.pid for h in snowflake._helpers.values() if h.p} == pids, "still under it after four that were stopped",
        str(getattr(again, "spent", again)))
    analysis(key)
    for login, name in ((Login("QC", role="READER"), "OAUTH_AUTHORIZATION_CODE"), (Login("QC", role="READER", company=True), "EXTERNALBROWSER")):
        pages.clear()
        keep._known.clear()
        say(isinstance(read(login), PageNeeded) and not pages, f"{name}: no page unless it was asked for")
        first = read(login, page=person)
        say(getattr(first, "rows", 0) == 1 and len(pages) == 1 and bool(keep._known), f"{name}: one page", f"{first} {len(pages)}")
        keep._known, kept = {}, keep._known
        say(getattr(read(login), "rows", 0) == 1 and len(pages) == 1, f"{name}: no second page while it is signed in, even if nothing is kept")
        keep._known, logins[:] = kept, []
        snowflake.sign_off()
        again = read(login)
        say(getattr(again, "rows", 0) == 1 and len(pages) == 1, f"{name}: remembered in mentat's store", f"{again} as {[x.get('AUTHENTICATOR') for x in logins]}")
        say(all(x.get("SECONDARY_ROLES", x.get("SESSION_PARAMETERS", {}).get("SECONDARY_ROLES")) == "NONE" for x in logins) and bool(logins), f"{name}: only the one role", str([{k: v for k, v in x.items() if "ROLE" in k} for x in logins]))
    whoever()
    say(not list(Path.home().glob(".cache/snowflake/credential*")), "nothing in the driver's own file")


def whoever():
    """Nobody types a user name for Snowflake's own page."""
    def anew():
        snowflake.sign_off()
        snowflake._helpers.clear()
        logins.clear()
    theirs[:] = ["ANN", "ANN@CORP.EXAMPLE"]
    for asked, later in (("", "ANN"), ("ann@corp.example", "ann@corp.example")):
        anew()
        keep._known.clear()
        pages.clear()
        first = read(Login(asked, role="READER"), page=person)
        say(getattr(first, "account", "") == "ANN" and len(pages) == 1, f"{asked or 'no name'}: one page says who it is", str(first))
        say("scope=refresh_token+session%3Arole%3AREADER" in pages[0].replace("%20", "+"), "the page is asked for a sign-in that lasts")
        anew()
        for name in [name for name in keep._known if "short" in name]:  # over after 10 minutes
            del keep._known[name]
        again = read(Login(later, role="READER"))
        say(getattr(again, "account", "") == "ANN" and len(pages) == 1 and [x["LOGIN_NAME"] for x in logins] == ["ANN"] and logins[0]["SECONDARY_ROLES"] == "NONE", "after a restart the lasting one alone is enough", f"{again} {len(logins)}")
    anew()
    keep._known.clear()
    logins.clear()
    found = read(Login("BOB", role="READER"), page=person)
    say("ANN signed in on the page, not BOB" in str(found) and not keep._known and not logins, "somebody else on the page is refused", str(found))


@contextlib.contextmanager
def standing(*setup):
    """The stand-in, with mentat's own folder and driver away from those of who runs this. `setup`: SQL of its owner."""
    certificate()
    os.environ["XDG_DATA_HOME"] = str(HERE / "own")
    keep._store = lambda *a, **k: None  # never the store of who runs this
    snowflake.engine.DIR = duck.engine.DIR = Path(os.environ.get("CHECK_ENGINE") or HERE / "engine")
    front = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Front)
    front.socket = (tls := ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)).load_cert_chain(HERE / "cert.pem", HERE / "key.pem") or tls.wrap_socket(front.socket, server_side=True)
    threading.Thread(target=front.serve_forever, daemon=True).start()
    here, start = f"https://localhost:{front.server_port}", snowflake._Helper.start

    def locally(helper):
        helper.connect |= {"host": "localhost", "port": front.server_port, "custom_root_store_path": str(HERE / "ca.pem"), "no_proxy": "localhost"}
        if helper.connect["authenticator"].startswith("OAUTH"):
            helper.connect |= {"oauth_authorization_url": f"{here}/authorize", "oauth_token_request_url": f"{here}/token"}
        start(helper)
    snowflake._Helper.start = locally
    snowflake.install(print)
    logging.disable(logging.INFO)
    with fakesnow.server() as found:
        fake.update(found)
        with snowflake_connector.connect(**found) as owner:
            for sql in ("CREATE DATABASE FAB", *setup):
                owner.cursor().execute(sql)
        try:
            yield
        finally:
            snowflake.sign_off()
            shutil.rmtree(HERE, ignore_errors=True)  # the driver alone has 250 MB


if __name__ == "__main__":
    with standing('CREATE DATABASE "my db"', 'CREATE SCHEMA "my db".PILOT'):
        main()
    print(f"{len(failed)} failed" if failed else "all passed")
    sys.exit(bool(failed))
