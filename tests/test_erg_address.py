"""Where a database is: every way to write one address gives one name, and no password stays (src/mentat/erg/address.py)."""
import time

import pytest

from mentat.erg import address
from mentat.erg.address import AddressError, read, without_password

SAME = {
    "sqlserver/sql01.corp.example/factory": [
        "sqlserver://sql01.corp.example/Factory", "SQLSERVER://SQL01.CORP.EXAMPLE/FACTORY", "sqlserver://sql01.corp.example:1433/Factory",
        "mssql://qc:pa@ss@sql01.corp.example/Factory", "mssql+pyodbc://qc:x@sql01.corp.example/Factory?driver=ODBC+Driver+18+for+SQL+Server",
        "jdbc:sqlserver://sql01.corp.example:1433;databaseName=Factory;encrypt=true;", "jdbc:sqlserver://;serverName=sql01.corp.example;databaseName=Factory",
        "sqlserver://sql01.corp.example;databaseName=Factory", "mssql://sql01.corp.example;databaseName=Factory",
        "Server=sql01.corp.example;Database=Factory;Trusted_Connection=yes", "Server=tcp:sql01.corp.example,1433;Initial Catalog=Factory;User ID=qc;Password=x;",
        "Data Source=sql01.corp.example ; Initial Catalog = Factory", "Driver={ODBC Driver 18 for SQL Server};Server=sql01.corp.example;UID=qc;PWD={a;b}}c};Database=Factory",
        "sqlserver://sql01.corp.example./Factory", "Server=sql01.corp.example\\MSSQLSERVER;Database=Factory"],
    "sqlserver/sql01,1444/factory": ["sqlserver://sql01:1444/Factory", "Server=sql01,1444;Database=Factory", "jdbc:sqlserver://sql01:1444;database=Factory", "Addr=SQL01, 1444;Database=Factory"],
    "sqlserver/sql01\\lab/factory": ["Server=SQL01\\Lab;Database=Factory", "jdbc:sqlserver://sql01\\LAB;databaseName=Factory", "jdbc:sqlserver://sql01;instanceName=lab;databaseName=Factory", "sqlserver://sql01\\lab/Factory"],
    "sqlserver/localhost/factory": ["Server=.;Database=Factory", "Server=(local);Database=Factory", "sqlserver://localhost/Factory"],
    "snowflake/acme-plant1/plant": [
        "snowflake://acme-plant1/PLANT", "snowflake://ACME-PLANT1/plant/MES?warehouse=QC", "https://acme-plant1.snowflakecomputing.com/?db=PLANT", "snowflake://qc:x@acme-plant1/PLANT",
        "jdbc:snowflake://acme-plant1.snowflakecomputing.com/?user=qc&password=x&db=PLANT&warehouse=QC", "https://app.snowflake.com/acme/plant1/?db=PLANT#/data"],
    "snowflake/acme-test-plant/plant": ["snowflake://acme-test_plant/PLANT", "https://acme-test-plant.snowflakecomputing.com/?db=PLANT"],
    "snowflake/xy12345.us-east-2.aws/plant": ["snowflake://xy12345.us-east-2.aws/PLANT", "https://xy12345.us-east-2.aws.snowflakecomputing.com?db=PLANT", "https://app.snowflake.com/us-east-2.aws/xy12345/?db=PLANT"],
}


@pytest.mark.parametrize("name, text", [(n, t) for n, texts in SAME.items() for t in texts])
def test_one_name_for_each_way_to_write_it(name, text):
    assert read(text).address.name == name


def test_two_servers_never_share_a_name():
    texts = ["sqlserver://sql01/F", "sqlserver://sql01.corp.example/F", "sqlserver://sql01:1444/F", "sqlserver://sql01\\lab/F", "Server=sql01\\lab,1433;Database=F", "Server=sql01\\lab,1444;Database=F",
             "sqlserver://sql01/G", "snowflake://sql01/F", "https://sql01.snowflakecomputing.cn/?db=F"]
    assert len({read(t).address.name for t in texts}) == len(texts)


