# The Chart Builder on mentat's page

Built, behind setting `chartBuilder` (off): places by click, key, dragging, filters, split, long tables, in and out.
Design: the project's files, mentat-ui/chart-builder/ (README.md, filter/README.md).

Left: on for everyone, in a pull request that waits for the person's yes. Dropped: asking Qwen under the chart.

How it is built:
- `ui/src/app/building.ts` the state and its steps, `Builder.tsx` the screen, `src/mentat/page/chartbuild.css`.
- `src/mentat/chartbuild.py` says which charts fit, their steps and the numbers.
- Filters: `filtering.ts` (`where` by column), `Filters.tsx` (cards, chips), `src/mentat/chartfilter.py` (counts, axes that stay, p times
  the choices of groups).
- Split (one chart per value): `chartsplit.py` (each p times all charts), `erg/together.py` (their questions go to one
  DuckDB), `ui/src/chart/split.ts` (grid), `Many.tsx` (pages).
- Long tables: `longtable.py`. Each parameter is listed like a column, the saved description keeps the file's own columns. Not
  there yet: two parameters against each other, a filter on the parameter.
- In: the button on a data file (`webfiles.CHARTED`), a chart without a kind. Out: `chart_made`, `chartchip.py` hangs it on a message as a
  note that no model reads (`early`: above the first one). /compact files it with the messages.
- `carry.ts` the chip at the pointer. While one is carried, `trial` is what is looked at; `s` and `now` stay.
- Only the builder writes the filters `within` (date ranges) and `last` (n days): HAND in erg/spec.py.
- Recipes: chart-builder*.

Traps:
- No pencil on charts that the places can't say (XBar/R, phases, typed limits).
- A comparison's `per` belongs to its test. The drawn trend's goes beside it (`step`).
- A chart that came without a date keeps its test when its course gets another step (`course` in the state).
- A split where a filter picked values has no test over all.
- `before` on a message is a run's own state, not free for notes.
