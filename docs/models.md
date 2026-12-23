# Models and download sources

## Model tiers

| Tier | Model | Download | GPU memory | Context |
|---|---|---|---|---|
| cpu | `qwen3.5:4b` (Vision) | 3.4 GB | 0–6 GB / CPU | 16k |
| small | `qwen3:8b` (`--vision`: `qwen3.5:9b`, 6.6 GB) | 5.2 GB | 6–12 GB | 16k |
| medium | `gemma4:12b` (Vision) | 9.6 GB | 12–15 GB | 32k |
| large | `qwen3.8:27b-q3` (Vision) | 14.1 GB | 16 GB+ | 32k |

`auto` (the default) picks the largest tier that fits your GPU. `mentat models` shows what fits your machine and what's downloaded. The name under the chat box says which model runs.

To use another model, set **Model** in mentat's Settings, or run `mentat use NAME`. In a terminal chat, `/model NAME` switches for that chat. Settings can also remove a model or free the GPU (`mentat engine remove NAME`, `mentat engine unload`).

## Where models download from

Docker Hub only. mentat downloads the models it has a copy of there, pinned by digest and checked against Docker Hub's
checksum. `mentat models` lists them, and `mentat use NAME` downloads one and switches to it.

- Other models from ollama.com or Hugging Face don't work with mentat.
- `mentat sources off docker` stops all model downloads, `mentat sources on docker` allows them again.
- `scripts/model_sources.py` prints which models are on Docker Hub (run weekly in CI).
