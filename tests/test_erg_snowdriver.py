"""Names and rights in the program that asks Snowflake (src/mentat/erg/snowdriver.py). The whole of it runs in test_erg_snowread.py."""
import json

import pytest

from mentat.erg import snowdriver


@pytest.mark.parametrize("name, sent", [("fab", "fab"), ("my db", '"my db"'), ('"my ""db"""', '"my ""db"""'), ('"P" ->> DROP TABLE t ->> SELECT "A"', '"""P"" ->> DROP TABLE t ->> SELECT ""A"""'), ("a; b", '"a; b"'), ('"', '""""')])
def test_a_name_stays_one_name(name, sent):
    assert snowdriver.named(name) == sent


def test_the_parts_of_a_name_keep_their_dots():
    assert snowdriver.parts('FAB."My.Schema"."a""b"') == ["FAB", "My.Schema", 'a"b'] and snowdriver.parts("FAB.S.P()") == ["FAB", "S", "P()"]


class Cursor:
    def __init__(self, grants, others="{}"):
        self.grants, self.others = grants, others

    def execute(self, sql):
        self.asked = sql.removeprefix("SHOW GRANTS TO ")
        self.description = [type("Column", (), {"name": n}) for n in ("privilege", "granted_on", "name")]
        return self

    def fetchone(self):
        return [self.others]

    def fetchall(self):
        return self.grants.get(self.asked, [])


@pytest.mark.parametrize("grants, others, could", [
    ({'ROLE "READER"': [["SELECT", "TABLE", "FAB.S.LOTS"], ["INSERT", "TABLE", "OTHER.S.T"]]}, "", False), ({'ROLE "PUBLIC"': [["INSERT", "TABLE", "FAB.S.LOTS"]]}, "", True),
    ({'ROLE "READER"': [["USAGE", "ROLE", "UP"]], 'ROLE "UP"': [["MANAGE GRANTS", "ACCOUNT", "ACME"]]}, "", True), ({}, json.dumps({"roles": "ACCOUNTADMIN", "value": "ALL"}), True)])
def test_whether_a_role_could_change_something(grants, others, could):
    assert snowdriver.writes(Cursor(grants, others), "QC", "READER", "FAB") is could


def test_database_roles_of_other_databases_are_not_asked_for():
    asked = []

    class Counting(Cursor):
        def execute(self, sql):
            asked.append(sql)
            return super().execute(sql)
    many = [["USAGE", "DATABASE_ROLE", f"SNOWFLAKE.R{i}"] for i in range(30)]
    assert snowdriver.writes(Counting({'ROLE "PUBLIC"': [*many, ["USAGE", "DATABASE_ROLE", "FAB.W"]]}), "QC", "READER", "FAB") is False
    assert [a for a in asked if "DATABASE ROLE" in a] == ['SHOW GRANTS TO DATABASE ROLE "FAB"."W"']
