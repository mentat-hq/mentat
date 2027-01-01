# The Chart Builder on mentat's page

Built, behind setting `chartBuilder` (off): places by click, key and dragging, filters, split. The pencil on a chart opens it.
Design and slice plan: the project's files, mentat-ui/chart-builder/ (README.md, filter/README.md).

Left, each from a fresh main:
- 5c One parameter of a long table. `chart_columns` says `tall`; until then such a file answers "needs one parameter".
- 6 Asking Qwen under the chart. 7 In and out (a chart from a file, the chip in the chat), then on. Before: a running task's question
  isn't seen behind the builder.

How it is built:
- `ui/src/app/building.ts` the state and its steps, `Builder.tsx` the screen, `src/mentat/page/chartbuild.css`. Every change is one `commit()`.
- `src/mentat/chartbuild.py` says which charts fit, their steps and the numbers.
- Filters: `filtering.ts` (`where` by column), `Filters.tsx` (cards, chips), `src/mentat/chartfilter.py` (counts, axes that stay, p times
  the choices of groups).
- Split (one chart per value): `chartsplit.py` (each p times all charts), `erg/together.py` (their questions go to one
  DuckDB), `ui/src/chart/split.ts` (the grid), `Many.tsx` (pages, one large).
- `carry.ts` the chip at the pointer. While one is carried, `trial` is what is looked at; `s` and `now` stay.
- `ui/src/chart/view.ts` and `Plot.tsx` draw for the tab and the builder alike.
- Only the builder writes the filters `within` (date ranges) and `last` (n days): HAND in erg/spec.py.
- Recipes: chart-builder, chart-builder-drag, -slow, -small, -filter, -dates, -split.

Traps:
- No pencil on charts that the places can't say (XBar/R, phases, typed limits): a change would lose them.
- A comparison's `per` belongs to its test. The step of the drawn trend goes beside the description (`step`).
- A chart that came without a date keeps its test when its course gets another step (`course` in the state).
- A split where a filter picked values has no test over all of them.
