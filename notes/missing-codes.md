kind: fixed
where: chart

Missing-value codes such as -999 no longer count as readings
They stayed in when a column was called `wafer_thickness` or `lot_yield`, or when a reading lay beyond the code.
- Files that mentat has read before are read again once.
- Readings that are only close to a code, such as 9999998.7, are kept.
