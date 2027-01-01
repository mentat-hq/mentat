# Data files as a table, tiny histograms, summary table

Design, pictures and measurements: the project's files, mentat-ui/data-table/ (README.md). The person approved all of it on Jan 1 2027.

Order, one pull request each: 1. the table. 2. histograms over the columns. 3. `summary` as a kind of chart in Erg (spec.PAGE is read
by Qwen, so a score before and after). 4. it in the chart tab. 5. it in the Chart Builder, with lists of columns. 6. sorting, filters,
finding a column. Before 6 the person wants to see a picture of the filter that a column's header opens (the Chart Builder's own card).

How it is built:
- `src/mentat/tablepage.py` answers `table_open` (columns) and `table_rows` (a part, as text). `erg/duck.py` `Kept` is the one DuckDB that
  stays open on the file: each start reads the file's index again, 1 s at 15 million rows x 5,000 columns.
- `ui/src/app/DataTable.tsx` draws it, `tabling.ts` works it out, `src/mentat/page/table.css`. `Files.tsx` chooses table or text (`texts`).
- `src/mentat/tablebars.py` counts the small bars over the columns, by a second kept DuckDB, so that rows never wait for them (12 columns of
  15 million rows: 1.7 s in a 4-core container, 500 rows 0.01 to 0.09 s). `barred` in tabling.ts draws them.
- Recipes: data-table, data-table-long (played answers: 15 million rows, 5,000 columns).

Traps:
- Names of columns never go to the kept DuckDB's stdin, where a line in a name could run a command: only to its views, as arguments.
- A browser box can't be higher than about 16 to 33 million px, so a table over 320,000 rows is higher than its box (`MOST`, `drawnTop`).
- A file's stamp goes to the page as text: its nanoseconds are more than a JavaScript number holds.
- `Popen(preexec_fn=_dies_with_mentat)` ends with the thread that started it, so the kept one ends with its stdin instead.
