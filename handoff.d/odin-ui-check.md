# UI pieces: what is left (Dec 22 2026, 10 PM ET, claude)

On main: slim input (#705), Up arrow (#703).

Order, one PR at a time, each armed:
1. #727 live line + message bar: open and armed. Red on pictures? Look at them, then `approve.mjs RECIPE/SHOT`.
2. Logo (#679) + still new chat screen: `claude/logo-679-1797981888`, no PR yet. All pieces are in it. Passed odin in
   dark, light and `--my-profile` (welcome-still, clear-send, logo-plays, logo-fade, starters, incognito-history).
   After #727: merge main in, approve `incognito-history/clear-armed` (the list keeps its height when a chat is deleted),
   open with `Refs #679`.
3. #582 `claude/project-thread-m02hew` and #320 `claude/try-pr-window-320`: both passed odin. Merge main in, open.
4. #156 `claude/rail-edges-156`: merge main in (3 conflicts from the slim input), then its odin check.
5. Push `claude/recovered-ui-mockups` (only on odin, 93ac7bf). Redraw #293, #301 and #570 with the slim input.
6. Small PR: pictures say which commit they show.

Learned:
- Nothing may jump (the person, Dec 22). Measure over time: see `live-still` and `welcome-still`.
- `real/` recipes (context-pane, ssh-activity) are drawn only by CI's real VS Code: check those pictures too.
- Give each fidelity.mjs run its own `--out` when running several.
- `stall-bar` fails on odin while another job uses the GPU. That is by design.
- Review points still open for the logo: a CSS fallback if panel.js throws (`body.boot`), the page's own model name first,
  and no `chats: true` for slash commands.
