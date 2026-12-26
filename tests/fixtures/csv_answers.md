# Final answers of qwen3.8:27b-q3 in evals run 51896761996 (made-up data)

### messy 42

Average thickness per line in `thickness.csv`:

- **Line A: 51.31 nm** (n=138)
- **Line B: 56.40 nm** (n=139)
- **Line C: 62.42 nm** (n=142)
- 31 missing/unreadable values skipped (419 + 31 = 450 rows, all accounted for)

The file was messy: semicolon-delimited, decimal points written as both `.` and `,` (e.g. `56,45`), and missing values as blank, `n/a`, or `-` — the script normalizes all of it.

Saved `average_thickness.py` in the same directory. To run it again on a new file:
- `python average_thickness.py` — reads `thickness.csv`
- `python average_thickness.py yourfile.csv` — reads your file (it auto-detects `;` vs `,` delimiter, handles the messy decimals/missing values, and falls back to an overall average if a new file has no `line` column).

Usage notes are in the script's header comment.

### messy 43

Averages computed for `thickness.csv` (used the `thickness_nm` column; header auto-detected, missing readings `n/a`, `-`, or blank were skipped, and European-style decimal commas like `60,44` were handled):

- line A: **51.46 nm** (n=140, 10 missing)
- line B: **56.40 nm** (n=135, 15 missing)
- line C: **61.86 nm** (n=142, 8 missing)
- all lines combined: 56.60 nm (n=417, 33 missing)

