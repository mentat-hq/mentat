# Where a database sign-in is kept (Jan 2 2027)

`src/mentat/erg/keep.py`, for the lasting pass of Snowflake's page and the passwords of database users and key files.

- **A Linux desktop:** its password store, asked over D-Bus with `jeepney`. Before, it needed the program `secret-tool`, which a fresh Ubuntu lacks, so Snowflake's page came back after each end of mentat.
  What `secret-tool` kept is still found. Seen on an Ubuntu machine with a real sign-in: no page after an end of mentat and after a restart of the computer. KWallet and KeePassXC weren't tried.
- **WSL:** Windows encrypts for its signed-in user (`ConvertFrom-SecureString` in powershell.exe), and mentat keeps the encrypted text in `~/.local/share/mentat/kept/`. Seen on Windows 11 with a real sign-in
  (Jan 2 2027): no page after a restart of Windows. 2 to 5 s a call. A command in the sandbox reached neither powershell.exe nor the file. The file is synced, since a restart right after emptied it.
  A company's domain controllers hold a spare key. The short pass of 10 minutes isn't encrypted, because each call takes seconds.
  Where a company has PowerShell log its modules or write transcripts, the secret would be in there, so mentat doesn't ask and the sign-in ends with it.
- **Neither:** known until mentat ends, and the run that showed the page says so in its notes.