@pytest.mark.parametrize("text", [
    "", "why is this going bad?", "postgresql://u:p@db/F", "sqlserver://sql01", "sqlserver://-oProxy/F", "sqlserver://sql01/-Q", "sqlserver://sql 01/F", "sqlserver://sql01:99999/F", "sqlserver://sql01/F%0Ago",
    "Server=np:\\\\.\\pipe\\sql;Database=F", "Server=sql01;Database=F'; DROP", "snowflake://-c/F", "https://app.snowflake.com/", "https://evil.example/snowflakecomputing.com?db=F", "snowflake://a/../b",
    "sqlserver://\u017fab.corp.example/Factory", "sqlserver://\u212aab.corp.example/Factory", "Server=sql01\\\u212aab;Database=F", "snowflake://\u017fab/F", "https://app.snowfla\u212ae.com/acme/plant1/?db=F", "sqlserver://müller-sql/Factory"])
def test_what_is_no_address_is_refused(text):
    with pytest.raises(AddressError):
        read(text)


@pytest.mark.parametrize("text", [
    "mssql://qc:S3cret-Pw@sql01/F", "sqlserver://qc:S3cret-Pw@sql01:1433/F why is it bad?", "mssql+pyodbc://qc:S3cret-Pw@sql01/F", "snowflake://qc:S3cret-Pw@acme-p/F", "jdbc:snowflake://acme-p/?user=qc&password=S3cret-Pw&db=F",
    "Server=sql01;Database=F;User Id=qc;Password=S3cret-Pw", "server=sql01;pwd=S3cret-Pw;database=F", "Server=sql01;PWD={S3cret-Pw};Database=F", 'Server=sql01;Password="S3cret-Pw;x";Database=F', "Server=sql01;Password='S3cret-Pw';Database=F",
    "Server=sql01;Password = S3cret-Pw ;Database=F", "jdbc:sqlserver://sql01;user=qc;password={S3cret-Pw}}x;y};databaseName=F", "query:\nServer=sql01;Database=F;Pwd=S3cret-Pw\nSELECT 1", "mssql://qc:S3cret-Pw@x@sql01/F",
    "mssql://qc:a/S3cret-Pw@sql01/F", "mssql://qc:a:S3cret-Pw@sql01/F", "mssql://:S3cret-Pw@sql01/F", "private_key_file_pwd=S3cret-Pw", "look: jdbc:sqlserver://sql01;databaseName=F;password=S3cret-Pw; why?", "sqlserver://qc:S3cret-Pw@sql01/F?password=S3cret-Pw",
    "Server=sql01;Password=correct horse S3cret-Pw;Database=F", "Server=sql01;PWD={S3cret-Pw;x", 'Server=sql01;PWD="S3cret-Pw;x', "mssql://qc:S3cret-Pw", "sqlserver://qc:S3cret-Pw/F", "mssql://qc:S3cret-Pw@", "postgresql://qc:S3cret-Pw@sql01/F", "oracle+x://qc:S3cret-Pw",
    "Server=sql01;AccessToken=S3cret-Pw", "oauth_token=S3cret-Pw", "client_secret=S3cret-Pw", "Server=sql01;Password=ab&S3cret-Pw;Database=F", "Password='a'S3cret-Pw", "PWD={a}S3cret-Pw}", "postgresql://qc:a/S3cret-Pw@db/F", "Server=sql01; Password\u00a0= S3cret-Pw", "private_key=S3cret-Pw", "1.https://qc:S3cret-Pw@sql01/F", "1.mssql://qc:S3cret-Pw@sql01/F", "mssql://a?b:S3cret-Pw@sql01/F", "https://us#er:S3cret-Pw@sql01/F", "mssql://u:1444/F?a://S3cret-Pw@sql01/F", "https://qc:a#S3cret-Pw@sql01/F", "mssql://ana@corp.example:S3cret-Pw", "http://sql01:80,mssql://qc:S3cret-Pw@sql01/F", "snowflake://qc@acme-p/F?private_key_file_pwd=S3cret-Pw&role=R why is it bad?"])
def test_a_password_is_cut_out_and_the_rest_stays(text):
    kept, taken = without_password(text)
    assert "S3cret-Pw" not in kept and taken and any("S3cret-Pw" in p for p in taken)
    assert without_password(kept) == (kept, [])
    assert all(word in kept for word in ("sql01", "why is it bad?", "SELECT 1", "why?", "databaseName=F") if word in text)


def test_an_error_never_repeats_what_could_be_a_password():
    for text in ("mssql://qc:12345", "mssql://qc:S3cret-Pw/F", "Server=qc:S3cret-Pw;Database=F", "snowflake://qc:S3cret-Pw"):
        with pytest.raises(AddressError) as e:
            read(text)
        assert "S3cret" not in str(e.value) and "12345" not in str(e.value)


