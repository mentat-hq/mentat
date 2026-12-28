"""Hands-off asks before a command throws away data in a database (databases.py)."""
import time

import pytest
from test_hands_off import _ui

from mentat import approvals, databases


@pytest.fixture
def ui(tmp_path):
    ui = _ui(tmp_path)
    for name, text in {"reset.sql": "select 1;\n-- all of it\nTRUNCATE lots;", "read.sql": "-- drop table x\nselect 'drop' from lots where a = 1;", "in.sql": "\\i sub/reset.sql\n",
                       "sub/reset.sql": "DELETE FROM lots", "gone.sql": "\\i nowhere.sql", "wide.sql": "", "q.sql": "select 1", "sub/q.sql": "drop table lots", "go.sql": "USE prod\nGO\nDELETE lots\nGO", "two.sql": "DELETE FROM lots\nIF 1 = 1 SELECT 1 FROM x WHERE 1 = 0",
                       "a.sql": "\\i b.sql", "b.sql": "\\i c.sql", "c.sql": "drop table lots", "pg.sql": "attach 'postgres:db'; drop table lots", "clean.js": "const o = {a: 1};\ndelete o.a;", "backfill.sql": "ALTER TABLE lots ADD COLUMN grade text;\nUPDATE lots SET grade = 'A';", "fix.sql": "UPDATE lots\nSET a = CASE\n  WHEN b > 1 THEN 1\n  ELSE 0\nEND\nWHERE id = 3;", "loop.sql": "\\i loop.sql\n" * 30 + "select 1", "fk.sql": "create table a (b int references c on delete cascade);\nGO\nselect 1"}.items():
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
    "psql -c \"update lots set a = 1\"", "psql -c 'UPDATE lots SET a = 1 WHERE true'", "psql -c 'update lots set a = 1 -- where id = 3'",
    "psql -c 'update lots set a = (select max(x) from b where b.id = lots.id)'", "psql -c 'with u as (update lots set a = 1 returning *) select * from u where id = 3'",
    "psql -c 'with d as (delete from lots returning *) select * from d where id = 3'", "psql -c 'update lots set a = 1; select * from lots where id = 3'",
    "sqlcmd -Q 'UPDATE dbo.lots SET a = 1\nSELECT * FROM lots WHERE id = 3'", "psql -f backfill.sql", "bq query --nouse_legacy_sql 'UPDATE ds.lots SET a = 1 WHERE true'",
    "sqlcmd -Q \"EXEC('update lots set a = 1; select 1 from x where a = 1')\"", "snow sql -q 'CREATE OR REPLACE SCHEMA prod'", "snow sql -q 'insert overwrite into lots select * from s'",
    "beeline -e 'INSERT OVERWRITE TABLE lots SELECT * FROM s'", "bq load --replace ds.lots x.csv", "clickhouse-client -q 'ALTER TABLE lots DELETE WHERE 1'",
    "clickhouse-client -q 'ALTER TABLE lots UPDATE a = 1 WHERE 1'", "mongosh --eval 'db.lots.updateMany({}, {$set: {a: 1}})'",
    "mysql -e \"insert into log values ('O\\'Brien'); truncate lots; select 'done'\" db", "sqlcmd -Q \"select [it's] from t; DELETE lots; print 'x'\"", "psql -c \"select E'it\\'s'; update lots set a = 1; select 'a'\"",
    "sqlcmd -Q \"DELETE c FROM dbo.[Case] c\nSELECT * FROM audit WHERE id = 1\"", "sqlcmd -Q 'update c set a = 1 from dbo.[Case] c\nSELECT * FROM audit WHERE id = 1'",
    "snow sql -q 'create or replace database prod'", "snow sql -q 'create or replace transient schema s'", "bq query --replace=true 'select 1'", "clickhouse-client -q 'alter table lots on cluster c delete where 1'",
])
def test_it_asks(ui, command):
    why = approvals.hands_off_asks(ui, command)
    assert "database" in why, why
    assert approvals.remember_options(ui, command).keys() == {"why"}  # no Always


