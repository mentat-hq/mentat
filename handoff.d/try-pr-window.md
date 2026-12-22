# Try a PR window (#320)

- The "mentat dev" window opens on its own demo project (`mentat-dev-demo`, beside the dev folder), never the prod workspace or `~/mentat-demo`.
- Offline mode gates list, install and the dev window's update. `offline.is_on()` also asks systemd, for machines where sudo needs a password.
- An already open dev window reloads when it comes forward and `state.json` names another build (extension.js `reloadOnNewBuild`).
