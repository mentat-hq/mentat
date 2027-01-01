# Models and download sources

## Model tiers

| Tier | Model | Download | GPU memory | Context |
|---|---|---|---|---|
| cpu | `qwen3.5:4b` (Vision) | 3.4 GB | 0–6 GB / CPU | 16k |
| small | `qwen3.5:4b` (Vision) | 3.4 GB | 6–9 GB | 16k |
| small+ | `qwen3.5:9b` (Vision) | 6.6 GB | 10–11 GB | 16k |
| medium | `gemma4:12b` (Vision) | 9.6 GB | 12–15 GB | 32k |
| large | `qwen3.8:27b-q3` (Vision) | 14.1 GB | 16 GB+ | 32k, 6k of it for answers while a worker runs |

`auto` (the default) picks the largest tier that fits your GPU. `mentat models` shows what fits your machine and what's downloaded. With `auto`, setup and the chat read the same table (`src/mentat/models.py`), so the model that was downloaded is the one that runs. The name under the chat box says which model runs.

To use another model, set **Model** in mentat's Settings, or run `mentat use NAME`. In a terminal chat, `/model NAME` switches for that chat. Settings can also remove a model or free the GPU (`mentat engine remove NAME`, `mentat engine unload`).

## Where models download from

Docker Hub only. mentat downloads the models it has a copy of there, pinned by digest and checked against Docker Hub's
checksum. `mentat models` lists them, and `mentat use NAME` downloads one and switches to it.

- `qwen3:8b`, `qwen3-coder:30b`, `ornith:9b` and `nemotron-nano-9b-v2` are no longer in the list. Someone who used one
  gets the pick for their computer. `mentat models` shows files of them that are still on disk.
- Other models from ollama.com or Hugging Face don't work with mentat.
- Without internet, copy the models from another computer: see [Offline install](offline.md).
- `scripts/model_sources.py` prints which models are on Docker Hub (run weekly in CI).
