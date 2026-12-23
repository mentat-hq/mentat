# Plan: move mentat from Ollama to llama.cpp's server

**Next issue:** #706 (slices 1 and 2, and the first real run on the person's machine).

The person decided this on Dec 22 2026 and accepted it without a paired benchmark
([decision](../decisions/2026-12-22-llama-cpp-engine.md)). llama-server becomes the default once it works, and Ollama is
removed a few days after that. Until then it is off unless `MENTAT_ENGINE=llamacpp`, or that word is in
`~/.config/mentat/engine`. The person wants to use it on their own machine first, so slice 2 comes in its smallest useful form.

## Shape
- `llm.py` stays the one door to a model. Callers keep the reply shape they know. `llamacpp.py` turns a request into
  `/v1/chat/completions` and the event stream back into that shape.
- One `llama-server` in **router mode** on 127.0.0.1, started by mentat as the person's own user, no sudo. It loads a model
  on first use, keeps several side by side, and frees them when idle. A preset file mentat writes holds each model's flags.
- Models are plain GGUF files from the sources already pinned, in mentat's own folder. Docker Hub's `ai/gemma4:12b-mtp` has
  the drafter as its own file.

## Slices (each its own PR, under 400 lines and 15 files)
1. **Chat adapter** (built, two PRs). `MENTAT_LLAMACPP_API` points at a server someone else started.
2. **The process, for the person's own machine.** `mentat engine status|start|stop` with a llama-server that is already there:
   preset file, private key, three model files. Then the first real run on odin.
   After that, the pinned build: a pinned llama.cpp build with checksums (Linux and WSL: CUDA, Vulkan, CPU; then Windows).
3. **Model store.** Weights, vision file and drafter from Docker Hub or Hugging Face, checksums kept, tool check.
   `mentat models list|remove`.
4. **Callers that skip `llm.py`:** `vision.py`, `sources._has_vision`, `gpuqueue`, the GPU gate, bench runner, triage, rentals.
5. **Doctor, setup, `mentat offline`,** and the Linux, WSL and Windows installers.
6. **VS Code panel:** model menu, status, unload and remove through the `mentat` command instead of `ollama`, plus the UI
   test fakes. Live reading and drafting progress needs a mockup first if it looks different.
7. **Real run on odin, then the default flips:** a chat, a worker task, a model change, the reviewer, and the panel in real
   VS Code. The PR says the score wasn't measured and links the decision.
8. **Remove Ollama** a few days later: `ollama.py`, Modelfiles, the "Ollama library" source, systemd settings, words in docs and UI.

## Rules for the server (slice 2)
- Flags: `--host 127.0.0.1 --offline --no-ui --cors-origins localhost --api-key-file` (file readable by the user only).
  The default lets any website open in a browser call the server.
- Start it without the caller's `LLAMA_ARG_*` variables: they can change the address or turn on its own file and shell tools.
- Never pass `--tools`, `--agent`, `--mcp-*`, `--props`, `--media-path` or `--slot-save-path`.
- The router's child servers listen on free local ports without a key, so doctor checks those too.
- Every preset pins `c`, `parallel = 1`, `n-gpu-layers`, `fit = off` and `cache-ram`. Left alone, the server shrinks the
  context to fit, opens four slots and takes up to 8 GB of RAM.
- Every preset has `alias = <mentat's name>`: the server rewrites `qwen3.5:0.8b` to `qwen3.5:8B`, reading it as a quantization.
- KV cache stays q8_0. `cache-type` can go in a preset later, and is not worth a slice now.

## Improvements
From the start: the drafter, the kept prompt cache, live progress, exact token counts, JSON replies for the reviewer,
grammar-held tool calls (part of the server, no clean off switch).

Designed for, built later, each with its own setting that is off: branched tries, strict reviewer verdicts (`json_schema`), a
thinking limit (`thinking_budget_tokens`), exact counts before sending, token odds, guessing ahead from file text
(`ngram-mod`), adapters, steering vectors, a q4_0 cache.

Left out: the disk cache (experimental), the server's own tools, web page and downloads (security), context shift (drops text silently).

## Tested on Dec 22-23 (CPU, llama.cpp 5c9cd37)
- gemma-4 E2B with its drafter: tool call, tool result, thinking, JSON reply. The server accepted 67-80% of drafted tokens.
- Qwen3.5 0.8B, one slot: a 9.7k-token prompt was reused (9,692 cached) after another chat had run in between.
- gemma 3 270M, three slots: `n=3` read a 2,199-token prompt once and gave three answers, without `--swa-full`. A second request
  reused the first one's prompt. So branching works with a sliding window. Not tested on gemma4:12b.
- A prompt that is too long is refused with its token count, the same as mentat handles today.

**Not tested yet:** gemma4:12b itself, any GPU, speed next to Ollama, worker and reviewer together on 16 GB, images, Windows, and
the prompt cache after mentat shortens old messages (a sliding-window model can then have to read the whole prompt again).
