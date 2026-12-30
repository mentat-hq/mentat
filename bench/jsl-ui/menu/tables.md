# The factory database

- wafers: wafer_id text, lot text, tool text, finished date, good_dies int, total_dies int
- readings: run int, lot text, tool text, measured date, thickness number in nm, empty when the measurement failed
- defects: id int, lot text, found date, kind text, count int

Tools are CVD-1, CVD-2 and CVD-3. Lots look like L101. The data runs from 2026-10-01 to 2026-12-29.
