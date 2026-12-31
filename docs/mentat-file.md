# The mentat file

One analysis is one JSON file, `NAME.mentat`: where the data comes from, what it asks, the steps, the charts and their pages. **mentat can check,
change, write and run such a file from its own code**, but nothing in the chat or the page shows it yet, and it can't read databases for one yet.

- **It never holds** data rows, a password, who signs in, or code. What mentat doesn't know is refused, never skipped.
- **It is checked without its data.** Each name is followed to what it stands for, with its kind and time zone: no mean of a text, no days between a time
  with a zone and one without. A refusal names the place and the reason in a sentence.
- **The code:** `src/mentat/erg/analysis.py` reads, checks, writes and hashes, `formula.py` parses formulas, `change.py` changes one part, `run.py` runs a file and
  `steps.py` turns its steps and formulas into SQL for DuckDB. Examples are in `tests/fixtures/analysis/`.

## The parts

| Part | Holds |
|---|---|
| `mentat`, `id`, `version`, `name`, `menu` | format number (1), ten random letters and digits that stay, count of saves, name, the menu it stands under |
| `came_from` | the script it was made from: `file`, `sha256` of its cleaned text, and `script` for one inside a table |
| `zone` | the zone that times are shown in. Needed once a column has a zone |
| `inputs` | `name`, `ask`, `type` (date, number, text, choice with `choices`), `start`. A date can start at `today-30d` (d, w, m, y). `empty` names the choice that means all |
| `tables`, by name | `from` a file, a database with `sql` (a list of lines), or another table. `expect`: every column that is used later, with `kind` (number, time, category), `column` if the source names it differently, `unit`, `min`, `max`, `zone`. `steps`. `labels` for charts |
| `links` | which columns name the same thing in several tables, and what to `ignore`: case, spaces, zeros (in front) |
| `limits` | per table and column: `low`, `high`, `target` |
| `filters` | `table`, `column`, `as`: pick, search, range or dates |
| `charts`, by name | `title`, `table`, `chart` as in `src/mentat/erg/spec.py` |
| `pages` | `title` and `rows` of chart names. At most six pages of six charts |
| `left_out`, `open` | what the script did and this file doesn't. Unanswered questions, which stop a run |

A database is written like `sqlserver/fab-sql01/fab`: the one name that `address.py` gives it, for sqlserver, snowflake and postgres.
Now that mentat runs these files, every new part, step or field raises the format number, so that an older mentat says that it needs an update.

Names have small letters, digits and `_`. What people read is a title or a label.

## Steps

Each has an `id` and its verb in `step`. They run in their order.

| Step | Takes |
|---|---|
| `keep`, `leave_out` | `where`, a list of `[column, op, value]` that all have to hold. `leave_out` also needs `why` |
| `add` | `column`, `as` (a formula) |
| `group` | `by`, `columns`: `{"new": ["mean", "old"]}` or `["count"]`. count, sum, mean, median, min, max, sd (divided by n - 1). An empty `by` gives one row for all |
| `running` | `column`, `how` (sum, mean, range), `of`, `along`, `within`, `over` (rows) |
| `last` | `n`, `of`, `by`: the last n lots, wafers or weeks |
| `join` | `with`, `link`, `take`, `unmatched` (keep, drop). With an empty `take` and drop it only keeps the rows that have a partner |
| `append` | `with`, a table with the same columns |
| `stack` | `columns`, `name`, `value`: several columns become two. Empty cells keep their rows |
| `split` | `column`, `value`, `columns` (`{"new": "value"}`), `stat`: the opposite |

## Inputs and formulas

- `{name}` puts an input into a query, formula, condition or title. In a query it is a bound value, so it never stands in quotes, brackets or a comment.
  In a condition it stands alone. `{now}` in a query is the start of the run.
- A formula has `[columns]`, `{inputs}`, `'texts'`, numbers, `+ - * /`, `= != < <= > >=`, `and or not`, and the functions `abs`, `round`, `ln`, `sqrt`,
  `if(test, a, b)`, `is_empty`, `part(text, start, length)`, `join(a, b)`, `days(later, earlier)` and `match(x, a, b, ..., else)`.
- Texts are equal only with the same capitals, and have no order: `<` is for numbers and times. `round` takes a half away from zero. `days` gives parts of a day too.
- A comparison as a column holds 1 or 0.
- **Empty values**, as in JMP: a sum with one is empty, a comparison of numbers or times with one is empty, and `if` and `match` then take their last value. An empty text is
  equal to `''` only, and `join` passes over it. What can't be worked out (a division by 0, `ln` of 0) is empty.
- A day that an input fills in covers all of that day, on the file's own clock: `[made] <= {to}` holds until midnight.
- Numbers in a formula have about 15 digits, so a longer serial number is compared with `keep` or read as a category. `part` counts from 1, and from the end below 0.

## Changes

A change names one part by its path. Several go in one list, which is checked at its end: all of it holds, or nothing changes.

```json
[{"do": "set", "at": "charts/yield/chart/group", "to": "tool"},
 {"do": "set", "at": "tables/lots/steps/bad", "to": {"step": "keep", "where": [["nm", "<", 900]]}, "after": "join"},
 {"do": "rename", "at": "tables/lots/columns/nm", "to": "thickness"},
 {"do": "move", "at": "pages/tools", "after": null},
 {"do": "remove", "at": "charts/old"}]
```

- **set** adds or replaces. `after` places a new input, step, filter or page (`null` is first), `page` a new chart.
- **rename** is for tables, inputs and columns that a step made, and follows the name everywhere.
- Renames that belong together, such as a column on both sides of an `append`, stand one after the other in a list.
- **remove** is refused with the list of what still uses the part. `"users": true` removes those too, and that is a person's choice.
  A table's limits and its place in links go with it, and so does a chart's place on a page.
- `id`, `version` and `came_from` can't be changed this way.

## A run

`run.Run(folder).go(f, given)` runs a file on the data files beside it (CSV, Parquet, .jmp) and gives its tables and charts, or for each one a sentence that says why not.

- **`expect` first:** a missing column, another kind or unit, a value beyond `min` or `max`, or times with a zone where the file names none stop that table. Whole numbers
  pass as a category. Times with a zone are kept as moments and shown on the clock of `zone`.
- **Rows never double or vanish in silence:** a key that stands twice on the joined side stops the join, `running` stops where its order has ties, and `said` tells what each
  step left out or found no partner for.
- **One failure stays small:** the tables and charts that don't need the failed table still come out.
- **Only what changed is worked out again.** Tables lie beside the copies of data files (`data.once`), the newest 8 versions of each, so an undo costs nothing.
  `charts=` draws only some, such as one page's, with the tables that they need.
- **An input that means all** leaves its condition out. A formula can't use it then, and says so.
- **Not there yet:** databases (one more function in `run.SOURCES`, with a read-only checker of its own), `filters`, and `labels` on charts. `limits` are told under a chart, not drawn.

## Two hashes

- **`meaning`** is what trust in a file hangs on. The file's name, titles, labels, pages and the order of filters aren't in it. The names of
  tables and columns are. Trust itself is kept on the
  computer, never in the file.
- **`table_hashes`** has one per table: its own part, what it is made from, the inputs it uses, its links and the zone. While it stays the same, the table
  needn't be read or worked out again.
