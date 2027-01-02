# A saved analysis in mentat's window (Jan 2 2027, issue 1676)

A `.mentat` file opens in the column beside the chat with its charts, inputs, pages, Run and Stop.
mentat's side is `src/mentat/analysispage.py`, the page's `ui/src/app/analyses.ts` and `Analysis.tsx`. How it behaves: docs/mentat-file.md.
Pictures the person approved: `/mnt/project-files/mentat-ui/jmp-convert/` (the-way, databases, wait).

Left for later, in the order of the README there:
- SQL Server's first sign-in on the page (`SignIn.tsx` is made for both; COMPANY\name needs its deciding test first), and the password of a key file.
- Dropping a `.mentat`: a query is shown before it goes out since the Snowflake sign-in came, so what is left is `.mentat` in `TEXTS` of `webdrop.py`, parsed and at most 1 MB.
- "Drop or find it" for a missing data file.
- Dropping `.jsl` and `.jmp` files, Analyses on the left, the pen on a chart, filters, saving from the Chart Builder.

Traps:
- Three recipes check it: `analysis.json` runs the real thing, `analysis-run.json` plays a long run's messages, `analysis-signin.json` the sign-in's.
- A data file that is a link to a place outside the project is refused. The person wants mentat to ask once instead (Jan 1).
