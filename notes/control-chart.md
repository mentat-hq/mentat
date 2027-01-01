kind: new
where: chart

Control charts tell in the terminal whether a process is steady
`mentat chart FILE '{"chart": "control", "x": "TIME", "y": "NUMBER"}'` works out the control limits.
- For subgroups add `"within": "range"` (XBar and R) or `"sd"` (XBar and S).
- They come from the readings themselves and are kept apart from spec limits.
- mentat reads such charts from JMP scripts too.
