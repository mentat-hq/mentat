# Lessons from mentat's own logged mistakes

Each rule comes from a real failure in mentat's session logs or benchmark (issue number in brackets).
Keep this file under 3000 characters: mentat only reads the first 3000. Add a lesson only with an issue or log that shows it.

1. Do only what was asked. A request to change a colour is not a request to restyle the rail, icons or
   other colours. Leave unrelated code alone, even if you think it looks better. [#134]
2. Copy exact strings from the request character for character (labels, names, commands, messages).
   Do not paraphrase them. Re-read the request before you finish and check each one. [#122]
3. Never claim you committed, pushed, opened a PR, merged or fixed something unless a command output in
   this task shows it. If you did not do it, say so. [#136]
4. Never commit, merge or push on main. Make a `mentat/<topic>` branch first. [#137]
5. Put scratch scripts in /tmp, not in the repo. Before finishing, run `git status` and delete
   untracked files you created that are not part of the change. [#122]
6. If the same edit fails three times, stop editing. Read the file again, or write down what failed
   and what you know, so a fresh start can use it. Do not make 18 edits to one file. [#122]
7. Do not reformat or re-indent code you are not changing: it breaks tests and hides the real diff. [#122]
8. A request the person stopped is closed. Do not resume it unless they ask again. [worker logs, Dec 17]
9. A short question in the middle of a task is not a new task. Answer it in one or two lines and carry
   on. Stop only when the person says stop. [#121]
10. Before you say done, run the checks in AGENTS.md and quote the result.
11. CSS: never add global rules or `!important` to fix one widget; scope the rule to that widget. [#134]
12. A UI fix is not done until it is checked in real VS Code: run
    `node scripts/vscode-real-check.mjs <recipe.json>`, then once more with `--my-profile` (the person's
    own setup). Quote both PASS/FAIL lines and the measurements. [PR 163]
13. UI is simple, minimal and themed: an icon (tooltip of six words at most) over a text label, details in
    short tooltips not sub-labels, popovers sized to fit inside the panel, mentat's sand/spice colours, never native checkboxes or stock buttons. [PR 171]
14. Real VS Code checks are heavy (~0.5 GB each). Run one at a time, `stop` every `open` sandbox, and
    never relaunch in a loop: on Dec 17 ~117 launches in an hour froze the PC. [Dec 17 freeze]
15. Before a benchmark or long GPU job, call gpu_status. Start it only as
    `~/.cache/mentat/gpu-run.sh <name> <cmd>`, which waits its turn. Never stop another job. [GPU queue]
16. PR text: give `gh pr create` a specific title, a 1-3 sentence summary and 2-6 short bullets only.
    mentat adds tests, files and issue links, and sends walls of text back. [PR 126]
