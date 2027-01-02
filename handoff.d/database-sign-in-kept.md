# Where a database sign-in is kept (Jan 2 2027)

`src/mentat/erg/keep.py`, for the lasting pass of Snowflake's page and the passwords of database users and key files.

- **A Linux desktop:** its password store, asked over D-Bus with `jeepney`. Before, it needed the program `secret-tool`, which a fresh Ubuntu lacks, so Snowflake's page came back after each end of mentat.
  What `secret-tool` kept is still found. Seen on an Ubuntu machine with a real sign-in: no page after an end of mentat and after a restart of the computer. KWallet and KeePassXC weren't tried.
- **WSL:** not yet. Next: Windows encrypts for its signed-in user, tried with a made-up secret on Jan 1 2027.
- **No store, as in WSL and on most servers:** known until mentat ends, and the run that showed the page says so in its notes.
