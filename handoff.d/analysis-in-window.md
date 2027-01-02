# A saved analysis in mentat's window (Jan 2 2027, issue 1676)

A `.mentat` file opens in the column beside the chat with its charts, inputs, pages, Run and Stop.
mentat's side is `src/mentat/analysispage.py`, the page's `ui/src/app/analyses.ts` and `Analysis.tsx`. How it behaves: docs/mentat-file.md.
Pictures the person approved: `/mnt/project-files/mentat-ui/jmp-convert/` (the-way, databases, wait).

Left for later, in the order of the README there:
- The first sign-in to a database on the page. Until then a run names the `mentat run` command.
- Before a `.mentat` can be dropped (Fable, Jan 2): a stranger's file could send its SELECT, as the person, to any database with a kept sign-in, on one click on Run.
  So first a yes per file (its `meaning`), with server and query shown, then `.mentat` in `TEXTS` of `webdrop.py`, parsed and at most 1 MB.
- "Drop or find it" for a missing data file, with the page half of dropping files.
- Dropping `.jsl` and `.jmp` files, Analyses on the left, the pen on a chart, filters, saving from the Chart Builder.
- The moving logo of a wait is in `analysis.css` (`an-logo`). The page half of dropping files has the same in `drop.css` (`cp-logo`): keep one.

Traps:
- Two recipes check it: `analysis.json` runs the real thing, `analysis-run.json` plays a long run's messages.
- A data file that is a link to a place outside the project is refused. The person wants mentat to ask once instead (Jan 1).
