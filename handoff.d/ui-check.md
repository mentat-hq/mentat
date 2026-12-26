# UI pieces: what is left (Dec 23 2026, 12:10 AM ET, claude)

On main: slim input (#705), Up arrow (#703), live line + message bar (#727).

Order, one PR at a time, each armed:
2. Logo (#679) + still new chat screen: `claude/logo-679-1797981888`. Main merged, passed on the maintainer's PC in dark, light and
   `--my-profile`, `incognito-history/clear-armed` approved. Next: open with `Refs #679`.
3. #582 `claude/project-thread-m02hew` and #320 `claude/try-pr-window-320`: main merged, both passed on the maintainer's PC again.
4. #156 `claude/rail-edges-156`: main merged, passed on the maintainer's PC.
5. `claude/recovered-ui-mockups` is pushed (93ac7bf). Redraw #293, #301 and #570 with the slim input.
6. Small PR: pictures say which commit they show.

Learned:
- Nothing may jump (the person, Dec 22). Measure over time: see `live-still` and `welcome-still`.
- `real/` recipes (context-pane, ssh-activity) are drawn only by CI's real VS Code: check those pictures too.
- Give each fidelity.mjs run its own `--out` when running several.
- `stall-bar` fails on the maintainer's PC while another job uses the GPU. That is by design.
- `shai-hulud` fails on the maintainer's PC when `/tmp` is RAM: the test folder then sits in `~/.cache`, where Shai-Hulud asks before
  deleting. Run it with `TMPDIR` set to another folder.
