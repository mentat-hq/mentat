# Starting mentat without VS Code (2026-12-26, Claude)
`src/mentat/starter.py`: the entry in the app menu (Linux) or the Start menu (Windows, made from inside WSL), the systemd user
service, the page's own window, and who has a port. cli.py's setup, update, doctor and uninstall call it.
- The page's one-time address never goes on a command line in Linux: `_Once` hands it to a browser of this account, once. A file
  that forwards doesn't work: the browser then calls the visit cross-site, and web.Door refuses it.
- `ask()` looks for the socket before it makes a `web.Bell`: a Bell takes the lock for a moment, and a starting page would give up.
- The window's name on X11 is `127.0.0.1__mentat` (StartupWMClass). On Wayland it is another one: untested.
- `mentat update --ext-only` is what older versions run after an update, so the name stays.
- `starter.renew()` is an update's last step, and may run below the page it ends: it waits for nothing after that. It sees
  that no run is going on when the page has no agent left: an idle one ends by itself once the update has written its stamp.
- WSL ends a Linux that no Windows program uses. So `mentat web --app` stays in there (`starter.stay`) while the page runs.
- The unit's PATH is the first terminal's, without venvs and projects, and later updates keep it.
Tried for real: Chromium's window, `systemd --user` (start, kill -9, off, uninstall), the offline bundle with uv and pip.
Not tried: anything on Windows (`scripts/wsl_start_check.ps1` is for that), Firefox, lingering at a real boot.
