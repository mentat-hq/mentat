# The Chart Builder on mentat's page

Built, behind setting `chartBuilder` (off): the builder by click, key and dragging, and filters. The pencil on a chart opens it.
Design and slice plan: the project's files, mentat-ui/chart-builder/ (README.md, filter/README.md).

Left, in this order, each from a fresh main:
- 5a Filters, second part: several date ranges (Ctrl+click on bars) and "last n days"; `where` can't say either yet.
- 5b One chart per value (split): a fourth entry in `PLACES`, and marks need a prefix per small chart (glide.ts names).
- 5c One parameter of a long table. `chart_columns` says `tall`; until then such a file answers "needs one parameter".
- 6 Asking Qwen under the chart. 7 In and out (a chart from a file, the chip in the chat), then on. Before that: a running task's question
  isn't seen behind the builder.

How it is built:
- `ui/src/app/building.ts` the state and its steps, `Builder.tsx` the screen, `src/mentat/page/chartbuild.css`. Every change is one `commit()`.
- `src/mentat/chartbuild.py` says which charts fit, their steps and the numbers.
- Filters: `filtering.ts` (`where` by column), `Filters.tsx` (cards, chips), `src/mentat/chartfilter.py` (counts, axes that stay, p times
  the choices of groups). A chart made by hand says `made`; an answer's chart keeps its own sentence and p.
- `carry.ts` the chip at the pointer. While one is carried, `trial` is what is looked at; `s` and `now` stay.
- `ui/src/chart/view.ts` and `Plot.tsx` draw for the tab and the builder alike.
- Recipes: chart-builder, chart-builder-drag, -slow, -small, -filter.

Traps:
- No pencil on charts that the places can't say, such as XBar/R, phases or typed limits: a change would lose them.
- A comparison's `per` belongs to its test. The step of the drawn trend goes beside the description (`step`).
- A chart that came without a date keeps its test when its course gets another step (`course` in the state).
- A look that is left goes on counting until the next question.
