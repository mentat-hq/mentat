# Reading JMP tables

- `src/mentat/erg/jmp.py` turns a `.jmp` file (JMP 12 and newer) into a plain Parquet file plus what JMP keeps beside the values: scripts, formulas, units, value order. No JMP needed. Nothing calls it yet.
- It refuses what it doesn't know (JMP 11 and older, numbers with a list of allowed values) instead of guessing. Scripts are text, never run.
- Next pull request: `data.py` picks the reader by file ending, `Column` learns JMP's kind, unit and order, `private.py` and `read_file` learn the ending.
- Traps: columns with a list of allowed words hold places in the list, not words. JMP's flags for excluded and hidden rows are not known yet, so marked rows stay in and get a column and a note.
- Tests make their own files. Public `.jmp` files without an open license stay out of the repo.
