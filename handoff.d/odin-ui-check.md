# Odin check of the UI branches (Dec 22 2026)

Order now: #660, #673, #681/#674, #679, one at a time. Slim input moved ahead of the Up arrow because #673 waited for an OK.

| Issue | Branch | Real VS Code on odin | State |
|---|---|---|---|
| #529 spinner | - | passed | merged (PR 698) |
| #673 Up arrow | `claude/up-arrow-673-1797980802` | passed, dark, light and `--my-profile` | this file ships in its PR |
| #660 slim input | `claude/slim-input-660-main-1797983966` | passed after a fix, all three | needs its PR |
| #681/#674 live line, message bar | `claude/live-line-681-1797981242` | passed, dark, light and `--my-profile` (10 of 10) | needs its PR |
| #679 logo | `claude/logo-679-1797981888` | passed, dark, light and `--my-profile` | needs its PR |

- **Fix made in #660:** a long model name a fraction of a pixel too wide got VS Code's own "…" and a gap before the tag. `fitModel()` now measures fractions.
- **Merges made:** #660 over #681's docs row in docs/mockups.md; #681 over the #529 and #673 code in panel.js (`remember(text)` replaces the old history push).
- **#660's PR:** merge main in, add the `ui-approved` label, quote the PASS lines. Keep `claude/project-thread-9kh583`: approved.json points at its commits.
- **#681's PR:** after #660 merges, run the fidelity gate and approve only the pictures it changes.
- **#673:** Down restores a draft in the terminal too (tried with prompt_toolkit, no test added).
- **Last:** push `claude/recovered-ui-mockups` (93ac7bf, local on odin only). Its 10.0.4.x addresses are samples: odin has no such network or host.
- **Pictures** from the person's own profile, still to be posted to them: odin, `~/.cache/mentat/odin-ui/*-me/`.
- **Worktrees:** `.worktrees/odin-ui`, `odin-logo`, `odin-up`. Remove once merged.
- **Test fix:** the rental cost test in tests/test_vast_plan.py read odin's real Vast rate-limit cache and blocked every push here. It no longer does.
- **#673 pictures:** the person OK'd updating the saved `prompt-recall` pictures (Dec 23 00:01 UTC). Their old reference was the Dec 18 commit, from before #294 recoloured the turn dots.
- **Pictures for the person** come from one build with every approved piece (their rule, Dec 22). The logo branch has them all.
- **Redraw** the #293, #301 and #570 mockups that still show the old input, with the slim one, before anyone builds them.
- **After the merges:** a small PR so vscode-real-check.mjs records which build a picture came from, and docs/real-vscode-testing.md states the one-build rule.
- **Pushing from odin:** don't export TMPDIR under ~/.cache for `git push`: six tests fail with it.
