# Moving JMP scripts (JSL) to Python

mentat can turn small JSL scripts into Python with pandas, but some lines give other numbers in Python than in JMP. In the first test quantiles and
dates went wrong, and the answer still said that the result matches JMP.

So when mentat reads a `.jsl` file, it now also reads [a sheet with these differences](../src/mentat/jsl-python.md). The sheet tells it not to claim
a match either, since nobody here can run JMP. You don't have to copy it into an `AGENTS.md` any more.

- **Ask for this:** the same input files, output files and columns. JMP's own analysis windows, such as Distribution or Bivariate, stay in JSL.
- **Check it:** compare each result once with a table that JMP saved. The sheet comes from JMP's public pages, not from running JMP.
- **For charts and steps without Python:** `mentat convert SCRIPT.jsl` makes a [mentat file](jmp-files.md) with plain code, and lists what it leaves out.

How this was tested: [the decision](decisions/2026-12-28-jsl-to-python.md).
