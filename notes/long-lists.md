kind: better
where: window
spot: analysis

Lists of 100,000 lots or wafers
A list in a saved analysis took 2,000 values at most. Now it takes 100,000, on Snowflake and SQL Server, and so do filters on a text column.
- Paste the column from a sheet into the box, as before. In the terminal: `mentat run FILE --with lots=@lots.txt`.
- On a SQL Server mentat puts a long list into a temporary table that only this connection sees. Your data isn't changed, and the table is gone when the query ends.
