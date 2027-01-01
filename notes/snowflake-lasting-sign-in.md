kind: new
where: chart

A sign-in to Snowflake in the browser now lasts, usually for 90 days
`mentat run` no longer asks for your Snowflake user name. It reads from Snowflake who signed in and stays with that person.
- Your company can set another time.
- It is kept in your desktop's password store, so scheduled jobs can use it while you are logged in. WSL, cron and most servers have no store, so there it ends with mentat.
- If you give your email address with `--user`, that works too.
