# llama.cpp switch: where it stands (Dec 23 2026)

Issue #706. Plan: `docs/plans/llama-server.md`. The person decided: llama.cpp replaces Ollama, no benchmark first, no waiting period.

## Done
- llama.cpp is the only engine. The code for Ollama as an engine went out in small PRs, #772 to #788.
- `mentat uninstall --ollama` removes Ollama, and `mentat update` offers it once in a terminal. That code stays, for other machines.
- Only models in mentat's own list can be installed. `--models-from` and `--from-hf` are gone.
- Ollama is off the maintainer's PC, and the GPU gate that served it is gone. The panel asks once, like the update (#757).
- The weekly "Model sources" workflow installs each listed model and makes it call a tool.

## Left
- An old `~/.config/mentat/sources.json` does nothing now: only `mentat offline` stops downloads. Its switch in Settings is issue #415.
- Qwen 27B (`qwen3.8:27b-q3`): on Docker Hub, installs with `mentat engine get`. 28 to 46 tokens per second on an RTX 4060 Ti, against 55 to 74 for gemma.
  About 1 GB of GPU memory stays free, the reviewer takes turns with it, and a long chat hasn't been tested. No default changed here.
