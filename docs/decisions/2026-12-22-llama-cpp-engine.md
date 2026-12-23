# Move from Ollama to llama.cpp (developer's choice)

Date: 2026-12-22

**Decision:** llama.cpp's own server becomes mentat's engine. The developer accepted it without a paired benchmark ("let us skip the test we accept it", "mark it as dev choice"). This is an exception to [switches earn ON via paired runs](2026-12-20-switches-default-off.md), for this one change only. It becomes the default as soon as it works: CI, plus a real run with gemma4:12b and the reviewer, and the panel in real VS Code.

**Why:** several tries branched from one cached start, stricter tool calls, and later steering and adapters. Ollama offers none of these.

**Expected gains (Fable's opinion, not measured):**
- Live progress while the model reads and while it drafts a tool call.
- Exact token and cache counts.
- Later: several tries branched from one cached start. Untested on gemma, and picking the right try is unsolved.
- Tool calls held to a fixed shape. A small effect.
- Setup without sudo, once the installer part lands.
- Speed: about the same.

**Expected costs:**
- mentat has to handle downloads, builds for each system, updates and fitting models into memory.
- `mentat offline` needs a new way to block the internet: there is no separate `ollama` user any more.
- Branched tries will probably use more memory (a guess).

**Baseline:** 27 of 75 (Dec 22) was measured on Ollama. The next benchmark on llama.cpp is the new baseline. A change between the two can't be put down to the engine alone.

**Done:** the default since Dec 23. No score was measured, as decided above. Checked instead: chat, a worker task with the reviewer, and a chat in the panel on the developer's PC.

**Going back:** `MENTAT_ENGINE=ollama`, until Ollama is removed. Changed on Dec 23: the developer wants no waiting period ("just remove it please", "yes do it so we can catch issues"), so Ollama goes as soon as downloads, images and setup work on llama.cpp.

**Links:** [plan](../plans/llama-server.md)
