kind: new
where: chart

Ask in the chat why a measurement in a data file goes bad
Name a CSV, TSV or Parquet file, or open a folder that has one. mentat then tests the numbers instead of writing a script first.
- Every sentence about the data comes from the test, none from the model. If the model also ran a script of its own, the reply says that its result was left out.
- An answer about only some of the rows says which ones.
- The first question fetches DuckDB once, about 25 MB. Linux and WSL only, for now.