def test_the_password_as_it_was_meant():
    assert without_password("PWD={a;b}}c};Database=F")[1] == ["a;b}c"] and without_password("mssql://qc:p%40ss@sql01/F")[1] == ["p@ss"]


@pytest.mark.parametrize("text", ["SELECT password FROM users", "SELECT a FROM t WHERE reset_token = @t AND active = 1", "\"sqlserver://sql01:1444\"", "see sqlserver://sql01:1444.", "the password is wrong", "https://user@example.com/a:b", "Password=", "token_count=5 rows", "mail qc@corp.example: why?", "http://localhost:8080/a@b", "sqlserver://sql01:1433/F why?", "jdbc:sqlserver://sql01:1433;databaseName=F", "jdbc:sqlserver://sql01.corp.example:1444;user=ana@corp.example;databaseName=Factory", "sqlserver://sql01.corp.example:1444/Factory?user=ana@corp.example", "private_key_file=/home/qc/key.p8", "file:///c:/a@b", "ssh://git@github.example:org/repo.git", "Server=h;Password=;Trusted_Connection;Database=F", "http://a.example:80,http://b.example:81/x@y", "sqlserver://[::1]:1433/F", "Database=F;Encrypt=yes"])
def test_other_text_stays_as_it_is(text):
    assert without_password(text) == (text, [])


@pytest.mark.parametrize("text, host, port, user, database, taken", [
    ("jdbc:sqlserver://sql01.corp.example:1444;user=qc;password=Qc@S3cretTail;databaseName=Factory", "sql01.corp.example", 1444, "qc", "Factory", ["Qc@S3cretTail"]),
    ("jdbc:sqlserver://sql01.corp.example:1444;user=ana@corp.example;databaseName=Factory", "sql01.corp.example", 1444, "ana@corp.example", "Factory", []),
    ("sqlserver://sql01;databaseName=F", "sql01", 0, "", "F", []),
    ("sqlserver://sql01.corp.example:1444;databaseName=F;user=a;password=S3cret", "sql01.corp.example", 1444, "a", "F", ["S3cret"]),
    ("sqlserver://sql01.corp.example:1444;databaseName=F;user=ana@corp.example;password=Qc@S3cret", "sql01.corp.example", 1444, "ana@corp.example", "F", ["Qc@S3cret"]),
    ("mssql://sql01;databaseName=F", "sql01", 0, "", "F", []),
    ("mssql://sql01.corp.example:1444;databaseName=F;user=a;password=S3cret", "sql01.corp.example", 1444, "a", "F", ["S3cret"]),
    ("mssql://sql01.corp.example:1444;databaseName=F;user=ana@corp.example;password=Qc@S3cret", "sql01.corp.example", 1444, "ana@corp.example", "F", ["Qc@S3cret"]),
    ("mssql://ana@corp.example:S3cret-Pw@sql01.corp.example/Factory", "sql01.corp.example", 0, "ana@corp.example", "Factory", ["S3cret-Pw"]),
    ("mssql://ana%40corp.example:S3cret-Pw@sql01.corp.example/Factory", "sql01.corp.example", 0, "ana@corp.example", "Factory", ["S3cret-Pw"]),
    ("mssql://ana@corp.example:Qc@S3cret:1#2%2F3@sql01.corp.example:1444/Factory", "sql01.corp.example", 1444, "ana@corp.example", "Factory", ["Qc@S3cret:1#2/3"]),
    ("sqlserver://sql01.corp.example:1444/Factory?user=ana@corp.example", "sql01.corp.example", 1444, "ana@corp.example", "Factory", []),
    ("Server=sql01.corp.example,1444;Database=Factory;User ID=ana@corp.example;Password={Qc;S3cret@Tail}", "sql01.corp.example", 1444, "ana@corp.example", "Factory", ["Qc;S3cret@Tail"]),
    ("Server=sql01.corp.example;Pwd=S3cret;;Database=Factory", "sql01.corp.example", 0, "", "Factory", ["S3cret"]),
    ("sqlserver://sql01.corp.example/Müller", "sql01.corp.example", 0, "", "Müller", []),
])
def test_an_at_in_a_user_or_behind_a_port_never_moves_the_host(text, host, port, user, database, taken):
    found, (kept, passwords) = read(text), without_password(text)
    assert (found.address.host, found.address.port, found.user, found.address.database) == (host, port, user, database)
    assert "S3cret" not in kept and "Qc" not in kept and passwords == taken


