# The mentat file

One analysis is one JSON file, `NAME.mentat`: where the data comes from, what it asks, the steps, the charts and their pages. **mentat can check,
change and write such a file from its own code, and `mentat run FILE.mentat` runs it in the terminal** on data files, on Snowflake or on SQL Server. `mentat run` alone, or with a folder, lists the
analyses there, each under the title of the menu that it comes from. `mentat convert MENU.jsl` makes such files from a JMP script (jmp-files.md). mentat's page opens and runs them too (below).

- **It never holds** data rows, a password, who signs in, or code. What mentat doesn't know is refused, never skipped.
- **It is checked without its data.** Each name is followed to what it stands for, with its kind and time zone: no mean of a text, no days between a time
  with a zone and one without. A refusal names the place and the reason in a sentence.
- **The code:** `src/mentat/erg/analysis.py` reads, checks, writes and hashes, `formula.py` parses formulas, `change.py` changes one part, `run.py` runs a file,
  `fetched.py` gets the rows of a database, `record.py` keeps what a run left, `runfile.py` and `convertfile.py` are the commands and
  `steps.py` turns its steps and formulas into SQL for DuckDB. Examples are in `tests/fixtures/analysis/`.

## The parts

| Part | Holds |
|---|---|
| `mentat`, `id`, `version`, `name`, `menu` | format number (1, 2 once it has had a `control` chart, 3 with `exp`, `power`, `find` or the count of a column, 4 with a `list` input, 5 with typed control limits or phases, 6 with `start` or `later`, 7 with a script, 8 with a `fit`, 10 with a script that gets `tables`, 11 with a `heatmap` chart), ten random letters and digits that stay, count of saves, name, the menu it stands under |
| `came_from` | the script it was made from: `file`, `sha256` of its cleaned text, and `script` for one inside a table |
| `zone` | the zone that times are shown in. Needed once a column has a zone |
| `inputs` | `name`, `ask`, `type` (date, number, text, choice with `choices`, list), `start`. A date can start at `today-30d` (d, w, m, y). `empty` names the choice that means all |
| `tables`, by name | `from` a file, a database with `sql` (a list of lines), a Python script (below), or another table. `expect`: every column that is used later, with `kind` (number, time, category), `column` if the source names it differently, `unit`, `min`, `max`, `zone`. `steps`. `labels` for charts |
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
| `group` | `by`, `columns`: `{"new": ["mean", "old"]}` or `["count"]`, all rows. count (rows that hold a value), sum, mean, median, min, max, sd (divided by n - 1). An empty `by` gives one row for all |
| `running` | `column`, `how` (sum, mean, range), `of`, `along`, `within`, `over` (rows) |
| `last` | `n`, `of`, `by`: the last n lots, wafers or weeks |
| `join` | `with`, `link`, `take`, `unmatched` (keep, drop). With an empty `take` and drop it only keeps the rows that have a partner |
| `append` | `with`, a table with the same columns |
| `stack` | `columns`, `name`, `value`: several columns become two. Empty cells keep their rows |
| `split` | `column`, `value`, `columns` (`{"new": "value"}`), `stat`: the opposite. Its count is of rows |

## A table that a Python script makes

```json
"from": {"script": "rms.py", "reads": ["lots.csv", "logs"], "writes": "rms.csv"}
```

The script lies beside the mentat file, as `.py` or as a notebook (`.ipynb`, whose cells run in their order without `%` and `!` lines). `reads` are files or folders beside it, no links, all that the script
can see. `writes` is a CSV, TSV or Parquet file that it writes into its own folder. Several tables can name the same script with the same `reads` and `tables`: it runs once for all of them (`src/mentat/erg/script.py`).

- **Rows from a database or another table:** `"tables": ["runs"]` names other tables of the same file. mentat reads and prepares them itself and lays them beside the script as `runs.parquet`, for `pd.read_parquet("runs.parquet")`.
  The script never gets a sign-in or a network. Times with a zone come in UTC, and days as Python dates.
