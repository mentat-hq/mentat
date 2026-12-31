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

JMP has not published the format. The reader builds on what others found out, all under the MIT license: readjmp, JMPReader.jl, JMPReader and
jmpread. Their notices are in `THIRD_PARTY_NOTICES.md`. No JMP was used to make or test it: the tests make their own files, byte by byte.
JMP is a trademark of JMP Statistical Discovery LLC, which has nothing to do with mentat.
