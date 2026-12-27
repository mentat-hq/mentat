# mentat's own page, `mentat web` (2026-12-27, Claude)
The page replaces the VS Code extension in one release, with no way back. The plan is the project's document "mentat without the
VS Code extension". Three pull requests: the app (screens, settings, files, projects), then start, install and checks, then the
extension's code is deleted. Then the release, then `takeout.py` goes.
Behind the page: `web.py` (the server), `webhost.py` (runs `mentat --json`, decides what the page may ask) and its parts
`webprojects.py`, `websettings.py`, `webengine.py`, `webfiles.py`, `webnotify.py`. `starter.py`: icon, start with the computer, own
window. `takeout.py`: moves what only VS Code has, then takes the extension out.
Rules to keep, each with a test in `tests/test_web*.py` or `scripts/uicheck/page.mjs`:
- 127.0.0.1 only; the exact name, origin and key on every route; other accounts are refused.
- A new random `.localhost` name at each start: on a fixed address another program could leave a service worker behind.
- The address opens the page once, within 2 minutes. The key lives in the tab.
- `webhost._from_page` names what may reach the agent. Add to it field by field.
- What the page stores in the browser is gone at the next start, so state has to be saved by mentat (`webstate.py`).
- Tests never reach the real VS Code, notifications or services: `tests/conftest.py` takes them away.
Checks: `node scripts/uicheck/page.mjs` (9 s, fake model); `scripts/switch_check.py OLD NEW` (the whole switch in a made-up home,
10 s); from Windows into WSL `.github/workflows/wsl-page.yml`.
