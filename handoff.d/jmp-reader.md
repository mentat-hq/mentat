# Reading JMP tables

- `src/mentat/erg/jmp.py` turns a `.jmp` file into Parquet plus what JMP keeps beside the values (docs/jmp-files.md). `data.py` calls it for `.jmp` files.
- `src/mentat/erg/scrub.py` takes passwords out of JMP scripts and formulas. The converter for scripts uses the same code: `clean(script)` gives None when a script can't be made safe, and then nobody gets to see it.
- `data.py` turns missing-value codes into empty cells, takes unit, kind and value order into `Column`, and keeps formulas and scripts in `about.json`. `read_file` shows those.
- Open: a real file with Missing Value Codes, one with a Preselect Role, and one with excluded, hidden and labelled rows. No public one was found.
- Traps: columns with a list of allowed words hold places in the list, not words. JMP's flags for excluded and hidden rows are not known.
- Tests make their own files. Public `.jmp` files without an open license stay out of the repo.
