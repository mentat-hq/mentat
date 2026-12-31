# Reading JMP scripts

- `src/mentat/erg/jsl.py` is the grammar, `jslbase.py` follows variables, texts, windows and queries, `jslread.py` is the way in: `read(text)`. What comes out: `Found` in `jslbase.py`, and docs/jmp-files.md.
- A command `X( ... )` is the method `_call_x`, a message to a table `_table_x`. A method raises `No("why")` for what it can't read, and then the statement is listed and undone. Change `found` only through `put`, `add`, `hang` and `leave`, or the undoing misses it.
- `jslsteps.py` reads files, columns, formulas and table steps, `jslcharts.py` charts. A new command goes into the file of its kind. `stored(text, file)` reads a script kept in a `.jmp`.
- What isn't read may have changed something: `skip` forgets variables, `_spoil` marks tables and columns, `lost` means the open table is unknown. A new message that leaves rows and values alone goes into `HARMLESS`.
- A user name in a connection goes to `sign_in`, never into the sources.
- Not read: control charts, Split, formulas with words in them, a chart's own filter. JMP itself was never run.
- Next: the result goes into a mentat file.
- Public scripts without a license are for local tests only: nothing of them goes into the repo.
