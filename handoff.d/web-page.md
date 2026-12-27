# mentat's own page, `mentat web` (2026-12-27, Claude)
The page replaced the VS Code extension in 0.2.1173, with no way back. That release moved what VS Code had and took the extension
out; the code for it (`takeout.py`, `vscode.py`) went in the release after it. A computer still on an older version with the
extension installs 0.2.1173 first.
Behind the page: `web.py` (the server), `webhost.py` (runs `mentat --json`, decides what the page may ask) and its parts
`webprojects.py`, `websettings.py`, `webengine.py`, `webfiles.py`, `webnotify.py`. `starter.py`: icon, start with the computer, own window.
Rules to keep, each with a test in `tests/test_web*.py` or `scripts/uicheck/page.mjs`:
- 127.0.0.1 only; the exact name, origin and key on every route; other accounts are refused.
- A new random `.localhost` name at each start: on a fixed address another program could leave a service worker behind.
- The address opens the page once, within 2 minutes. The key lives in the tab.
- `webhost._from_page` names what may reach the agent. Add to it field by field.
- What the page stores in the browser is gone at the next start, so state has to be saved by mentat (`webstate.py`).
- Tests never reach real notifications or services: `tests/conftest.py` takes them away.
Checks: `node scripts/uicheck/page.mjs` (9 s, fake model); `scripts/update_check.py OLD NEW` (an update in a made-up home,
10 s); from Windows into WSL `.github/workflows/wsl-page.yml`.
