kind: new
where: chart

Run a saved analysis on Snowflake or SQL Server from your terminal
`mentat run FILE.mentat` fetches the rows once and draws the file's charts.
- It only reads, and shows how many rows have come.
- The rows stay on your computer in one file, so changing a chart doesn't ask the database again.
- In WSL it reads SQL Server with your Windows sign-in, after you say yes to the server once.
