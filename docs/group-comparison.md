# How `mentat chart` compares groups

`{"chart": "compare", "y": ..., "group": ...}` picks the test by itself. The answer always says which one it took and on how many readings.

1. A point is one reading. Where a column says that readings belong together (lot, batch, operator, wafer), a point is the mean of one lot inside one group, because its readings resemble each other. An operator or a sample that every group has is compared within itself instead, as a block. Batches numbered 1, 2, 3 in every group are other batches on each shift and at each `x`.
2. Without `x`, the groups are compared on their points: Welch's ANOVA with Games-Howell pairs, or one ANOVA with Tukey pairs when the groups have only two to four points each.
3. With a time as `x`, it is cut to hours, days, weeks or months, the finest at which all groups share at least half of the readings. The groups are then compared within each day, one mean per group and day. If lots go on over several days, a day is no evidence of its own: weeks or months are tried, and where there are too few of those the lots are compared as without `x`.
4. With `x` such as a shift or a product, the points inside each shift count. If the gaps change with the shift, the headline says so.
5. If the groups share too little, everything is compared at once, and the answer says what that can hide.

`"unit"` overrides rule 1: a column, a list of columns (`["lot", "wafer"]`), or `"reading"` to count each one. A column with a longer name, such as `api_batch`, never changes the test. The answer names it when its readings resemble each other.

Groups with under 5 points are listed, but the headline doesn't rest on them where each group's own spread is used. Beside much larger groups they stay out of the test, because a few of them would hide what the large ones show.

Wild readings, over 5 spreads from the median of their group (the spread comes from the median too, and from the logarithms where a long tail is usual), stay in, but no reading then counts for more than 3 spreads. Each p is the larger one of that test and of the same test on ranks, and the answer says where the wild ones are and what p is with every reading in full. Groups under 20 readings are left as they are.

In a column with over 53 different values, a placeholder such as -999 or 9999 counts as empty in every chart, with a note, if it comes back and lies farther from the other values than those lie from each other. If other readings lie even farther out, only a negative one among positive readings counts, and only if it comes more often than the readings close to it. Columns that name things (`lot_id`, `run_no`) are left alone.

`bench/erg/compare_check.py` measures it on made-up files: false alarms have to stay near the 5% that p < 0.05 promises.

The same ideas in the words of other tools:

- JMP: [one-way ANOVA](https://www.jmp.com/en/learning-library/topics/basic-inference-proportions-and-means/one-way-anova), [multiple comparisons](https://www.jmp.com/en/statistics-knowledge-portal/inferential-statistics/hypothesis-testing/multiple-comparisons)
- Minitab: [what is ANOVA](https://support.minitab.com/en-us/minitab/help-and-how-to/statistical-modeling/anova/supporting-topics/basics/what-is-anova/), with blocks and nested factors
