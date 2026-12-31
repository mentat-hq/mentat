# JMP scripts as mentat files

- `jslfile.py` makes the mentat file. `_settle` lets `analysis.check` refuse and takes the refused part out with all that hangs on it, so a new rule there needs nothing here.
- `Kinds` in it follows columns through the steps. A step that the reader learns to make has to be added there too.
- For whoever runs these files: an input with `empty` is NULL in the query (`{tool} IS NULL OR ...`), which `inputs.py` can't bind yet. Snowflake writes names without quotes in capitals,
  so `expect` should find a column whatever its capitals are. An input can't start after today, which some scripts want.
- For whoever computes formulas: `days(a, b)` has to give parts of a day, and `join` has to write the number 5 as `5`.
- Not converted: control charts, and `By` (one chart per group).
