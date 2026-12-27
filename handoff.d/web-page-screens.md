# The web page's screens (Dec 27 2026)

The second half of `mentat web`: the left side (project, chats, Settings), menus, pickers, the folder browser, files and
changes beside the chat, notices. In `ui/src/app/`, styles in `src/mentat/page/`.

- `ui/src/app/host.ts` is the door: `local()` takes a panel message before mentat sees it, `ask()` waits for the answer with its id.
- Checks: `node scripts/uicheck/run.mjs --page scripts/uicheck/recipes/*.json` (all recipes on the real `mentat web`),
  `scripts/uicheck/page.mjs` (security), `scripts/uicheck/page_use.mjs --shots DIR` (an everyday hour, with pictures).
- `openFile(path, line)` in `Files.tsx` is the only way to open a file: the built-in editor goes there.

Open:
- "Try a PR" is not in the page's Settings yet. Its list (`ui/src/settings/prs.tsx`) lost its checks in settings-inside and
  settings-narrow; put them back with it.
- mentat should answer a `project_trust` that fails (`why`), or the page can't open a project until a reload.
- Search chats: a very long title leaves little room for its date.
- After the extension is gone: `ui/src/panel/notify.ts`, and host.js's `acquireVsCodeApi`.
