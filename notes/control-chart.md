kind: new
where: chart
ready: no

Control charts tell in the terminal whether a process is steady
`mentat chart FILE '{"chart": "control", "x": "TIME", "y": "NUMBER"}'` works out the control limits.
- They come from the readings themselves and are kept apart from spec limits.
- mentat reads such charts from JMP scripts when it knows what the rows are sorted by.
