# Reading JMP scripts

- `src/mentat/erg/jsl.py` is the grammar, `jslbase.py` follows variables, texts, windows and queries, `jslread.py` is the way in: `read(text)`. What comes out: `Found` in `jslbase.py`, and docs/jmp-files.md.
- A command `X( ... )` is the method `_call_x`, a message to a table `_table_x`. A method raises `No("why")` for what it can't read, and then the statement is listed and undone. Change `found` only through `put`, `add`, `hang` and `leave`, or the undoing misses it.
- `jslsteps.py` reads files, columns, formulas and table steps, `jslcharts.py` charts. A new command goes into the file of its kind. `stored(text, file)` reads a script kept in a `.jmp`.
- What isn't read may have changed something: `skip` forgets variables, `_spoil` marks tables and columns, `lost` means the open table is unknown. A new message that leaves rows and values alone goes into `HARMLESS`.
- An option that a table step doesn't know is refused by `_known`. A new harmless one goes into `OUTPUT` or that step's own list.
- `Tab.excluded`: `leave_out` drops rows that JMP keeps in the table, so only charts and a summary may follow (`whole`).
- A table handed to a function of the script's own counts as unknown afterwards, even if the function only draws.
- Not looked at: options of `Open` that aren't read are passed over without a word. A `.jmp` can come with rows already excluded (`jmp.py` notes marked rows): ask once per table before a converted file runs on one.
- A user name in a connection goes to `sign_in`, never into the sources.
- Not read: control charts, Split, formulas with words in them, a chart's own filter. JMP itself was never run.
- `jslfile.py` makes the mentat file. `_settle` lets `analysis.check` refuse and takes the refused part out with all that hangs on it, so a new rule there needs nothing here.
- `Kinds` in it follows columns through the steps. A step that the reader learns to make has to be added there too.
- For whoever runs these files: an input with `empty` is NULL in the query (`{tool} IS NULL OR ...`), which `inputs.py` can't bind yet. Snowflake writes names without quotes in capitals,
  so `expect` should find a column whatever its capitals are. An input can't start after today, which some scripts want.
- For whoever computes formulas: `days(a, b)` has to give parts of a day, and `join` has to write the number 5 as `5`.
- Not converted: control charts, and `By` (one chart per group).
- Public scripts without a license are for local tests only: nothing of them goes into the repo.
