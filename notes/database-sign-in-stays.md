kind: fixed

A database sign-in stays after mentat ends, also on a fresh Ubuntu
mentat now uses your desktop's password store itself. Before, that needed the program `secret-tool`.
- This is for the sign-in to Snowflake in the browser, and for the passwords of database users and key files.
- WSL and most servers have no password store. After you sign in to Snowflake there, mentat says that it will ask again.
