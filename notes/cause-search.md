kind: new
where: chart

Ask a data file why a measurement goes bad
`mentat chart FILE '{"chart": "why", "y": "hardness"}'` searches every step, tool and number of the file.
- Each batch is compared with those made around the same time, so a tool isn't blamed for a bad week.
- It says how sure it is, what it couldn't tell, and when everything gets worse on all tools.
- It shows what goes together, not what caused it.
