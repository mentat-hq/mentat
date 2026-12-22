# Try a PR window (#320)

- The "mentat dev" window opens on its own demo project (`mentat-dev-demo`, beside the dev folder), never the prod workspace or `~/mentat-demo`.
- Offline mode gates list, install and the dev window's update. `offline.is_on()` also asks systemd, for machines where sudo needs a password.
- Not checked: a real `mentat try REF` install on a desktop with VS Code already running.
