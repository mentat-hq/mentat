# JMP tables (.jmp)

`src/mentat/erg/jmp.py` reads a `.jmp` file without JMP and writes a plain Parquet file, which DuckDB then reads like any other data. `data.py` calls it for a file that ends in `.jmp`, so charts, the cause
search, `/wafer` and `mentat chart` take one like a CSV.

- **Reads:** tables from JMP 12 and newer. Numbers, dates, times and text, packed or not, and columns with a list of allowed words.
- **Keeps beside the values:** the kind of each column (continuous, ordinal, nominal), formulas, units, value order, notes, table variables and scripts.
- **Missing-value codes:** a value such as -999 that the column counts as missing (JMP's Missing Value Codes) becomes empty, and a note says how
  many. Codes that can't be read change nothing and are told. No public file with such codes was found, so their spelling in the file follows
  JMP's scripting guide and how other properties are kept.
- **Kinds and order:** a numeric column that JMP calls ordinal or nominal counts as a group in the cause search. A value order that somebody chose is
  the order in charts. "Continuous" is ignored, since every number starts as that.
- **Roles** (Preselect Role: X, Y, Weight, Freq) aren't read: where the file keeps them isn't known.
- **What the model sees:** `read_file` shows the columns, formulas, scripts and notes as text, never the raw bytes. mentat can't write a `.jmp`.
- **Refuses:** JMP 11 and older, numbers with a list of allowed values, and anything damaged or not known. It never guesses, because a wrong number
  is worse than none. The message says to save the table as CSV in JMP.
- **Marked rows:** which mark means excluded, hidden or labelled isn't known. Such rows stay in, with a column that tells them apart and a note.
  The cause search leaves that column out, since rows are often excluded because their readings are bad.
- **Scripts are text.** Nothing runs them. Passwords and keys are taken out first (`src/mentat/erg/scrub.py`), and a script that can't be
  made safe is left out with a note. The `.jmp` file itself is never changed.

## What a script does

`src/mentat/erg/jslread.py` reads a JMP script (a `.jsl` file, or one inside a `.jmp`) without running it: `read(text)`, and `stored(text, file)` for one from a `.jmp`.

- **Finds:** the query, the database it goes to (SQL Server and Snowflake connection texts, or the name of an ODBC source), what the script asks in its windows, steps on tables, and charts. The names are those of the mentat file.
  `New SQL Query` is read when its SQL is a text (`CustomSQL`). One that JMP's Query Builder put together from `Select` and `From` parts is listed as not understood.
- **Inputs:** what a person types or picks stands in the query as `{name}`, to be bound later. A day counted from today becomes an input too.
- **Asks instead of guessing** (`open`): for example which server is behind an ODBC source, or a piece of a query that is only made while the script runs.
- **Lists what it didn't understand** (`unread`), with line and reason. A variable, table or column that it may have changed counts as unknown from then on.
- **Refuses what could give a wrong result:** a chart with a frequency or weight column (but a Pareto plot's frequency), a second `Exclude` without a `1`,
  since that can bring rows back, a new table made from one with excluded rows, except a summary, and any option of a table step that it doesn't know.
- **Lines at a value** (`Add Ref Line`) become the low, high or target limit of their column when their label says LSL, USL or target,
  with nothing more than the value and the column's name, and the axis is surely
  that column's. UCL and LCL are control limits, worked out from the readings, so they are listed as left out, like lines without a label. So are two
  different lows of one column, since a mentat file has one.
- **The script's own functions and expressions** are read where a statement calls them: `f( a, b )`, `x = f( a )`, `Eval( e )` or the name of an `Expr`. Names of their own
  mean nothing outside. Called in any other way, or one that can't be followed (it calls itself, or has start values), every variable, table and column that it
  can change counts as unknown, so what hangs on it is refused or asked. A `Return()` in the middle counts as one of those, except in
  `If( N Rows( dt ) == 0, Return() )`: what comes after it is read as if the table had rows.
- **`dt << Run Script( "Yield" )`** on a table that the script opened from a `.jmp` reads the script of that name in the file, on that table. So does a script called On Open when the file is opened, and `left_out` says so,
  because JMP asks first. By its number, on a table made from that one, with two scripts of one name,
  or in a script that gives the table a `New Script`, it isn't read, and the table counts as changed. A `.jmp` that is open already isn't opened again.
- **A choice that decides what runs** (`If( choice == 1, ... )` or `Match` on a radio, combo or list box) is a menu too, if it tells the choices apart. One `If` for each choice, right after each other, counts as one
  `If`. So do the ticks of a check box, or of several: each that starts something is one of the menu.
- **`Include( "x.jsl" )`** is read as if its statements stood there, if the caller has that script (`library`). Its lines are told as `Line 3 of x.jsl`. With `<<New Context` only `::names` go in and out. A script that isn't there,
  that includes itself, or that shows a password only together with the other one is asked about, and what comes after it isn't sure.
- **Control charts** of single readings are read when it is known which one column the rows go by: a `Sort`, or the query's last `ORDER BY`. A mentat file keeps no order of rows. **XBar with R
  or S** needs no order, but one column that tells the subgroups apart (`Sample Size( :lot )`, `Sample Label`, or `Subgroup`): a number of rows as `Sample Size` is refused. Run charts,
  tests and other widths than 3 spreads are refused by name. **`Phase( :column )`** comes along with one column,
  and `Phase Level( "1", LCL( 4 ), UCL( 5 ) )` as typed limits of that phase. One set of typed limits beside phases is refused. **Typed control limits** come along as `fixed`: `LCL`, `UCL` and `Avg` in `XBar( ... )`, `R`, `S` or
  `Individual Measurement`, `Set Control Limits( {...} )` in a `Chart` with its `Position`, or the column's property `Control Limits` that the script sets before the chart. Only one of the two,
  a `Sigma` alone, limits for another kind of chart, or a property in a new column or for a whole table: refused. A property that only the .jmp file holds isn't seen. No public script had a Control Chart Builder or an XBar chart: both are read from JMP's help.
- **Typed lots** (`Words( lots, "," )` with `Concat Items`, or `Substitute( lots, ",", "','" )`) become an input that takes several values, where the query says
  `IN ('...')`. Put together in any other way, they are asked about, and a box that is one value elsewhere is refused. `Munger` with a new text changes only the first comma,
  so it isn't read as a list. mentat splits at commas, semicolons, tabs and new lines alike, and takes away spaces around a value, empty values and doubles, which JMP doesn't. Where that
  changes what the box starts with, it is listed. An empty box is refused at the run, where JMP would ask for an empty text.
- **Two columns whose names differ only in spaces** (`Lot Type`, made from `:lottype`) are told apart if the new column's formula is the first to name the other: the exact name
  comes first, as a user found by trying in JMP's forum. If the other was used before, if the names differ only in capitals, or with a third spelling, it is refused.
- **Selected rows** that meet one of several conditions (`|`) can be left out, one condition after the other, but not kept. `For Each Row` is read only where it excludes the selected rows.
- **A search in a text** (`Munger( text, 0, "y" )`, `Contains`) is read from the start of the text only. Capitals count: JMP's people say so of `Contains`, for `Munger` it is
  an assumption. Without a hit it is 0. A `Substr` with a count below 0 takes the rest of the text, and one that could start before the first letter is refused.
- **Buttons** are pressed when the script is through, or at once in a window that waits (`<<Modal`). Several that each open data or draw a chart are a
  menu: they stand in `menu`, and `read(text, press=...)` reads the script with that one pressed. Two that build on each other, such as Load and Draw,
  are pressed in their order, and `left_out` says so. It also names the other buttons that could have changed the table or query of the pressed one.
- **A filter that starts with some rows** (`Where` in a Data Filter) is asked about, because JMP may only select them or take the others out of every chart.
- **Passwords** go first (`scrub.py`), and who signs in is told apart (`sign_in`), never as a part of the analysis.
- **Common commands only.** The line numbers count in the text without passwords, so they can be off below a longer comment that held one.

## From a script to a mentat file

`src/mentat/erg/jslfile.py` turns that into a mentat file (`analysis.py`): `convert(text, file)`, and `convert_menu(start, scripts)` for a window whose
buttons start other scripts or analyses of their own, one file per button. Plain code, no model. `mentat convert MENU.jsl` calls it (`src/mentat/erg/convertfile.py`). Nothing in the chat or the page does yet.

- **The command** writes `NAME.mentat` files beside the script, or into `--to FOLDER`. The scripts that the buttons start are looked for in the
  menu's folder and below it, and asked for if they aren't there. So are the scripts that these include, and a `.jmp` whose script runs.
- **A button counts as one that starts a script** if it does nothing else but close its window or show a note. `Get Default Directory()` in front of the name means the menu's folder. `Open( "x.jsl" )` counts too, and it is
  told when that script lacks the first line `//!`, without which JMP only shows it.
- **Texts and numbers in the menu's variables** reach the scripts that it starts, such as a connection: all of them, or only `::names` after `Names Default To Here( 1 )`. One that any button sets doesn't, and neither do functions.
- **It asks in the terminal** what the script doesn't say. A server or ODBC source is asked once for all scripts, and in WSL the place where Windows says that the source leads is offered as the answer (`odbc.py`), unless the script names a server beside it, a table's file and a column's kind for each
  script by itself. Without a terminal it prints each question with the `--answer NAME=ANSWER` that settles it, and writes no file while one is open.
- **It counts** how much was carried over (`src/mentat/erg/jslcount.py`): "18 of 20 steps converted (90%). Left out: lines 14, 31." A step gets data, changes it, works out a statistic, draws a chart or writes
  a file. Comments, windows, prints, names and selections are none, but whatever was left out counts as one. A step that is there without some of it, such as a chart without its points, is named as "only in part", and then there is
  no 100%. There is no count when the script runs something that can't be read. It says nothing about whether the numbers are JMP's.
- **It tells** what each file lacks of its script, two scripts that read files of one name from different folders, a password that stood in a script, and a database that `mentat run` can't read yet.
- **A file that is there stays.** One from the same script and button is replaced only with `--replace`, which keeps its `id` and the older file as `NAME.mentat.old`. A stranger's file of that name isn't touched: the new one gets a number.

- **What it gives:** `file`, or none as long as `needs` isn't empty. Those are the questions without whose answer there is no file, such as which
  server is behind an ODBC source. Answer them with `places`, once per source, and convert again.
- **`left_out`** lists what the script did and the file doesn't, with its line and the reason. **`open`** holds questions that stop a run.
- **All or nothing per table:** when the file's check refuses a step, the table goes, with its charts and all tables made from it. So no chart
  shows a table with a step missing.
- **Kinds of columns** (number, text, time) come from what the script does with them. One that is only grouped, matched or joined by counts as a text, and
  `left_out` says so. For any other the question goes into `open`, and `kinds` answers it.
- **Joined tables:** a script rarely says which of two joined tables has a column. mentat looks at what the script did to them, in the header of the data files (beside the
  new file, else beside the script) and in the query's SELECT list. It asks only where that doesn't settle it: both have the column, or a file isn't there or a query says `SELECT *`.
- **Two times:** JMP's difference is in seconds. Say with `kinds` that both columns are times, and the formula becomes `days(...) * 86400`.
- **`Date Increment`** becomes `start` and `later`, with weeks from Sunday: JMP's guide says so for `Day Of Week`, and its forum's examples fit it. `left_out` tells it. Not translated: `"fractional"`, a count
  that isn't a whole number in the script, and `"actual"` by months, quarters or years, because what JMP makes of January 31 isn't known.
  `:made + In Days( 1 )` becomes `later` once the script shows that the column is a time, or `kinds` says so. Hours count as they pass, also where the clocks change.
- **An input inside a text,** `LIKE '%lot%'`, becomes `CONCAT('%', {lot}, '%')`, so it is still bound and never a part of the query's text.
  Only a text or a plain day: a number can get other digits in the database, so that is asked.
- **Snowflake:** the schema of the connection goes in front of each table's name in the query, because a mentat file has no place for it. Where that
  isn't sure, it is asked. Warehouse and role belong to the sign-in.
- **Passwords and who signs in** never get into the file. A statement that is quoted in `left_out` shows `"…"` for each of its texts. `found.sign_in` has the user's name for the sign-in card.

## How this was made

JMP has not published the format. The reader builds on what others found out, all under the MIT license: readjmp, JMPReader.jl, JMPReader and
jmpread. Their notices are in `THIRD_PARTY_NOTICES.md`. No JMP was used to make or test it: the tests make their own files, byte by byte.
JMP is a trademark of JMP Statistical Discovery LLC, which has nothing to do with mentat.