@pytest.mark.parametrize("command", [
    'psql "$DATABASE_URL" -c "select * from lots"', 'psql -q "$DATABASE_URL" -f read.sql', "psql -c \"insert into lots values ('x')\"", "psql -c 'delete from lots where id = 3'",
    "psql -c 'delete from a using b where a.id = b.id'", "psql -f fk.sql", "psql -c 'create table a (b int)'", "psql -c 'drop index a_idx'", "psql -c 'alter table a drop constraint c'", "psql -c \"select truncate(a, 2) from lots\"",
    "sqlcmd -S db -Q 'select 1; drop table if exists #t'", "sqlcmd -S db -Q \"delete from lots\nwhere id in (\n select id from old)\"", "snow sql -q 'select 1'", "mysql db < read.sql", "redis-cli get a", "redis-cli del a",
    "mongosh --eval 'db.lots.deleteOne({a: 1})'", "mongosh --eval 'db.lots.deleteMany({a: 1})'", "pg_restore -Fc -d prod x.dump", "pg_dump prod > x.sql", "echo 'select 1' | psql", "psql -l", "psql --version",
    "grep -rn 'DROP TABLE' psql/", "git commit -m 'psql: drop table lots'", "echo 'drop table lots' > psql.txt", "pip install duckdb", "rm -rf build", "psql -c \"$(cat read.sql)\"", "Q='select 1'; psql -c \"$Q\"",
    "psql -c 'select 1' | head -5", "truncate -s 0 redis-cli", "find sql -name '*.sql'", "echo \"insert into lots values " + "(1, 2), " * 99 + "(1, 2)\" | psql",
    "sqlite3 x.db 'drop table lots'", "duckdb x.db -c 'delete from lots'", "mysql -h \"$MYSQL_HOST\" -p\"$MYSQL_PW\" -e 'select 1'", "psql -c 'select 1' > reset.sql", "psql -f read.sql -o out.sql", "psql -f loop.sql",
    "sqlcmd -Q \"EXEC dbo.report\n  @from = 1\"", "psql -c 'select a,\n  source,\n  b from lots'", "mysql source_db -e 'select 1'", "python3 rows.py | psql -c 'copy lots from stdin'", "sqlcmd -Q 'TRUNCATE TABLE #t'",
    "psql -c \"select * from lots where id = $ID\"", "cat > q.sql <<EOF\nselect 1;\nEOF\npsql -f q.sql", "which dropdb", "sed s/a/b/ q.sql | psql", "psql -Ujeff -c 'select 1'", "influx -format csv -execute 'show databases'", "bq load ds.t \"$CSV\" schema.json", "bq show \"$T\"", "git add q.sql; psql -f q.sql",
    "mongosh clean.js", "psql -f q.sql -f q.sql", "dropdb --help", "psql -c 'grant truncate on lots to me'", "psql -c 'drop materialized view a'",
    "psql -c 'update lots set a = 1 where id = 3'", "psql -c \"update lots set note = 'done :)' where id = 3\"", "psql -c \"update pages set body = '<p>a &amp; b</p>' where id = 1\"",
    "psql -f fix.sql", "psql -c 'update lots set a = (\n select max(x)\n from b\n where b.id = lots.id\n)\nwhere lots.id < 100'", "psql -c 'update lots set (a, b) = (1, 2) where id = 3'",
    "psql -c 'update lots set a = 1,\n  commit = 2\nwhere id = 3'", "psql -c 'update lots set a = b.a from b where b.id = lots.id'",
    "sqlcmd -Q 'UPDATE l SET a = b.a FROM lots l JOIN b ON b.id = l.id'", "sqlcmd -Q 'UPDATE TOP (10) lots SET a = 1'", "sqlcmd -Q 'UPDATE #t SET a = 1'",
    "mysql -e 'update lots set a = 1 limit 5' db", "psql -c 'select * from lots for update'", "psql -c 'insert into lots values (1) on conflict (id) do update set a = 1'",
    "mysql -e 'insert into lots values (1) on duplicate key update a = 2' db", "psql -c 'merge into lots t using s on t.id = s.id when matched then update set a = s.a'",
    "psql -c 'create table a (b int references c on update set null)'", "psql -c 'grant update on lots to me'",
    "psql -c 'create trigger t after update on lots for each row execute function f()'", "psql -c 'create policy p on lots for update using (true)'",
    "sqlcmd -Q 'UPDATE STATISTICS dbo.lots\nSET NOCOUNT ON'", "psql -c 'select last_update from lots'",
    "cat > notes.md <<EOF\nPlease update the README and set the version.\nEOF\npsql -c 'select 1'", "psql -c 'create or replace view v as select 1'",
    "snow sql -q 'create or replace temporary table t as select 1'", "mysql -e 'replace into lots values (1, 2)' db", "beeline -e \"INSERT OVERWRITE DIRECTORY '/tmp/x' SELECT * FROM lots\"",
    "snow sql -q 'copy into @s/x from lots overwrite = true'", "bq load --noreplace ds.lots x.csv", "clickhouse-client -q 'ALTER TABLE lots DELETE WHERE id = 3'",
    "clickhouse-client -q 'ALTER TABLE lots\nDELETE WHERE id = 3'", "mongosh --eval 'db.lots.updateMany({a: 1}, {$set: {b: 2}})'", "mongosh --eval 'db.lots.replaceOne({_id: 1}, {a: 1})'",
    "sqlcmd -Q 'merge lots as t using s on t.id = s.id when not matched by source then delete;'", "sqlite3 x.db 'update lots set a = 1'",
    "duckdb x.db -c 'create or replace table lots as select 1'", "snow sql -q 'create or replace table lots as select 1'",
    "psql <<'E'\nUPDATE t SET body = 'Hi,\n\nPlease look.\nIf it is fine, reply.\nEnd of message.' WHERE id = 3;\nE", "psql -c \"insert into t values ('Please update profile and set visible = yes')\"",
    "sqlcmd -Q 'CREATE TRIGGER t ON lots AFTER INSERT, UPDATE AS\nBEGIN\n  SET @n = 1\nEND'", "mysql -e \"select 'search and replace database names'\" db", "beeline -e \"INSERT OVERWRITE TABLE lots PARTITION (d='1') SELECT 1\"",
])
def test_reading_and_changing_rows_does_not(ui, command):
    assert not approvals._destroys(ui, command)


