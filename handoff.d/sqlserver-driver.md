# SQL Server through Microsoft's Rust driver

- **What:** as a database user, `sqlserver.py` reads through mssql-python and mssql-python-rs (the Rust part, not ODBC), fetched on first use by
  `drivers.py`. python-tds is gone. The Windows sign-in (`winsql.py`) is as it was. 1 million rows of 13 columns: 43 s before, 2 s now, same data.
- **Deciding test, by Jan 15 2027:** it also has to load on ARM (job `driver-on-arm` in sqlserver.yml) and read a named instance, whose port comes from
  SQL Server Browser (`sqltls._port`, so far tried only on a stand-in). If either fails and can't be fixed by then, this change is reverted.
- **Known:** the driver gives 18456 for a wrong name, a wrong password and a database the user may not open, so the message names all three. It needs the
  system's OpenSSL 3 (1.1 on older Linux). Debian's slim image has none, and the message says what to add.
  So a right password whose database can't be opened counts as refused too, and `runfile.py` forgets the kept one.
  Half a character in a text becomes U+FFFD without a word, as with the Windows reader (python-tds stopped there).
- **Next, after PR 1740:** keep the password in that case (`runfile.py`), move `snowflake.py` onto `drivers.py`, show "Getting SQL Server's driver" in `mentat run` (`fetched.py`), and correct the 23 s in
  docs/mentat-file.md.
