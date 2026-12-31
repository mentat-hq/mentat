kind: new
where: run-file

Run a saved analysis on Snowflake from your terminal
`mentat run FILE.mentat` fetches the rows once and draws the file's charts.
- It only reads, and shows how many rows have come.
- The rows stay on your computer in one file, so changing a chart doesn't ask Snowflake again.
- Which user signs in is asked once for each database. No password is saved.
