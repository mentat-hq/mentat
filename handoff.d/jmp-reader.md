# Reading JMP tables

- `src/mentat/erg/jmp.py` turns a `.jmp` file into Parquet plus what JMP keeps beside the values (docs/jmp-files.md). Nothing calls it yet.
- `src/mentat/erg/scrub.py` takes passwords out of JMP scripts and formulas. The converter for scripts uses the same code: `clean(script)` gives None when a script can't be made safe, and then nobody gets to see it.
- Next pull request: `data.py` picks the reader by file ending, `Column` learns JMP's kind, unit and order, `private.py` and `read_file` learn the ending.
- Traps: columns with a list of allowed words hold places in the list, not words. JMP's flags for excluded and hidden rows are not known.
- Tests make their own files. Public `.jmp` files without an open license stay out of the repo.
