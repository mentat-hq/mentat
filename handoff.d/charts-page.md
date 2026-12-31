# Charts on mentat's page

Merged: trend and box plots in a tab beside the chat (1719, 1723). With this pull request also control charts: single readings, XBar/R and XBar/S.

Next, for a fresh thread, in the order Fable set (the look of all of it is approved):
1. Raw dots behind the trend with a switch, then histogram, bars and scatter plot. Closes 1519.
2. The Chart Builder, then 1676, 1696 and dashboards.

How it is built:
- `src/mentat/chartpage.py` works the numbers out when a tab opens. The answer keeps only the chart's description. A new kind goes into `DRAWS`.
- `ui/src/chart/` paints what `src/mentat/erg/plot.py` made and computes only places. `paint.ts` has trend and boxes, `control.ts` control charts.
- Recipes: chart-tab, chart-states, chart-control, control-states. Each compares every painted number with the message.

Traps:
- plot.py rounds the points and not the ends of an axis, so a point on the end can lie a hair beyond it. Compare with some slack.
- In a recipe a `wait` has to follow each `host` message or `postMessage`.
- Phases of control charts: their limits show as steps once plot.py sends them. Their names and the lines between them aren't drawn on the page yet.
