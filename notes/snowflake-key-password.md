kind: new
where: chart

Scheduled jobs can use a Snowflake key file that has a password
Without a terminal, `mentat run` takes the password from the variable PRIVATE_KEY_PASSPHRASE.
- Snowflake's own command line tool reads the same variable, and SnowSQL's name for it works too.
- mentat keeps it nowhere. Let your scheduler fill it in, and don't write it into the command.
