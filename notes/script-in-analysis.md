kind: new
where: run-file

A saved analysis can run your Python script
Name the script, the files it reads and the table it writes in the .mentat file. mentat draws the charts from that table.
- It asks before a script runs, once for each version of it, when you start `mentat run` in a terminal.
- The script runs in Sietch: it sees only the files you list and has no network.
- After that it runs again only when the script or its data changed.