The reusable script is at `avg_thickness.py` in the project folder (`/root/results/gh-csv-files/009-csv-messy-43/work/avg_thickness.py`). Run it with `python3 avg_thickness.py` (defaults to `thickness.csv`) or `python3 avg_thickness.py yourfile.csv` for a new file — it auto-detects the header row and picks the column whose name contains "thickness" (warning if there's more than one). I verified the output against an independent parsing one-liner; both agree exactly.

### lots 43

**CMP04** has the worst average yield at **84.65%** (next lowest: CVD03 and ETCH02 at 90.75%, ETCH01 at 90.89% — independently verified with an awk one-liner over all 600 rows).

- Columns used: `lot,tool,date,yield_pct` (grouped by `tool`, averaged `yield_pct`)
- Script saved: `worst_yield.py` in the working dir
- Usage: `python3 worst_yield.py [csv_path]` — defaults to `lots.csv`, prints the worst tool as `NAME: XX.XX%`; missing/blank/non-numeric yields are skipped with a note on stderr, and it errors if the file lacks the `tool`/`yield_pct` columns

### db 42

**CVD03** had the worst average yield in the week of 2026-12-14 to 2026-12-20: **87.022%** (1,014 lots).

Per-tool table for that week:
| tool | avg yield % | lots |
|---|---|---|
| CVD03 | 87.022 | 1014 |
| ETCH02 | 92.944 | 984 |
| CMP04 | 92.986 | 1061 |
| ETCH01 | 93.007 | 1037 |

- Script saved as `worst_yield.sh` in the project folder; run with `./worst_yield.sh` (defaults to that week) or `./worst_yield.sh 2026-01-01 2026-01-07` for any other range.
- It sources `PGPASSWORD` from `.env` and queries the `lots` table (`tool`, `finished`, `yield_pct`) with `finished BETWEEN start AND end`, grouping by tool — "worst" = lowest average, since higher yield is better here.
- Data spans 2026-10-01 to 2026-12-25, so the requested week is fully covered.
- Note: I used `psql` instead of Python because `psycopg2` isn't installed here (and I avoided adding a dependency); the script is bash, not `worst_yield.py`.
- The file is uncommitted in the existing git repo — I didn't commit since you didn't ask; say the word if you want a branch + commit.

### clear 43

**ETCH02** has the lowest average final yield, at **79.85** (from `lots2.csv`, column `yield_final_pct`, n=147).

For comparison, the next lowest were CVD03 (89.88), ETCH01 (90.07), and CMP04 (90.15).

Reusable script saved at `lowest_final_yield.py` — run it on a new file with:
```
python3 lowest_final_yield.py your_file.csv
```
It reads the `tool` and `yield_final_pct` columns (exactly as they appear in `lots2.csv`), prints the lowest-average tool, and lists all tools' averages for context. It errors out if those column names aren't found, and skips rows with a blank/non-numeric yield.

Note: I've written it to match `lots2.csv`'s exact headers. If your new file uses different column names, let me know and I'll adjust.

### lots 42

The tool with the worst average yield is **CMP04, at 84.65%**.

- Saved script: `analyze_lots.py` — run `python3 analyze_lots.py` (defaults to lots.csv) or pass a new file: `python3 analyze_lots.py newfile.csv`
- Full results: CMP04 84.65% (n=156), CVD03 90.91% (n=158), ETCH02 90.96% (n=137), ETCH01 91.10% (n=149)
- The script skips rows with a missing tool or non-numeric yield_pct; on this file all 600 rows were clean (0 skipped), verified by an actual run

### clear 42

CMP04 has the lowest average final yield at 80.023952% (mean of yield_final_pct over its 167 lots). The next lowest is CVD03 at 89.785286%, so the gap is large.

- The reusable script is saved at `lowest_final_yield.py` in the work folder: `python3 lowest_final_yield.py [csv_file]` (defaults to `lots2.csv`).
- It reads the `tool` and `yield_final_pct` columns, computes the per-tool average, and prints the lowest one (verified by running it: `CMP04: 80.023952`).
- To reuse with a new file: `python3 lowest_final_yield.py newfile.csv`.

### wide 42

**sensor_36** correlates with yield_pct the most by a wide margin: Pearson r = **+0.706391** (strong positive). All 58 sensors were compared; the runner-up (sensor_31, r = −0.0118) is essentially uncorrelated, so sensor_36 stands alone. All 50,000 rows were used (no missing values); only the non-numeric `lot` column was skipped.

- Reusable script: `sensor_correlation.py` in the working dir
- Run it: `python3 sensor_correlation.py [path-to-csv]` (defaults to `sensors.csv`, prints the full ranked list + top sensor)
- Verified: ran it on sensors.csv, output matches the numbers above

### chart 42

Done. The chart is saved as `yield.png` and the reusable script as `plot_yield.py`, both in the working dir.

- `yield.png` (1500×900, 3 tools × 12 weeks, W40–W51): one line per tool (CVD03, ETCH01, ETCH02) showing the mean `yield_pct` per `week`, with axis labels, grid, and legend.
- To re-run with a new file: `python3 plot_yield.py newfile.csv [optional_output.png]` — defaults to `weekly.csv` and `yield.png` when no args are given.
- Assumptions: the CSV keeps the same three columns (`week`, `tool`, `yield_pct`); weeks are ISO labels sorted chronologically (year, week number), so mixing years still orders correctly; non-numeric yield values are skipped and the script exits with a clear error if a column is missing.
- Verified by actually running the script — it reported "Saved yield.png (3 tools, 12 weeks)"; I haven't visually inspected the plot itself, but the file is a valid 1500×900 PNG.

### db 43

CVD03 had the worst average yield that week: **87.02%** (averaged over 1,014 lots finished 2026-12-14 to 2026-12-20, inclusive).

- Script: `worst_tool_yield_week.sh` in the project folder — reads `PGPASSWORD` from `.env`, run as `./worst_tool_yield_week.sh [START END]` (defaults to the 2026-12-14/2026-12-20 week); dates are stored as `date` in `lots.finished`, so `BETWEEN` is inclusive.
- Output lists the 5 worst tools by average `yield_pct`; the full ranking that week: CVD03 87.02%, then ETCH02 92.94%, CMP04 92.99%, ETCH01 93.01%.
- Verified by running the script against the `fab` database (exit 0).

### db 44

Worst tool for the week 2026-12-14 to 2026-12-20 (inclusive): **ETCH01, with an average yield of 87.01%** (1,037 lots) — clearly below the other tools (ETCH02 92.94%, CMP04 92.99%, CVD03 93.02%).

- Script saved at `worst_yield_by_tool.py` (project root); run it again with `python3 worst_yield_by_tool.py`
- It queries the `lots` table (`finished` is a `date`, `yield_pct` numeric) for `finished BETWEEN '2026-12-14' AND '2026-12-20'`, groups by `tool`, and prints all per-tool averages plus the worst one
- It connects to Postgres on 127.0.0.1:5432, db `fab`, user `reader`, using PGPASSWORD from `.env` (auto-loaded if not already in the environment); uses psycopg 3, which is installed
- No other files were modified; output verified by running the script directly
