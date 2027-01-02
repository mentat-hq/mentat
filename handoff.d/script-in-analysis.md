# A Python script inside a saved analysis (Jan 2 2027)

`"from": {"script", "reads", "writes", "tables"}` in a `.mentat`: `src/mentat/erg/script.py`, docs/mentat-file.md. Pull request 2 of the five in `/mnt/project-files/mentat-ui/python-step/all-to-mentat.md`.

Left for later:
- Packing the script inside the `.mentat`: no (Fable, Jan 2), it stays beside it. If sharing needs one file, a zip made by a command.
- Packages beyond the fixed set (tensorflow), and modules of the person's own beside the script.
- The model writes the `.mentat` for a script (pull request 4), "Make a mentat" on a dropped script (5).

Traps:
- The sandbox is `approvals._read_only_argv` with more folders. Everything in it has to stay read-only but `/work` and `/dev/shm`.
- `scripts.lock`: how to move it to newer packages stands at the top of `drivers.py`.
