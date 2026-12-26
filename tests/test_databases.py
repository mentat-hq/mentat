"""Hands-off asks before a command throws away data in a database (databases.py)."""
import pytest
from test_hands_off import _ui

from mentat import approvals


@pytest.fixture
def ui(tmp_path):
    ui = _ui(tmp_path)
    for name, text in {"reset.sql": "select 1;\n-- all of it\nTRUNCATE lots;", "read.sql": "-- drop table x\nselect 'drop' from lots where a = 1;", "in.sql": "\\i sub/reset.sql\n",
                       "sub/reset.sql": "DELETE FROM lots", "gone.sql": "\\i nowhere.sql", "wide.sql": "", "q.sql": "select 1", "sub/q.sql": "drop table lots", "go.sql": "USE prod\nGO\nDELETE lots\nGO", "two.sql": "DELETE FROM lots\nIF 1 = 1 SELECT 1 FROM x WHERE 1 = 0",
                       "a.sql": "\\i b.sql", "b.sql": "\\i c.sql", "c.sql": "drop table lots", "pg.sql": "attach 'postgres:db'; drop table lots", "clean.js": "const o = {a: 1};\ndelete o.a;", "loop.sql": "\\i loop.sql\n" * 30 + "select 1", "fk.sql": "create table a (b int references c on delete cascade);\nGO\nselect 1"}.items():
        (ui.access.root / name).parent.mkdir(exist_ok=True)
        (ui.access.root / name).write_text(text)
    (ui.access.root / "wide.sql").write_text("DROP TABLE lots", "utf-16")  # as SQL Server's own tools save it
    return ui


@pytest.mark.parametrize("command", [
    'psql -c "DROP TABLE lots"', 'psql "$DATABASE_URL" -c "truncate lots"', "psql -c 'delete from lots'", "psql -c 'delete from lots where true'", "psql -c 'delete from lots -- where a=1'",
    "psql -c 'select 1; drop /* x */ schema prod cascade'", "psql -c \"select '--'; drop table x\"", "psql -c 'alter table lots drop column yield'", "psql -c 'alter table lots drop yield'",
    "psql -f reset.sql", "psql --file=reset.sql", "psql -freset.sql", "psql < reset.sql", "cat reset.sql | psql", "sed s/a/b/ reset.sql | psql -q", "psql -f in.sql", "cd sub && psql -f reset.sql",
    "psql <<'EOF'\nselect 1;\ndrop table lots;\nEOF", "cat > new.sql <<'EOF'\ndrop table lots;\nEOF\npsql -f new.sql", "psql <<< 'drop table lots'", "echo 'drop table lots' | psql", "printf 'truncate table lots' | mysql db",
    "Q='drop table lots'; psql -c \"$Q\"", 'psql -c "$(cat reset.sql)"', "bash -c \"psql -c 'drop table lots'\"", "if true; then psql -c 'drop table lots'; fi", "PGPASSWORD=x timeout 5 psql -c 'drop table lots'",
    "sqlcmd -S db -Q 'DROP TABLE lots'", "sqlcmd -S db -i reset.sql", "sqlcmd -S db -i wide.sql", "/opt/mssql-tools18/bin/sqlcmd -Q 'truncate table lots'", "sqlcmd.exe -Q 'drop database prod'", "sqlcmd -Q 'DELETE lots'",
    "snow sql -q 'drop table lots'", "snow sql -f reset.sql", "snow object drop table lots", "snowsql -q 'drop schema prod'", "mysql -e'drop table lots' db", "mysql -e 'DROP DATABASE prod'", "mysqladmin -f drop prod",
    "duckdb -c \"attach 'postgres:db'; drop table lots\"", "cqlsh -e 'DROP KEYSPACE prod'", "clickhouse-client -q 'truncate table lots'", "bq rm -f lots", "bq query 'drop table lots'",
    "mongosh --eval 'db.dropDatabase()'", "mongosh --eval 'db.lots.drop()'", "mongosh --eval 'db.lots.deleteMany({})'", "redis-cli FLUSHALL", "redis-cli -n 2 flushdb", "dropdb prod", "pg_restore --clean -d prod x.dump",
    "mongorestore --drop dump/", "docker exec -i db psql -U me -c 'drop table lots'", "kubectl exec db -- mongosh --eval 'db.dropDatabase()'", "docker exec mongo mongosh -f reset.sql",
    "psql -f nowhere.sql", "psql -f gone.sql", "gunzip -c dump.sql.gz | psql", "python3 gen.py | psql", 'psql -c "$SQL"', 'psql -c "$(python3 gen.py)"', "psql < \"$F\"", "for f in *.sql; do psql -f \"$f\"; done",
    "for f in $L; do psql -f \"$f\"; done", "cat \"$F\" | psql", "echo \"$Q\" | psql", "snow sql -q \"$Q\"", "bq query \"$Q\"", "psql -tAc \"$Q;\"", "ls *.sql | xargs psql -f", "psql -f ~nobody-here/x.sql",  # it can't be read
    "cd sub; psql -f q.sql", "(cd sub && psql -f q.sql)", "cp sub/q.sql q.sql && psql -f q.sql", "echo 'drop table lots' > q.sql; psql -f q.sql", "sed -i s/a/b/ q.sql && psql -f q.sql",
    "cat *.sql | psql", "Q='drop table lots'; echo \"$Q\" | psql", "Q='drop table a'; psql -c \"$Q\"; Q='select 1'; psql -c \"$Q\"", "psql <<EOF\n\\i reset.sql\nEOF", "cat > a.txt <<EOF\nhi\nEOF\npsql -f nowhere.sql",
    "sqlcmd -Q 'USE prod\nDELETE lots'", "sqlcmd -i go.sql", "sqlcmd -i two.sql", "pg_restore -Fc -1c -d prod x.dump", "sqlplus me@db @reset.sql", "psql -f a.sql", "A=$B; B=$A; psql -c \"$A\"", "Q=\"$Q drop table lots;\"; psql -c \"$Q\"", "echo 'drop table lots' > ./q.sql; psql -f q.sql", "git checkout main -- q.sql && psql -f q.sql",
    "mysql -uexample -e \"$Q\"", "psql <<< \"$Q\"", "duckdb -c '.read pg.sql'", "duckdb < pg.sql", "mysql -Ne \"$Q\"", "mongosh --eval 'i--; db.lots.drop()'",
])
def test_it_asks(ui, command):
    why = approvals.hands_off_asks(ui, command)
    assert "database" in why, why
    assert approvals.remember_options(ui, command).keys() == {"why"}  # no Always


