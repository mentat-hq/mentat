# Charts on mentat's page

Merged: every kind of chart in a tab beside the chat (1719, 1723, 1727, 1735).

Next, for a fresh thread:
1. The Chart Builder (look approved, sources and its Motion section are in the project's files), then 1676, 1696 and dashboards.
2. Small: a trend without box plots has no switch for its single readings, since its axis fits the means only.

How it is built:
- `src/mentat/chartpage.py` works the numbers out when a tab opens. The answer keeps only the chart's description. A new kind goes into `DRAWS`.
- `src/mentat/erg/dots.py` picks the single readings: all up to 2,000, of more a part by chance and one from each square that has any.
- `ui/src/chart/` paints what `src/mentat/erg/plot.py` made and computes only places. `paint.ts` has trend and boxes, `control.ts` control
  charts, `plain.ts` the others. Bars, columns and lines carry their name in `data-name`, for marks that move in the builder.
- `glide.ts` draws: each painter gives it a list of marks with names, and a mark with the same name on the next chart moves there, the rest
  fades. So a name says what the mark stands for (`box:dryer:D1`), never its place in a list. Over 1,500 changes, dots only fade, all at once.
- `note.ts` writes the line over the plot, `chartpage._inside` chooses its words. It always takes 26 px. A painter draws into the part of
  the picture that its sheet names (x, y, w, h), so several charts can share one; only their marks' names would still need a prefix.
- Recipes: chart-note, chart-glide (motion), chart-tab, chart-states, chart-control, control-states, chart-kinds, chart-kinds-states. Each compares every painted number with the message.

Traps:
- plot.py rounds the points and not the ends of an axis, so a point on the end can lie a hair beyond it. Compare with some slack.
- In a recipe a `wait` has to follow each `host` message or `postMessage`.
- Bars along a time or a number are a line from the 21st on, as in the terminal.
