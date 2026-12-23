# Rules, attribution & workflow

- **Built-in rules (`~/.config/mentat/rules.md`):** `mentat` ships with built-in engineering rules (`DEFAULT_RULES`: git hygiene, never ignore warnings, test before claiming done, stay in scope). Edit or reset them anytime from **mentat menu → Rules...**; saving reloads them automatically. Project-level `.mentat/rules.md` and `AGENTS.md` are also loaded automatically.
- **Attribution (`mentat.attribution`):** On by default (`--no-attribution` to disable). Commits made by `mentat` include a `Co-Authored-By: mentat (<model>) <mentat@local>` trailer, and PR descriptions end with `Generated with mentat · <model> · offline`.
- **PR-only `main`:** `main` is protected — all changes go through a branch (`<agent>/<topic>`) and a pull request with green CI (`pytest`, `node --check`, `webcheck.mjs`, `uicheck`).