- **Your yes, once for each text of it.** `mentat run` asks in a terminal, the window on Run with the script one click away. Both name the script and what it reads. A changed script or other `reads` or `tables` ask again. The same text with the same ones doesn't, in another folder either. A command that mentat runs can't say yes.
- **It runs only in Sietch,** without a network. What it writes is thrown away except for `writes`, so your project stays as it is. At most an hour, 5 GB of files and three quarters of the memory for each of its programs. It is stopped when the computer's memory or disk is nearly full.
- **It runs again only when something changed:** its text, what it reads or the packages, or with `--again` and the window's Run. Numbers of an older text are never shown as those of the new one, and `--last` says when the script changed since.
- **Packages** are a set of mentat's own, fetched the first time (300 MB, `scripts.lock`): pandas, numpy, scipy, pyarrow, scikit-learn, statsmodels, xgboost, matplotlib, seaborn, plotly, openpyxl. Others, and modules of your own beside the script, don't work yet.
- **Random numbers** of `random` and `numpy.random` start from 0, so that the same data gives the same chart. A generator without a seed, such as `default_rng()`, still differs each time, and so do programs that the script starts, as with `n_jobs=2`.
- Pictures that it draws and what it prints go nowhere.

## Inputs and formulas

- `{name}` puts an input into a query, formula, condition or title. In a query it is a bound value, so it never stands in quotes, brackets or a comment.
  In a condition it stands alone. A `list` holds several texts, typed with commas, semicolons, tabs or new lines between them. It stands only in a query, as `IN ({lots})`, or in a title. It takes up to 100,000. In a terminal a file with one a line goes in with `--with lots=@lots.txt`, and so does a filter with `--only "lot=@lots.txt"`. A run says which values gave no rows, where the query compares a text column of its result with the list. `{now}` in a query is the start of the run (not filled in yet: a run refuses it).
