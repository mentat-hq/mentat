# Odin check of the UI branches (Dec 22 2026)

All passed in real VS Code on odin, dark, light and `--my-profile`. Merge one at a time, in this order:

1. #529 spinner: merged (PR 698)
2. #660 slim input: PR 705
3. #673 Up arrow: PR 703, holds this file
4. #681/#674 live line, message bar: `claude/live-line-681-1797981242`, needs fidelity approvals and its PR
5. #679 logo: `claude/logo-679-1797981888`, the build with every piece, needs its PR
6. #582, #320, #156: odin checks not run, commands on each issue

- Then push `claude/recovered-ui-mockups` (93ac7bf, only on odin). Its 10.0.4.x addresses are samples. Redraw #293, #301, #570 with the slim input.
- Then a small PR: vscode-real-check.mjs records which build a picture came from.
- Pictures for the person come from one build with every approved piece (their rule).
- `git push` on odin: leave TMPDIR unset, or six tests fail.
