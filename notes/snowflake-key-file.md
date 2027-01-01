kind: better
where: chart

A Snowflake key file that doesn't open says why
In your terminal `mentat run` takes a key file with --key-file, or if you type k when it asks to sign in. No page opens then.
- It now tells a wrong password of the key file from a file that holds no private key.
- If other users of the computer could change the file, it says which command helps.
