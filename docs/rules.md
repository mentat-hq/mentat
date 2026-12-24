# Rules and attribution

- **Your own rules (`~/.config/mentat/rules.md`):** mentat ships with built-in engineering rules (git hygiene, never ignore
  warnings, test before claiming done, stay in scope). Edit or reset them from **mentat menu → Rules...**; saving reloads them.
- **Project rules:** mentat also reads the first 3000 characters of `.mentat/rules.md` and of `AGENTS.md` in your project. Without an
  `AGENTS.md` it reads `CLAUDE.md`, else `README.md`.
- **Attribution (`mentat.attribution`):** on by default (`--no-attribution` turns it off). Commits made by mentat end with
  `Co-Authored-By: mentat (<model>) <mentat@local>`, and pull request descriptions with `Generated with mentat · <model> · offline`.
