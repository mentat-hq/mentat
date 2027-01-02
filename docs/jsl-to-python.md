# JMP scripts (JSL) and Python: where the numbers differ

mentat turns a JMP script into a [saved analysis](jmp-files.md), not into Python. If you need Python and ask for it in the chat, know that some
lines give other numbers there than in JMP, and that mentat's answer can still say that the result matches. Quantiles and dates went wrong
in the test, and the sheet below fixed both.

**It doesn't work by itself.** mentat never opens this page when you ask it to move a script. It only knows these differences after you copy the
sheet into your own folder.

- **Use it:** copy the sheet below into a file named `AGENTS.md` in the folder with your scripts. mentat then reads it with every message.
- **Ask for this:** the same input files, output files and columns. JMP's own analysis windows, such as Distribution or Bivariate, stay in JSL.
- **Check it:** compare each result once with a table that JMP saved. This page comes from JMP's public pages, not from running JMP.

How this was tested: [the decision](decisions/2026-12-28-jsl-to-python.md).

## The sheet

Where JSL and pandas give different numbers for a line that looks the same.

- Missing values in a comparison: `:a > 7`, `:a == 7` and `:a != :b` give missing when a side is missing, not false or true.
- `If( test, x, y )` gives missing when the test is missing. It doesn't go on to `y`. In pandas `np.where` would give `y`, and
  `!=` with NaN is true. So set the result to missing wherever a column in the test is missing.
- `a + b` is missing when one is missing. `Sum( a, b )` and `Mean( a, b )` skip missing values.
- Quantiles, `Col Quantile( :x, p, :group )` too: the rank is p * (n + 1) among the n values that aren't missing, with a straight line
  between two neighbours, and never outside the smallest and largest value. That is `np.quantile( x, p, method="weibull" )`, or
  `PERCENTILE.EXC` in Excel. The pandas default is another rule and gives other numbers.
- Standard deviation divides by n - 1, like pandas `std()`. `np.std` needs `ddof=1`.
- Date-times are seconds since January 1, 1904, without a time zone. A plain number in a date column is that. In pandas:
  `pd.to_datetime( x, unit="s", origin="1904-01-01" )`. `Date DMY( day, month, year )` and `Date MDY( month, day, year )` give such numbers.
- `In Minutes( n )`, `In Hours( n )`, `In Days( n )` are seconds: a difference divided by `In Days( 1 )` is in days.
- Counting starts at 1: `Substr( text, 5, 3 )` starts at the fifth character, in Python `text[4:7]`. `Word( 3, text, "/" )` is the third word,
  in Python `text.split( "/" )[2]`. `:x[1]` is the first row.
- `Word` takes several separators in a row as one.
- Names ignore capitals and spaces: `:batchcode`, `:Batch Code` and `:BATCHCODE` are the same column. Look up the real header in the
  file, and write that one.
- `Join` with `Include Nonmatches( 1, 0 )` keeps every row of the first table, `( 0, 1 )` every row of the second, `( 0, 0 )` only matches.
