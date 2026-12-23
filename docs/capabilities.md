# CLI and UI parity

Anything a user can do in mentat's CLI must also be possible in the VS Code UI, and the other way round.
`src/mentat/capabilities.json` lists each capability with its `cli` and `ui` side. `tests/test_capabilities.py`
fails when a CLI flag, slash command, package.json command or setting, or panel event has no row, or a row names
something that is gone. A one-sided row needs `exempt` (`cli-only`, `ui-only`) and a `reason`.

- `backlog` rows are known gaps (audit: issue 415). The test freezes the list: close one by building the other side and
  dropping `exempt`; adding one fails CI.
- Rows may repeat a name. `key:` claims are named terminal keys. Not covered: positional forms, `MENTAT_*` env vars.
- Names only, not behaviour.

## Closing the gaps

File the next one as its own issue, in this order:
1. Settings the CLI has and the UI lacks: context, temperature, seed, hardware, working memory, code map.
2. CLI commands for UI-only state: chat history (list, pick, delete), SSH hosts (list, set rule), pins and notes, rules
   (list, revoke).
3. UI for `doctor` (including its warning when other machines can reach Ollama) and `offline`.
4. Undecided: do steer, retry and checkpoint restore get a CLI form, or are they UI-only?
