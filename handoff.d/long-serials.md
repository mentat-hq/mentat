# Long serial numbers (2027-01-02, Claude)
Done: whole numbers of 16 to 18 digits keep every digit as a filter's value (`columns.exact`), as an input of a saved analysis, and in a database query.
Next, a change of the page: a number filter typed by hand still rounds (`ofEnds`, `inOrder` and `typed` in ui/src/app/filtering.ts). A draft is in the project's files, handoff/agy/drafts/g2/g2.patch.
Mend in that draft first (g2-second-look.md beside it): 309 or more digits are taken and then refused, an upper end like "1e+17" isn't cleared, and "100000000000000001 to 100000000000000000.5" gives an impossible range.
Left on purpose:
- A formula in a saved analysis computes with floats, so two long serials can be equal there (erg/steps.py).
- A column of more than 64 bits (NUMBER(38,0)) is read as a float by a saved analysis (erg/run.py, the casts to DOUBLE).
Delete this file when the page part is in.
