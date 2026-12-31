# Reading JMP scripts

- `src/mentat/erg/jsl.py` is the grammar, `jslbase.py` follows variables, texts, windows and queries, `jslread.py` is the way in: `read(text)`. What comes out: `Found` in `jslbase.py`, and docs/jmp-files.md.
- A command `X( ... )` is the method `_call_x`, a message to a table `_table_x`. A method raises `No("why")` for what it can't read, and then the statement is listed and undone. Change `found` only through `put`, `add`, `hang` and `leave`, or the undoing misses it.
- `jslsteps.py` reads files, columns, formulas and table steps, `jslcharts.py` charts. A new command goes into the file of its kind. `stored(text, file)` reads a script kept in a `.jmp`.
- What isn't read may have changed something: `skip` forgets variables, `_spoil` marks tables and columns, `lost` means the open table is unknown. A new message that leaves rows and values alone goes into `HARMLESS`.
- An option that a table step doesn't know is refused by `_known`. A new harmless one goes into `OUTPUT` or that step's own list.
- `Tab.excluded`: `leave_out` drops rows that JMP keeps in the table, so only charts and a summary may follow (`whole`).
- `_runs`: when a statement names one of the script's own functions or expressions (`own`), its body goes through `_forget` again. `MOST_WORK` ends a script that does that in circles.
- `waiting`: buttons of a layout in a variable. The first `New Window` that shows them runs them, and what is left at the end is listed.
- `Set Name` on a table that something hangs on goes on with a new table (`away`), so an older join or subset keeps the old name. `gone` holds names that no longer count.
- A table handed to a function of the script's own counts as unknown afterwards, even if the function only draws.
- Not looked at: options of `Open` that aren't read are passed over without a word. A `.jmp` can come with rows already excluded (`jmp.py` notes marked rows): ask once per table before a converted file runs on one.
- A user name in a connection goes to `sign_in`, never into the sources.
- Not read: control charts, Split, formulas with words in them, a chart's own filter. JMP itself was never run.
- Public scripts without a license are for local tests only: nothing of them goes into the repo.
