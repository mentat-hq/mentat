# Snowflake with a key pair, as a service user

Tried on the real trial account on Dec 31 2026 with `mentat run` in a terminal. No code was missing, only the messages for a key file that doesn't open were unclear.

- **The user** is `TYPE = SERVICE`, without a password. Its one role has USAGE and SELECT, and mentat said nothing about it being able to change data.
- **Key files that work:** without a password, and with one, as PKCS#8 and as the older `BEGIN RSA PRIVATE KEY`. mentat asks for the password at each run and keeps it nowhere.
- **Without a terminal,** as in a scheduled job, a key without a password works. One with a password needs the variable below, and a sentence says so.
- **A wrong key** or user: "refuses this key for ...". Nothing is remembered then.
- **A key file that others can write to** (664, the usual rights of a new file on Ubuntu) isn't taken by Snowflake's driver. mentat names the `chmod` that helps.
- **Joined with SQL Server 2022** in Docker, 15,942 wafers and 763 runs, lots written in different ways: counts, sums, spreads and medians of every group are those of
  SQL Server's own join of the same rows, and so are the 1,450 rows without a partner.

A scheduled job gives the password of a key file in `PRIVATE_KEY_PASSPHRASE`, or `SNOWSQL_PRIVATE_KEY_PASSPHRASE` (the names of Snowflake's `snow` and SnowSQL). The desktop's password
store was left out: a job often runs where none is open.
