# Small CLI issues: 536, 463, 685 (Dec 22 2026, Claude)
Done: #536, the terminal chat shows `⠋ thinking · 12s` in quiet stretches (`src/mentat/working.py`).
- `agent.py` is now exactly at its line ceiling (3403), so the next change there has to move code out first.
- Known limits: pressing Enter during a run leaves one old `thinking` row above. `--orchestrator` in a terminal has
  no line yet. The sandworm bar is part of #570.
Next: #463 (doctor warns when Ollama listens beyond this machine), then #685 (count condensing).
