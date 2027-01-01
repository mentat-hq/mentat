kind: new
where: chart

Sign in to Snowflake in the browser once, and scheduled jobs keep working
`mentat run` no longer asks for your Snowflake user name. It reads from Snowflake who signed in and stays with that person.
- The sign-in usually lasts 90 days, unless your company set it otherwise.
- It is kept in your desktop's password store. WSL and most servers have none, so there it ends with mentat.
- If you give your email address with `--user`, that works too.
