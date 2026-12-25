# Settings: a box over the panel

One page in the panel's own document (`ui/src/panel/views/Settings.tsx`, `ui/src/settings/`, `media/settings.css` under
`#settingsPage`), at every width. `settings/panel.js` answers its messages through the chat's webview. The person picked the box
and one plain list per section on Dec 24 2026. mentat's Settings icon is sliders, so the gear only means VS Code.

- **Size.** 700 x 560 px, or the tab less 16 px. What grows comes last in a space of one height, so nothing scrolls or moves.
- **Place.** The middle of VS Code's window when mentat stands alone and reaches that far (`ui/src/shared/place.ts` learns the
  place from the mouse), else the middle of mentat's tab.
- **Small.** Under 560 px wide the section names stand in one row on top. Under 600 px high the rail preview goes and 3 pull
  requests show, under 520 two lines of commands. Under 290 x 426 it keeps that layout and is drawn smaller.

## Must hold (recipe steps)
- Back or X, Esc and a click beside the box return to the same chat, scroll position, typed text, run and page beside it.
- Esc in Settings never stops a run (`escFor`). In an open dropdown it only closes the dropdown, and in a half-typed field it
  brings the saved value back.
- An approval that arrives during Settings puts a dot on Back, or "Needs you" beside the box's X.
- No section scrolls from 300 px up at 720 px height, also with 40 allowed commands.

Recipes: settings-inside, settings-narrow, real/settings-resize, real/settings-*.
