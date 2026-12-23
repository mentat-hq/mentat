# llama.cpp switch: where it stands (Dec 23 2026)

Issue #706. Plan: `docs/plans/llama-server.md`. The person decided: llama.cpp replaces Ollama, no benchmark first, no waiting period.

## Done
- llama.cpp is the only engine. The code for Ollama as an engine went out in small PRs, #772 to #788.
- `mentat uninstall --ollama` removes Ollama, and `mentat update` offers it once in a terminal. That code stays, for other machines.
- Only models in mentat's own list can be installed. `--models-from` and `--from-hf` are gone.
- The weekly "Model sources" workflow installs each listed model and makes it call a tool.

## Left
- Panel question "Remove Ollama?" (#757): written, needs the real VS Code check on odin. It also fixes the "not streamed by Ollama" text in `media/panel.js`.
- Ollama on odin (approved: "Remove all of it"): the person runs `mentat uninstall --ollama` with their password, once the GPU queue is empty.
  Zed, marimo and Cline there point to Ollama and lose it; the person knows.
- After that, the GPU gate: `gpugate.py`, `scripts/gpu-gate.sh`, `gputurn._free_ollama` and the Ollama part of `gpuqueue.py`.
  They stay until then because an idle Ollama model can still fill odin's GPU.
- Settings' "Model sources" row has little left to choose. Changing it needs a mockup and the person's yes.
- Qwen 27B (`qwen3.8:27b-q3`) on odin: 28 to 49 tokens per second, all on the GPU. Not tested yet: pictures, a reviewer beside it, a bug fix against gemma.
  Then its licence check, the upload to Docker Hub and its preset (built-in MTP plus ngram-mod).
