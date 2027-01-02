kind: fixed

A database sign-in stays after mentat ends, also on a fresh Ubuntu and in WSL
mentat now uses your desktop's password store itself. Before, that needed the program `secret-tool`.
- This is for the sign-in to Snowflake in the browser, and for the passwords of database users and key files.
- In WSL, Windows encrypts it for your Windows user, and mentat keeps only the encrypted text.
- Most servers have neither, and some company PCs log PowerShell. After you sign in to Snowflake there, mentat says that it will ask again.