- A formula has `[columns]`, `{inputs}`, `'texts'`, numbers, `+ - * /`, `= != < <= > >=`, `and or not`, and the functions `abs`, `round`, `ln`, `exp`, `power(x, 4)`, `sqrt`,
  `if(test, a, b)`, `is_empty`, `part(text, start, length)`, `word(text, n, '-')`, `find(text, 'y')` (where it begins, 0 if it isn't there), `join(a, b)`, `upper`, `lower`, `trim`, `length`,
  `number(text)` (empty if it isn't one), `year`, `month`, `day` and `hour` of a time on the file's own clock, `days(later, earlier)`, `start(time, 'week')`, `later(time, 2, 'day')` and `match(x, a, b, ..., else)`.
- Texts are equal only with the same capitals, and have no order: `<` is for numbers and times. `round` takes a half away from zero. `days` gives parts of a day too.
- `start` gives the first moment of the second, minute, hour, day, week, month, quarter or year that a time lies in, on the file's own clock. `'week'` begins on Monday, as in the charts,
  and `'sunday'` gives a week that begins on Sunday, as in JMP. `later` moves a time by so many of them, back with a number below 0. Hours count as they pass, days and longer
  keep the time of day, and a month that is too short gives its last day. Of months, quarters and years it takes whole ones only, and of days and weeks too where the day comes from an input.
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
- **A `control` chart** (`control.py`) takes `x`, a time or number that puts the points in order, `y`, and if needed `group` and `per`. Its limits are the mean and 3 spreads, worked out from
  how far neighbouring points are apart, as in NIST's handbook, 6.3.2.2. Readings with the same `x` count as one point, their mean. The file's `limits` are spec limits: they
  don't enter it and are told apart from it. With `within` (`range` or `sd`, `subgroups.py`) all readings with the same `x` or `per` are a subgroup: XBar with R or S, 6.3.2.1. `x` may be
  a category then, such as a lot. Subgroups of different sizes have limits of their own.
  `fixed` holds control limits that someone set earlier, `{"low": 45, "center": 50, "high": 55}`, and with `within` also those of the ranges or standard deviations under `"within"`.
  They count for every group and size and however few the points are; the answer still says what the readings would give.
  `phase` names a column whose values each have control limits of their own, such as before and after a repair; no gap between two phases counts. They follow each other by their first `x`, and a value that comes back later is a phase of its own (not if `x` is a category).
  `fixed` is a list then, `[{"phase": "before", "low": 45, "high": 55}]`, and a phase that isn't in it gets its limits from the readings. Qwen can ask for this chart in the chat, but isn't told of `fixed` and `phase`.
- **Not there yet:** postgres (`fetched.py`), `filters`, and `labels` on charts. `limits` are told under a chart, not drawn.

## The record of a run

Each `mentat run` leaves one JSON file, `~/.local/share/mentat/runs/<id>/<run>.json` (`record.py`), also one that failed or was stopped, but not a command that couldn't start one, as with a wrong input. `mentat run FILE --last` shows the newest again without
running anything, and says when the last good one was.

- **It holds** when it ran, the file's `meaning`, mentat's version, the inputs as given (`asked`) and as used (`inputs`), what each table said, what went wrong, and for each chart its description, its text and sentences, with its numbers
  beside them as `values` and `test`, at most 2,000 groups or points (`of` says how many there were). Never a password or token, and no rows but a chart's own small result.
- **For each database** who signed in and how: `page`, `company page`, `key file`, `Windows` or `database user`. A sign-in on a page has `since`, when it was last done there
  (kept in `signins.json` beside `databases.json`). `connected` says that this run signed in and didn't only use rows from before.
- **States:** `good`, `partly`, `failed`, `waits for sign-in` (signing in, a password or a yes to the server is missing, also if some charts came out) and `skipped`, for a schedule.
- **It is written once and never changed.** What is added about a run later lies beside it under the run's name and goes with it.
- **It stays 90 days,** and longer if it is the newest of its analysis or the newest good one with all charts.
- **`format`** goes up only when a key means something else. Readers pass over keys that they don't know, so a new key needs no new number.

## Rows from Snowflake

- **One query a table,** checked to be one SELECT before anybody signs in (`snowonly.py`), its inputs bound. An input that means all can stand in a query only as
  `({tool} IS NULL OR tool = {tool})`, a condition of its own beside others, where every row passes. Anywhere else it stops the run.
- **The rows go into a Parquet file** beside the copies of data files, never to /tmp, and stay there: DuckDB works on the file, and only a chart's small result is loaded.
  The newest 2 of each table are kept, up to 30 days after their last use.
- **A list of more than 2,000 texts** goes out as one (`inputs.py`). On a SQL Server mentat puts it into a temporary table, which needs no right to change anything, is seen by this connection only and is gone with it.
  Snowflake takes the one text apart within the query, so nothing is made there. 100,000 need about 4 s more on a SQL Server. On a column with another collation than the database's, write `COLLATE DATABASE_DEFAULT` behind it, before `IN`. With another collation there, the list itself is still sorted by the database's, so spellings that it takes for one count once.
  Such a list can't stand inside `SUM`, `COUNT` or `GROUP BY` on a SQL Server.
- **Filters before the query** (`mentat run FILE --only "lot=L0001,L0002" "nm<=105"`, `pick.py`) go around it, `SELECT q.* FROM (the query) q WHERE ...`, with their values bound, so only those rows travel.
  Any column that the query gives can be used, with `=`, `!=`, `>=` and `<=`, several filters hold together, and `lot=` finds the empty ones. A value can't hold a comma or semicolon.
  - **The database says which texts are the same:** a SQL Server often takes l0005 for L0005 and ignores blanks at the end, Snowflake doesn't. mentat doesn't compare them again, since a case-blind server shows any one of the spellings after DISTINCT or GROUP BY.
  - **Numbers and times** are asked for a little wider and then looked at again here, with the file's time zone.
  - **Some queries are read whole and filtered here,** and the run says so: those that start with WITH or have UNION, TOP, LIMIT, ORDER BY or the like outside brackets, and one that the database can't work out with a filter around it. L1 and l1 are two texts then.
  - Data files and scripts are filtered here as well, so far only with `--only`.
  - **In mentat's window** the query stands on the page before it runs (`QueryPage.tsx`, `analysispage._form`), with what the file asks for as chips in it. Signing in reads only the names and kinds of its columns, no rows, and is no yes to the query: Run is, with the query in sight.
    Then each column can be filtered: values to tick or a list to paste, is or is not, from and to, or the last days. mentat's own lines around the query are marked with +. Run fetches the rows and draws the charts.
  - **Values to tick** are all that an earlier run without any filter brought, where that were at most 200, and the page says of which day. mentat never asks the database for all values of a column.
- **They are fetched once** for the same query, filters, inputs, user and role. Changed steps, charts or `expect` fetch nothing. A query that
  reads the clock (`CURRENT_DATE`) is always asked anew. `mentat run --again` reads them anew, and the
  line under a chart says when they were read. A fetch that fails or is stopped leaves nothing behind, and the older rows stay.
- **A typed column is taken as it is:** 9999 isn't a missing value there, and 20260102 is a number or a name.
- **A day against a time with a zone** (`TIMESTAMP_TZ`, `TIMESTAMP_LTZ`) begins on the clock of the Snowflake user's own `TIMEZONE`, as in Snowflake's page, not on the file's `zone`.
- **Who signs in** is never in the file. In a terminal, mentat first shows the server and the query and asks whether to sign in there. After a yes, Snowflake's own page opens in your browser,
  which also leads to your company's sign-in where the account has one. Whoever signs in there is the user: mentat reads the name from Snowflake, shows it, and keeps it in
  `~/.local/share/mentat/databases.json`, without a password. `--role` and `--warehouse` say more, the first time.
- **Without single sign-on:** type `k` at that question, then your user name and where your key file is. `--user` with `--key-file` does the same.
- **Only you can say yes** to a database, or change who signs in, in a terminal outside mentat or by a click on its page. A command that mentat runs uses a sign-in only for a database where you already signed in,
  as the same user and role. Its query can name another database only if you signed in there the same way. It opens no page and keeps nothing.
  In the sandbox it finds no sign-in at all.
- **It stays the same person.** If somebody else signs in on the page later, mentat stops and names both. `--user` names another one, by the Snowflake user name or the email address that they sign in with.
- **The sign-in on Snowflake's page lasts** as long as the account allows, usually 90 days. Then the page opens once more, and a job says that it needs you. It stays in the desktop's password store, where a job finds it that
  runs while you are logged in. In WSL, Windows encrypts it for your Windows user, and mentat keeps only that. Where there is neither, as on most servers and in cron, it is over when mentat ends, so a job there needs a key file. `--company` is the older way, straight to the company's page. It needs `--user`, and a setting of the account to be remembered.
- **A key file with a password** (`--key-file`) is asked for it in the terminal once. Then it stays in the desktop's password store, where a job finds it that runs while you are logged in, such as a systemd user timer.
  WSL has Windows encrypt it instead. Without either, as on most servers and in cron, a terminal asks each time, and a job needs it in the variable `PRIVATE_KEY_PASSPHRASE`, as for Snowflake's own `snow`,
  or `SNOWSQL_PRIVATE_KEY_PASSPHRASE`, as for SnowSQL. A variable counts before the store, and the first one before the second. mentat doesn't keep what comes from a variable, and starts Qwen's commands without it.
  Let the scheduler fill it in from its own secrets, or from a file that only the job's user can read. In the command itself or the crontab others could see it.
- **How far it is:** "Snowflake is working · 12 s", then "6,200,000 of 15,000,000 rows · 41%". Snowflake says the total once the query is done.
- **Keep a long table long.** With one row per unit and parameter, fetch those rows and turn only the parameters that a chart needs into columns, with a `split` step (at most 500).
  Snowflake plans a query for longer the more columns it has: 1,000 took 4 s, 2,000 12 s, 5,000 about 85 s, before the first row was worked out. 10,000 units with 5,000 parameters took 155 s as
  5,000 columns and 51 s as 49 million long rows, and DuckDB then made 100 columns of them in 0.3 s (one run each, Dec 31 2026). After a query of over 1,000 columns that took Snowflake 30 s or more, `mentat run` says so.
- 15 million rows of 3 columns to a trend and a box plot: 13 s against the stand-in server, at most 250 MB in the reader and 620 MB in DuckDB (`tests/snowflake_check.py`).

## Rows from SQL Server

As from Snowflake: one checked SELECT a table, its inputs bound, rows in a Parquet file that stays, fetched once. What differs (`sqlfetch.py`):

- **Two sign-ins.** In WSL your Windows one: mentat shows the server, the queries and the account, and asks once whether you know that server.
  Anywhere `--user NAME`, a database user, whose password is asked in the terminal. It is kept only in the desktop's password store, or encrypted by Windows in WSL. Without either, as
  on most servers, it is asked whenever rows are fetched. `--windows` goes back from a kept user.
- **Only you can say yes,** in a terminal, and on the page for a query of a sign-in that you made there. A command that mentat runs can't sign in to a SQL Server at all.
- **A server that can't prove its name** is a question of its own. For a database user mentat remembers that one certificate, and another one asks again.
  For Windows it remembers the reason, and says at each run that the server still can't.
- **A refused password** is forgotten at once and not tried again in that run, so that it can't lock the user.
- **How far it is:** "Asking fab-sql01 · 12 s", then "6,200,000 rows so far". SQL Server never says how many will come.
- **Columns are what the server says they are,** never guessed. `char(n)` loses the blanks that the server fills it up with, and `said` tells so. Parts of a second keep
  six digits, `bit` is 0 or 1. A row over 16 MB or a type that is no number, text or date stops the table.
- **Time zones:** `datetime` and `datetime2` have none, so name one in `expect` where it is compared with Snowflake's times. A day against `datetimeoffset` begins at midnight UTC.
- 1 million rows of 5 columns take about 23 s as a database user, with under 100 MB in the reader (`tests/sqlserver_check.py`).

## Snowflake and SQL Server in one file

- **Each table names its own database,** and a table made from another one joins them by a link: `tests/fixtures/analysis/two-databases.mentat` puts the etcher's runs from
  SQL Server beside the thickness from Snowflake. DuckDB joins the two files on this computer, so neither server sees the other's rows.
- **The keys are often written differently.** `"ignore": ["case", "spaces"]` in the link finds `l00012` and ` L00012`. Under the charts it says how many rows found no partner.
- **Signing in:** a terminal asks for each database in turn. In WSL a no to the Windows sign-in is followed by the question for a database user. `--role`, `--warehouse`, `--schema`, `--company` and `--key-file` go to the one Snowflake database, `--windows` to the one SQL Server,
  and `--user` is refused, since it could be for either.
- **One database down:** the charts that need only the other still come.
- `tests/two_databases_check.py` tries it on a real SQL Server and Snowflake's stand-in.

## On mentat's page

A `.mentat` file that is opened in the window shows its charts (`analysispage.py`, `ui/src/app/Analysis.tsx`); the button beside Run shows its text.

- **Opening reads only what is small:** data files up to 50 MB, and rows kept from an earlier run, for at most 20 seconds. Nothing else is read before you press Run, and no run without that click leaves a record.
- **Run** reads everything anew, draws all charts and leaves a record, as `mentat run` does. In a ghost chat it leaves none. Stop ends it, and so does closing the tab. Another tab doesn't.
- **Inputs** stand over the charts. After a change, the charts of other inputs are dimmed until they are drawn anew: at once from small or kept rows, else after Run or Enter.
- **Pages** of charts that don't fit the window are split further, so a chart never gets too small. What was left out and the notes of a run unfold from the last line.
- **Databases:** before a query goes out for the first time, the page shows it whole, with the server, the database and who signs in. Only your click there sends it, and a file that reads several databases shows all of them first. mentat remembers that yes
  for this query on this database (`queries.json`), so a changed query is shown again.
- **Snowflake's first sign-in** is that same click: in the browser, or with a key file. So is a new one when the old one has ended; no run opens the browser by itself.
  A key file with a password, a first sign-in on the company's own page (`--company`) and the first one to a SQL Server still take `mentat run` in a terminal.
- **Data files** are found as the chat's charts find theirs: in the project or the chat's own copy of it. A link that leads out of it is refused.

## Two hashes

- **`meaning`** is what trust in a file hangs on. The file's name, titles, labels, pages and the order of filters aren't in it. The names of
  tables and columns are. Trust itself is kept on the
  computer, never in the file.
- **`table_hashes`** has one per table: its own part, what it is made from, the inputs it uses, its links and the zone. While it stays the same, the table
  needn't be read or worked out again.
