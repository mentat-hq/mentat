# One settings file for the terminal and the page

- `src/mentat/settings.py` owns `~/.config/mentat/settings.json`. `mentat config`, `mentat use` and `/config` save there, and the terminal reads it.
- `takeout.py` moves what VS Code had into it once, at the switch.
- A command mentat runs can't change or create the file.
- Known limits: `access.json` is written without `settings.lock`.
