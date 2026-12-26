# Small CLI issues: 536, 463, 685 (Dec 22 2026, Claude)
Done: #536, the terminal chat shows `⠋ thinking · 12s` in quiet stretches (now in `src/mentat/termchat.py`).
- `agent.py` is now exactly at its line ceiling (3403), so the next change there has to move code out first.
- Known limits: pressing Enter during a run leaves one old `thinking` row above. `--orchestrator` in a terminal has
  no line yet. The sandworm bar is part of #570.
Done: #463, `mentat doctor` reports a problem when other machines can reach Ollama (`ollama.exposed`). The panel half is
part of the `doctor` row in docs/capabilities.md#closing-the-gaps. Not tried on macOS (`lsof`) or live IPv6.
Done: #685, `python3 scripts/trace_report.py --condensing` counts condensed chats (trace version 4).
Next: once the Dec 22 evals end, run that command on the maintainer's PC (and with `--bench`) and put the numbers in
docs/plans/long-chats.md. The main chat is only counted from version 4 on, so it needs some use first. Then delete this file.
