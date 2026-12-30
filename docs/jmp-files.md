# JMP tables (.jmp)

`src/mentat/erg/jmp.py` reads a `.jmp` file without JMP and writes a plain Parquet file, which DuckDB then reads like any other data.

- **Reads:** tables from JMP 12 and newer. Numbers, dates, times and text, packed or not, and columns with a list of allowed words.
- **Keeps beside the values:** the kind of each column (continuous, ordinal, nominal), formulas, units, value order, notes, table variables and scripts.
- **Refuses:** JMP 11 and older, numbers with a list of allowed values, and anything damaged or not known. It never guesses, because a wrong number
  is worse than none. The message says to save the table as CSV in JMP.
- **Marked rows:** which mark means excluded, hidden or labelled isn't known. Such rows stay in, with a column that tells them apart and a note.
- **Scripts are text.** Nothing runs them. Passwords and keys are taken out first (`src/mentat/erg/scrub.py`), and a script that can't be
  made safe is left out with a note. The `.jmp` file itself is never changed.

JMP has not published the format. The reader builds on what others found out, all under the MIT license: readjmp, JMPReader.jl, JMPReader and
jmpread. Their notices are in `THIRD_PARTY_NOTICES.md`. No JMP was used to make or test it: the tests make their own files, byte by byte.
JMP is a trademark of JMP Statistical Discovery LLC, which has nothing to do with mentat.
