# Models and download sources

## Model tiers

| Tier | Model | Download | GPU memory | Context |
|---|---|---|---|---|
| cpu | `qwen3.5:4b` (Vision) | 3.4 GB | 0–6 GB / CPU | 16k |
| small | `qwen3:8b` (`--vision`: `qwen3.5:9b`, 6.6 GB) | 5.2 GB | 6–12 GB | 16k |
| medium | `gemma4:12b` (Vision) | 9.6 GB | 12–20 GB *(default)* | 32k |
| large | `qwen3-coder:30b` (`--vision`: `gemma4:12b`, 9.6 GB) | 19 GB | 22 GB+ | 32k |

`auto` (the default) picks the largest tier that fits your GPU. `mentat models` shows what fits your machine and what's downloaded. You can also download, switch, or remove models directly from the **Model · Local** popover in VS Code.

## Other models

On llama.cpp, the default engine, mentat downloads the models it has a pinned Docker Hub copy of: `mentat models` lists them.

With Ollama as the engine (`mentat engine use ollama`), any model from [ollama.com/library](https://ollama.com/library) works:
`mentat use qwen3:4b`. Hugging Face GGUF repos too: `mentat use hf.co/<user>/<repo>:Q4_K_M`.
For a local `.gguf` file, create a `Modelfile` containing `FROM ./my-model.gguf`, run
`ollama create my-model -f Modelfile`, then `mentat use my-model`.

## Where models download from

llama.cpp's files come from Docker Hub only. With Ollama, mentat uses the first of these sources that works:

1. **Docker Hub** (Docker's official `ai/` models): the same weights as on ollama.com, pinned by digest and
   checked against Docker Hub's checksum, installed into Ollama with Ollama's own settings for that model.
2. **Ollama library** (ollama.com), if Docker Hub fails or is blocked.
3. **Hugging Face** GGUF, if both are blocked, with the same Ollama settings applied.

Each model installs under its usual name whatever the source, and must call a tool correctly before setup
counts it. Fallbacks are printed as warnings.

- `mentat sources` shows the order. `mentat sources off hf` turns one off, `mentat sources on hf` back on.
- `--models-from docker|ollama|hf` uses only that source for one run.
- `scripts/model_sources.py` prints which models are available where (run weekly in CI).