def test_the_card_says_which(ui):
    assert "changes every row of a database table: update lots" in approvals._destroys(ui, "psql -c 'update lots set a = 1'")
    assert "deletes data in a database" in approvals._destroys(ui, "psql -c 'delete from lots'")


def test_a_remembered_tool_does_not_cover_it(ui, monkeypatch):
    monkeypatch.setattr(approvals, "sandbox_ready", lambda: True)
    monkeypatch.setattr(approvals, "_guard_ready", lambda: True)
    drop, ui.chat_rules = "psql -c 'drop table lots'", [{"kind": "prefix", "rule": "psql"}]
    assert approvals.runs_unasked(ui, "psql -c 'select 1'") and not approvals.runs_unasked(ui, drop)
    ui.hands_off = []
    assert not approvals._destroys(ui, drop)  # the other modes are as before


def test_long_code_takes_no_time():
    start = time.monotonic()
    for text in ("update t set a = 1 where x (\nset ", "delete from t where x case\nif ", "where  " + " " * 40):
        try:
            databases._in("delete from t " + text * 3000)
        except databases._Unseen:
            pass  # asks
    assert time.monotonic() - start < 20


def test_it_never_fails(ui, monkeypatch):
    for command in ("psql -f " + "x" * 5000, "psql -f 'a\0b'", "psql -f \"${"):  # a file that can't be read
        assert approvals._destroys(ui, command) == approvals.databases.UNSEEN and approvals.hands_off_asks(ui, command) and approvals.remember_options(ui, command), command
    for command in ("psql -c '", "psql <<EOF", "psql < ", "| psql", "for f in; do psql -f $f; done", "Q=$Q; psql -c $Q"):  # these bring no code
        assert approvals._destroys(ui, command) == "" and approvals.remember_options(ui, command), command
        approvals.hands_off_asks(ui, command)
    monkeypatch.setattr(approvals.databases, "destroys", lambda *a: 1 / 0)
    assert approvals._destroys(ui, "psql") == approvals.databases.UNSEEN
