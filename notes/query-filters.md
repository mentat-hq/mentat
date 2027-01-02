kind: new
where: run-file

Filter a saved analysis by any column before it runs
The page shows the query, you tick values or paste a list, and only those rows are fetched. In a terminal: `mentat run FILE.mentat --only "lot=L0001,L0002" "made>=today-30d"`.
- Any column of the query works, and your database does the filtering.
- Capital letters count the way your database counts them.
