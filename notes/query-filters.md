kind: new
where: run-file

Filter a saved analysis by any column before it runs
In a terminal, `mentat run FILE.mentat --only "lot=L0001,L0002" "made>=today-30d"` reads only those rows.
- Any column of the query works, and your database does the filtering, so only those rows travel.
- Capital letters count the way your database counts them.