@pytest.mark.parametrize("command", [
    'psql "$DATABASE_URL" -c "select * from lots"', 'psql -q "$DATABASE_URL" -f read.sql', "psql -c \"insert into lots values ('x')\"", "psql -c \"update lots set a = 1\"", "psql -c 'delete from lots where id = 3'",
    "psql -c 'delete from a using b where a.id = b.id'", "psql -f fk.sql", "psql -c 'create table a (b int)'", "psql -c 'drop index a_idx'", "psql -c 'alter table a drop constraint c'", "psql -c \"select truncate(a, 2) from lots\"",
    "sqlcmd -S db -Q 'select 1; drop table if exists #t'", "sqlcmd -S db -Q \"delete from lots\nwhere id in (\n select id from old)\"", "snow sql -q 'select 1'", "mysql db < read.sql", "redis-cli get a", "redis-cli del a",
    "mongosh --eval 'db.lots.deleteOne({a: 1})'", "mongosh --eval 'db.lots.deleteMany({a: 1})'", "pg_restore -Fc -d prod x.dump", "pg_dump prod > x.sql", "echo 'select 1' | psql", "psql -l", "psql --version",
    "grep -rn 'DROP TABLE' psql/", "git commit -m 'psql: drop table lots'", "echo 'drop table lots' > psql.txt", "pip install duckdb", "rm -rf build", "psql -c \"$(cat read.sql)\"", "Q='select 1'; psql -c \"$Q\"",
    "psql -c 'select 1' | head -5", "truncate -s 0 redis-cli", "find sql -name '*.sql'", "echo \"insert into lots values " + "(1, 2), " * 99 + "(1, 2)\" | psql",
    "sqlite3 x.db 'drop table lots'", "duckdb x.db -c 'delete from lots'", "mysql -h \"$MYSQL_HOST\" -p\"$MYSQL_PW\" -e 'select 1'", "psql -c 'select 1' > reset.sql", "psql -f read.sql -o out.sql", "psql -f loop.sql",
    "sqlcmd -Q \"EXEC dbo.report\n  @from = 1\"", "psql -c 'select a,\n  source,\n  b from lots'", "mysql source_db -e 'select 1'", "python3 rows.py | psql -c 'copy lots from stdin'", "sqlcmd -Q 'TRUNCATE TABLE #t'",
    "psql -c \"select * from lots where id = $ID\"", "cat > q.sql <<EOF\nselect 1;\nEOF\npsql -f q.sql", "which dropdb", "sed s/a/b/ q.sql | psql", "psql -Ujeff -c 'select 1'", "influx -format csv -execute 'show databases'", "bq load ds.t \"$CSV\" schema.json", "bq show \"$T\"", "git add q.sql; psql -f q.sql",
    "mongosh clean.js", "psql -f q.sql -f q.sql", "dropdb --help", "psql -c 'grant truncate on lots to me'", "psql -c 'drop materialized view a'"])
def test_reading_and_changing_rows_does_not(ui, command):
    assert not approvals._destroys(ui, command)


def test_a_remembered_tool_does_not_cover_it(ui, monkeypatch):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    monkeypatch.setattr(approvals, "_guard_ready", lambda: True)
    drop, ui.chat_rules = "psql -c 'drop table lots'", [{"kind": "prefix", "rule": "psql"}]
    assert approvals.runs_unasked(ui, "psql -c 'select 1'") and not approvals.runs_unasked(ui, drop)
    ui.hands_off = []
    assert not approvals._destroys(ui, drop)  # the other modes are as before


def test_it_never_fails(ui, monkeypatch):
    for command in ("psql -f " + "x" * 5000, "psql -f 'a\0b'", "psql -c '", "psql <<EOF", "psql < ", "| psql", "psql -f \"${", "for f in; do psql -f $f; done", "Q=$Q; psql -c $Q"):
        approvals.hands_off_asks(ui, command), approvals.remember_options(ui, command)
    monkeypatch.setattr(approvals.databases, "destroys", lambda *a: 1 / 0)
    assert approvals._destroys(ui, "psql") == approvals.databases.UNSEEN
