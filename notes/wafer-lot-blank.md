kind: fixed
where: chart

Wafer maps and comparisons say which rows have no lot
- `/wafer` leaves out rows without a lot or wafer and counts them, instead of mixing them into the wafer that has one.
- Rounded die positions in mm, such as 3, 6, 8 and 11, no longer make gaps in the map.
- A comparison also counts the readings that miss only the lot or only the wafer.
