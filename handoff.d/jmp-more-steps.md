# JMP scripts: what was added on Dec 31 2026, and what is next

Measured on 41 public scripts (no license, so not in the repo): 14 convert with nothing lost, 6 before; 352 of 1,027 statements unread, 382 before.

- Merged: `exp`, `power`, `find`, the count of a column (#1715).
- Next pull request, on `claude/project-thread-0obp1f`: input type `list` for typed lots (file format 4), columns whose names differ only in
  spaces, rows left out by any of several conditions, `For Each Row` that excludes selected rows, `:Test #`.
- Left out on purpose: `Split`. Its calls in the public scripts mostly have no `Group` or keep all columns, and it would open no whole script.
- No single missing piece opens another whole script. The ones that touch most scripts: functions of a script that draw a chart from
  `Expr( :column )` (3 scripts), quantiles in a summary, `Subgroup` in a summary, a choice by `Match` between lists such as die sizes (4 scripts).
- Nothing was compared with JMP itself. A real script from work would show more than the public ones.
- The page has no box for inputs yet; when it gets one, a `list` needs a box for several values.
- Typed control limits (`fixed` in `erg/spec.py`) come from scripts too. Phases too (`phase`), each with limits of its own; typed ones are a list of `{"phase": value, "low": ...}`, since keys of JSON lose numbers and dates.
- Next: the menus step and the test on the 2026 scripts (`/mnt/project-files/jmp-convert/order-dec31.md`), in a fresh thread.
