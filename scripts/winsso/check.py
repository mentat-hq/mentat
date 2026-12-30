"""Runs in WSL, as a Linux user with another name than the Windows one: can we read SQL Server as the Windows user?

The deciding test, its pass and its end date: jmp-convert/fable-answer.md in the project's files, ends January 16, 2027.
Usage: check.py EXPECTED.txt WINDOWS_ACCOUNT SERVER            the queries
       check.py --limited                                      PowerShell in restricted mode
"""
import datetime as dt
import getpass
import hashlib
import json
import struct
import subprocess
import sys
import time
from decimal import Decimal, getcontext
from pathlib import Path

PS = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
HELPER = Path(__file__).with_name("query.ps1").read_text(encoding="ascii")
SHELL = [PS, "-NoProfile", "-NonInteractive", "-Command"]
MARK = "zq7marker"  # stands in the big query, so a process list that shows the query shows this
failed = []
getcontext().prec = 60  # the default 28 digits round the biggest sum, which has 29


def say(ok, name, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}", flush=True)
    if not ok:
        failed.append(name)


def start(**query):
    p = subprocess.Popen([*SHELL, HELPER], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    p.stdin.write((json.dumps(query) + "\n").encode("ascii"))
    p.stdin.close()
    p.stdin = None
    return p


def ask(**query):
    out, err = start(**query).communicate(timeout=300)
    return value_rows(out), err.decode("utf-8", "replace").strip()


BACK = {"\\\\": "\\", "\\t": "\t", "\\n": "\n", "\\r": "\r"}


def plain(cell):
    if cell == "\\N":
        return None
    out, i = [], 0
    while i < len(cell):
        two = cell[i:i + 2]
        out.append(BACK.get(two, cell[i]))
        i += 2 if two in BACK else 1
    return "".join(out)


def value_rows(raw):
    return [[plain(c) for c in line.split("\t")] for line in raw.decode("utf-8").split("\n")[:-1]]


def ticks(clock):
    h, m, s = clock.split(":")
    whole, _, part = s.partition(".")
    return (int(h) * 3600 + int(m) * 60 + int(whole)) * 10**7 + int((part + "0000000")[:7])


def sums(rows):
    names = ["big", "dose", "yield", "made", "stamp", "shift", "note", "ok"]
    got = {"rows": len(rows), "id": sum(int(r[0]) for r in rows)}
    for i, name in enumerate(names, 1):
        got["nulls " + name] = sum(r[i] is None for r in rows)
    col = lambda i: (r[i] for r in rows if r[i] is not None)
    day = lambda s: dt.date.fromisoformat(s[:10]).toordinal()
    got["big"] = sum(int(x) for x in col(1))
    got["dose"] = sum((Decimal(x) for x in col(2)), Decimal(0))
    got["dose by id"] = sum((int(r[0]) * Decimal(r[2]) for r in rows if r[2] is not None), Decimal(0))
    got["yield bits"] = sum(struct.unpack(">q", struct.pack(">d", float(x)))[0] for x in col(3))
    got["made days"] = sum(day(x) - day("1900-01-01") for x in col(4))
    got["stamp ticks"] = sum((day(x) - day("2000-01-01")) * 864 * 10**9 + ticks(x[11:]) for x in col(5))
    got["shift ticks"] = sum(ticks(x) for x in col(6))
    got["ok"] = sum(x in ("True", "1") for x in col(8))
    got["note hash"] = sum(int.from_bytes(hashlib.sha256(f"{r[0]}|{r[7]}".encode("utf-16-le")).digest()[:7], "big")
                           for r in rows if r[7] is not None)
    return got


def limited():
    p = start(server="x", sql="SELECT 1")
    out, err = p.communicate(timeout=120)
    text = out.decode("utf-8", "replace").strip()
    say(p.returncode == 3 and text == "LIMITED", "restricted PowerShell is noticed", f"exit {p.returncode}: {text!r} {err[:300]!r}")


def big(where, expected):
    sql = f"SELECT id, big, dose, yield, made, stamp, shift, note, ok FROM dbo.lots WHERE '{MARK}' <> ''"
    begun = time.time()
    p = start(sql=sql, **where)
    # While it runs: every command line that Windows and Linux show. The helper must be there, the query must not.
    seen = subprocess.run([*SHELL, "Start-Sleep 4; Get-CimInstance Win32_Process | ForEach-Object { $_.CommandLine }"],
                          check=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True, errors="replace")
    linux = ""
    for f in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            linux += f.read_bytes().decode("utf-8", "replace")
        except OSError:  # ended meanwhile
            pass
    running = p.poll() is None
    out, err = p.communicate(timeout=1200)
    say(running and "mentat-sso-helper" in seen.stdout and "mentat-sso-helper" in linux, "process lists were read during the query")
    say(MARK not in seen.stdout and MARK not in linux, "query text is in no process list")
    if p.returncode:
        return say(False, "1 million rows", err.decode("utf-8", "replace"))
    took = time.time() - begun
    got = sums(value_rows(out))
    for name, want in expected.items():
        say(Decimal(got[name]) == Decimal(want), f"server's {name}", f"server {want}, here {got[name]}")
    print(f"      {took:.0f} s, {len(out) / 1e6:.0f} MB")


def main():
    if sys.argv[1] == "--limited":
        limited()
        return
    expected = dict(line.strip().split("|") for line in Path(sys.argv[1]).read_text().splitlines() if "|" in line)
    account, server = sys.argv[2].replace("\\\\", "\\"), sys.argv[3]
    say(len(expected) == 19, "the server's own numbers are all there", str(len(expected)))
    say(getpass.getuser().lower() != account.split("\\")[-1].lower(), "WSL and Windows names differ",
        f"WSL {getpass.getuser()}, Windows {account}")
    dsns = subprocess.run([*SHELL, "Get-OdbcDsn | ForEach-Object { $_.Name }"], check=False, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    say("FabDemo" in dsns.stdout.split(), "ODBC source is listed", " ".join(dsns.stdout.split()))
    who = ("SELECT ORIGINAL_LOGIN(), c.auth_scheme, c.net_transport, c.encrypt_option, "
           "CAST(SERVERPROPERTY('IsIntegratedSecurityOnly') AS int) FROM sys.dm_exec_connections c WHERE c.session_id = @@SPID")
    for name, where in (("server name", {"server": server, "database": "FabDemo"}), ("ODBC source", {"dsn": "FabDemo"})):
        print(f"--- by {name}")
        rows, err = ask(sql=who, **where)
        say(bool(rows) and rows[0][0].lower() == account.lower() and rows[0][1] in ("NTLM", "KERBEROS") and rows[0][4] == "1",
            "database reports the Windows user, passwords are switched off", f"{rows} {err}")
        rows, err = ask(sql="SELECT CAST('2026-12-30' AS date), CAST(NULL AS int), N''", **where)
        say(rows == [["2026-12-30 00:00:00.0000000", None, ""]], "one row with a date and an empty value", f"{rows} {err}")
        rows, err = ask(sql="SELECT COUNT(*) FROM dbo.lots WHERE note = @p0", params=["晶圆批次 4"], **where)
        say(rows == [["1"]], "an input that is no part of the query text", f"{rows} {err}")
        big(where, expected)
    print("--- for information: the same source read by .NET's own ODBC reader")
    print("     ", *ask(odbc="FabDemo", sql=who))
    for kind in ("date", "time(7)", "datetime2(7)", "datetimeoffset", "decimal(38,10)", "nvarchar(20)", "bigint"):
        value = "12" if kind in ("bigint", "decimal(38,10)", "nvarchar(20)") else "2026-12-30 10:11:12.1234567"
        print(f"      {kind}:", *ask(odbc="FabDemo", sql=f"SELECT CAST('{value}' AS {kind})"))


main()
print("RESULT:", "FAIL " + "; ".join(failed) if failed else "PASS")
sys.exit(bool(failed))
