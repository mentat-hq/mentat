# Spike: inspect-ai for mentat's evals (#418, Dec 19)

Question: should the reviewer eval and the triage gym use [inspect-ai](https://inspect.aisi.org.uk) instead of our own
scoring? Spiked on the reviewer verdict eval (`bench/selfhost/review_eval.py --run`). The spike is
`bench/inspect_spike/review_task.py` (about 45 lines, `sample_cases.json` is a 4-case demo). It is not a dependency of mentat.

## What I checked
`inspect-ai` 0.3.298 plus `openai`, `inspect eval bench/inspect_spike/review_task.py --model ollama/<model> --epochs 2`.
The same cases, the same prompt (`reviewer.PROMPT`) and the same verdict parser (`reviewer.parse`) as the custom eval.
**Caveat: there is no GPU or Ollama in the cloud container, so I ran it against a small fake OpenAI-compatible server
standing in for Ollama.** That proves the plumbing and the scorer, not model behaviour, speed or the Ollama specifics.

## Compared with our custom scoring
| | custom (`review_eval.py`) | inspect-ai |
|---|---|---|
| repeats and spread | `--repeat N`, we print each run | `--epochs N`, mean and standard error per metric for free |
| per-label metrics (bad caught, good flagged) | hand-written table | one scorer (15 lines), reported with stderr |
| logs | JSON per model/run, `summary.md` | one log per eval, `inspect view` browser (each sample, prompt, output, score) |
| model switching | our Ollama calls | `--model ollama/NAME`, any provider, retries and connection limits built in |
| Ollama specifics (`num_ctx` 32k, `keep_alive`, `think:false`, `format:json`) | exact, via `llm.body` | goes through Ollama's OpenAI-compatible endpoint; I believe that endpoint ignores a per-request `num_ctx`, which is the silent-truncation trap behind `context-overflow-guard` (not tested here, needs a real Ollama) |
| "gemma stayed loaded" swap count | measured | not measured (outside the model call) |
| stage two (worker fix-up, then the task's own check) | `--fixup`, a full mentat run per case | not a model call: would be a custom solver around the mentat CLI, so no gain |
| weight | stdlib | about 100 packages |

## Verdict
**Don't migrate; don't adopt for the existing evals.** The custom eval is about 70 lines for the verdict stage and
already matches the Ollama settings that matter (context size, keep-alive, the gemma-beside-it swap), which inspect
can't express through its Ollama provider. Stage two and the self-host benchmark are agent runs, which it doesn't help with.
**Revisit** if we start a new single-turn eval (more reviewer or triage models, many epochs) and want the viewer and
error bars without writing them: then run it on a rental with `OLLAMA_CONTEXT_LENGTH` set on the server, and first
confirm with a real Ollama that the context size takes effect. Until then the spike file stays as the starting point.

## Re-run
```
uv venv /tmp/i && uv pip install --python /tmp/i inspect-ai openai
OLLAMA_BASE_URL=http://127.0.0.1:11434/v1 /tmp/i/bin/inspect eval bench/inspect_spike/review_task.py --model ollama/nemotron-3-nano:4b --epochs 3
```
Build real cases first with `python3 bench/selfhost/review_eval.py --build DIR` and set `INSPECT_CASES=DIR/cases.json`.
