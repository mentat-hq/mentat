# mentat's own page, `mentat web` (2026-12-26, Claude)
First of about 8 pull requests that end with the VS Code extension removed. The plan is the project's document "mentat without the
VS Code extension". The extension gets bug fixes only and stays until the page does the same work.
Here: `src/mentat/web.py` (the server), `webhost.py` (runs `mentat --json`, decides what the page may ask), `page/` (what stands in for
VS Code in the browser). The page shows the panel's own files.
Rules to keep, each with a test in `tests/test_web.py`, `tests/test_webhost.py` or `scripts/uicheck/page.mjs`:
- 127.0.0.1 only; the exact name, origin and key on every route; other accounts are refused.
- A new random `.localhost` name at each start: on a fixed address another program could leave a service worker behind.
- The address opens the page once, within 2 minutes. The key lives in the tab.
- `webhost._from_page` names what may reach the agent. Add to it field by field.
- What the page stores in the browser is gone at the next start, so state has to be saved by mentat.
Check: `node scripts/uicheck/page.mjs` (9 s, fake model). From Windows into WSL: `.github/workflows/wsl-page.yml`.
Next: settings, saved state, "Open in my editor" and the picture checks in a browser.
