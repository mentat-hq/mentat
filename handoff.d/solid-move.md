# The panel's move to Solid 2.0

The chat panel, the worker's tab and Settings are written in TSX (`ui/src`) and compiled into three committed files.
panel.js, chatview.js, worker.js and settings.js are gone. How to work in it: docs/code-map.md, `ui/`.

**One pull request, by the person's choice (Dec 23).** It waits for their yes and their `size-exempt` label, then arm it.
Built on main 72c7ad1, which has the model's name in place of the menu (PR 861). It also takes Settings without the
Model sources card (#706).

**Traps**
- Every store change goes through `put()`, from handlers only.
- `render(() => s.x, element)` draws once and never updates; use markup or `watch()`.
- The worker's tab has its own compiled file: a panel view looks up elements that tab doesn't have.
- `post()` sends a plain copy, since VS Code can't send a piece of the store. Only real VS Code shows that.
- Rebuild the compiled files after a merge (`node ui/build.mjs`), never merge them by hand.

**Left for later (Fable's review):** append streamed text instead of redrawing the reply; `content-visibility` for very long
chats; a recipe that times the panel; the finished worker's view stays open beside the chat (the person's wish).
