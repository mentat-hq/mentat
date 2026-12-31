kind: new
where: chart

Open a JMP table (.jmp) like a CSV
Name the file in the chat, or run `mentat chart FILE`. JMP itself isn't needed.
- Values that JMP counts as missing, such as -999, become empty, and mentat says how many.
- Formulas and scripts can be read, but nothing runs them, and passwords are taken out first.
- JMP 12 and newer. A file that can't be read for certain is refused.
