# Plan: move mentat from Ollama to llama.cpp's server

**Done** on Dec 23 2026 (issue #706): llama.cpp is mentat's only engine. This page stays as the record of the plan, so it
speaks of Ollama as it was then.

The person decided this on Dec 22 2026 and accepted it without a paired benchmark
([decision](../decisions/2026-12-22-llama-cpp-engine.md)). The person wants to use it on their own machine first, so slice 2 comes in its smallest useful form.

## Shape
- `llm.py` stays the one door to a model. Callers keep the reply shape they know. `llamacpp.py` turns a request into
  `/v1/chat/completions` and the event stream back into that shape.
- One `llama-server` in **router mode** on 127.0.0.1, started by mentat as the person's own user, no sudo. It loads a model
  on first use, keeps several side by side, and frees them when idle. A preset file mentat writes holds each model's flags.
- Models are plain GGUF files from the sources already pinned, in mentat's own folder. Docker Hub's `ai/gemma4:12b-mtp` has
  the drafter as its own file.

## Slices (each its own PR, under 400 lines and 15 files)
On Dec 23 the person decided to remove Ollama without a waiting period, so problems show up early. The order keeps every step usable:

1. Chat, the server process, turns on the GPU, model list and unload (merged). GPU test on a 16 GB card passed.
2. **`mentat engine install` and `mentat engine get MODEL`:** the pinned build, and weights, vision file and drafter with checksums.
   Then the person's own mentat switches, and Ollama goes from their machine once pasted images work there.
3. **Callers that skip `llm.py`:** `vision.py`, `sources._has_vision`, `gpuqueue`, model checks in `cli.py`.
4. **Doctor, setup and `mentat offline`** for llama.cpp. `mentat setup` runs `engine install` and `engine get`.
5. **VS Code panel:** model menu, status, unload and remove through `mentat engine`, plus the UI test fakes.
6. **Installers** for Linux, WSL and Windows.
7. **The default flips.** The PR says the score wasn't measured and links the decision.
8. **Remove Ollama:** `ollama.py`, Modelfiles, the "Ollama library" source, systemd settings, the GPU gate, words in docs and UI.

The bench runner, rentals and triage move in a separate lane (issue 706) and use the same two commands. Slice 8 waits for it.

## Rules for the server (slice 2)
- Flags: `--host 127.0.0.1 --offline --no-ui --cors-origins localhost --api-key-file` (file readable by the user only).
  The default lets any website open in a browser call the server.
- Start it without the caller's `LLAMA_ARG_*` variables: they can change the address or turn on its own file and shell tools.
- Never pass `--tools`, `--agent`, `--mcp-*`, `--props`, `--media-path` or `--slot-save-path`.
- The router's child servers listen on free local ports. They get the key through `LLAMA_API_KEY` in the server's environment,
  and doctor checks that each loaded model refuses a call without it.
- Every preset pins `c`, `parallel` (1, or 2 on 16 GB cards: the conductor has its own slot of 6k, which it uses only while a
  worker runs, so it answers meanwhile), `n-gpu-layers`, `fit = off` and `cache-ram`. Left alone, the server shrinks the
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
