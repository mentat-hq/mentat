kind: know

mentat asks only the Snowflake databases that you signed in to
A command that mentat runs uses a Snowflake database only after you signed in there yourself, in a terminal outside mentat.
- Sign in with `mentat run FILE.mentat`. Only you can choose another user, role or key file.
- mentat's own terminal counts as mentat, so run the file in your own terminal.
- A query that names another database, as in DB.SCHEMA.TABLE, runs there too, unless you signed in to both the same way.
