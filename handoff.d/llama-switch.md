# llama.cpp switch: where it stands (Dec 23 2026)

Issue #706. Plan: `docs/plans/llama-server.md`. The person decided: llama.cpp replaces Ollama, no benchmark first, no waiting period.

Landed as small PRs: the engine and its download, memory caps, setup/doctor/update, the bench's own engine choice (729), screenshots (735),
the remaining Ollama callers, the panel's model menu, offline and uninstall, and last the default. #706 lists what is merged.

## On odin
The person's mentat runs on llama.cpp: 52-78 tokens per second, 2.4 GB of GPU memory free with everything loaded.
Way back: `mentat engine use ollama`, `mentat engine stop`, reload the window.

## Next: remove Ollama from odin (approved: "Remove all of it")
Only after pasted screenshots work with gemma4:12b. About 33 GB: program and libraries, service, `ollama` user and group, 30.4 GB of models,
four drop-ins, and mentat's own GPU gate service. Zed, marimo and Cline there point to Ollama and lose it; the person knows. Needs their sudo password.

## Then
Delete Ollama from the code, after the bench lane has moved.