@pytest.mark.parametrize("text, expected, secret", [
    ("mssql://qc:S3cretHead/S3cret-Pw@sql01.corp.example/Factory", "mssql://qc:@sql01.corp.example/Factory", "S3cretHead/S3cret-Pw"),
    ("mssql://qc:1444/S3cret-Pw@sql01.corp.example/Factory", "mssql://qc:@sql01.corp.example/Factory", "1444/S3cret-Pw"),
    ("mssql://ana@corp.example:1444/S3cret-Pw@sql01.corp.example/Factory", "mssql://ana@corp.example:@sql01.corp.example/Factory", "1444/S3cret-Pw"),
    ("jdbc:sqlserver://qc:1444;S3cret-Pw@sql01.corp.example;databaseName=Factory", "jdbc:sqlserver://qc:@sql01.corp.example;databaseName=Factory", "1444;S3cret-Pw"),
    ("sqlserver://qc:1444;S3cret-Pw@sql01.corp.example;databaseName=Factory", "sqlserver://qc:@sql01.corp.example;databaseName=Factory", "1444;S3cret-Pw"),
    ("jdbc:sqlserver://sql01.corp.example:1444;user=qc;password=Qc;S3cret-Pw;databaseName=Factory", "jdbc:sqlserver://sql01.corp.example:1444;user=qc;password=;databaseName=Factory", "Qc;S3cret-Pw"),
    ("mssql://qc:1444?S3cret-Pw@sql01.corp.example/Factory", "mssql://qc:@sql01.corp.example/Factory", "1444?S3cret-Pw"),
    ("mssql://qc:1444/F?a://S3cret-Pw@sql01.corp.example/Factory", "mssql://qc:@sql01.corp.example/Factory", "1444/F?a://S3cret-Pw"),
    ("mssql://qc:Qc?a=S3cret-Pw@sql01.corp.example/Factory", "mssql://qc:@sql01.corp.example/Factory", "Qc?a=S3cret-Pw"),
    ("sqlserver://qc:Qc;a=S3cret-Pw@sql01.corp.example/Factory", "sqlserver://qc:@sql01.corp.example/Factory", "Qc;a=S3cret-Pw"),
    ("mssql://qc:S3cret-Pw@sql01.corp.example/Factory?user=ana@corp.example", "mssql://qc:@corp.example", "S3cret-Pw@sql01.corp.example/Factory?user=ana"),
])
def test_a_password_that_hides_where_the_host_starts_is_refused_and_cut(text, expected, secret):
    assert without_password(text) == (expected, [secret])
    with pytest.raises(AddressError, match="This is no address") as e:
        read(text)
    assert "S3cret" not in str(e.value)


def test_user_and_server_as_the_tools_take_them():
    found = read("Server=SQL01\\Lab,1444;Database=Factory;User ID=CORP\\svc_qc;Password=x")
    assert found.user == "CORP\\svc_qc" and found.address.server == "sql01\\lab,1444" and found.address.database == "Factory"
    assert read("mssql://qc%40corp:x@sql01/F").user == "qc@corp" and address.Address("sqlserver", "a", "B").name == "sqlserver/a/b"


def test_a_long_line_takes_no_time():
    start = time.monotonic()
    for text in ("ab-" * 40_000, "a:b@" * 30_000, "mssql://" * 10_000, "Password=" * 5_000, "a={;" * 30_000 + "}x", "a=" + " " * 100_000 + "x",
                 "sqlserver://;" * 9_000, "http://x?" * 9_000, "sqlserver://a:1;b=" * 9_000, "sqlserver://a:1;b=x@" * 9_000, "a://b@" * 9_000, "ssh://a@b:c" * 9_000, "1." * 60_000, "password=" + ";a" * 40_000):
        without_password(text)
        with pytest.raises(AddressError):
            read(text)
    assert time.monotonic() - start < 5


def test_a_server_by_the_way_that_it_is_reached():
    for way in ("tcp:", "np:", "lpc:", ""):
        assert read(f"Server={way}SQL01\\FAB;Database=F").address.name == "sqlserver/sql01\\fab/f"
