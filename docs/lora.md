# LoRA adapters: bench proof of the route (#400)

This is bench tooling, not a mentat feature yet. It proves that a small adapter (a few MB) can be hosted on Docker
Hub and combined with a base mentat already pulls from Docker's official `ai/` repos. It has **not** yet been shown
to keep tool calling working on a mentat model: the only Nemotron adapter so far was junk and broke tool calls.

## Decision: users get merged models

The person chose (Dec 19) to host merged, tested models: we merge and evaluate once with this tooling, then push
the full merged GGUF (with LICENSE and NOTICE) to Docker Hub. Users pull one pinned digest, so what was tested is
exactly what runs, and their machine needs no merge step, Python or spare disk. The merge below is our build step.

## Ollama no longer takes `ADAPTER`

Ollama 0.40.22 (checked in `server/create.go`) refuses any LoRA in `ollama create`: "LoRA adapters are no longer
supported". The removal came in ollama/ollama PR 14969 (v0.34.1, Sept 2026, per a downstream report; not checked
in Ollama's own changelog). Models that already carry an adapter still run, with a deprecation warning. So the
bench merges instead:

1. Pull the base by digest from `ai/` (for example `ai/qwen3:0.6b@sha256:34d2…`, a Q4_K_M GGUF).
2. Pull the adapter by digest from Docker Hub: an OCI artifact with the adapter GGUF, LICENSE, NOTICE and README,
   whose config names the base it was built for. `e2e.sh` refuses a base other than that one.
3. `merge.py` adds `alpha/r · B·A` to each 2-D tensor the adapter touches and writes those as Q8_0 (F16 if the
   width isn't a multiple of 32). Adapters on embeddings or the output head, 3-D tensors, DoRA and per-module alpha
   are not supported.
4. Ollama's own `llama-quantize` (in `lib/ollama/` of the Linux build) requantizes to Q4_K_M. It re-picks every
   tensor's type: on nemotron it changed 21 Mamba `ssm_out` tensors the adapter never touched. So `merge.py
   --restore` puts the base's bytes back for every untouched tensor and `--verify` checks that.
5. `ollama create` from the merged GGUF, with the model's usual template (Go `TEMPLATE` or `RENDERER`).

The adapter should be trained on the same weights as the base. Docker's `ai/` repos also publish safetensors
(`ai/qwen3:0.6b-safetensors`, `ai/nemotron-3-nano:4b-safetensors`). That the `ai/` GGUF was made from those exact
safetensors is assumed, not checked.

## Try it

- `bench/lora/e2e.sh`: the whole route on a clean machine. It downloads Ollama (checksum pinned) when asked,
  pulls both artifacts by digest, runs `merge.py --selftest`, then merges, restores, verifies, loads and checks.
  The `lora-e2e` workflow runs it on a GitHub-hosted box.
- `bench/lora/check.py`: passes when answers change on at least half the prompts and the merged model makes a
  well-formed `read_file` call on at least 6 of 8 prompts. `--expect REGEX` adds an adapter-specific signal.
  "Answers changed" only shows the merged weights are in use; `--selftest` is what checks the maths.
- `bench/lora/oci.py push REPO TAG DIR --base REF@sha256:…`: run where `docker login` was done, never on a rental
  box. It refuses without LICENSE and NOTICE. A new Docker Hub repo gets the account's default visibility (public
  on a free account), so create a private repo first for anything trained on project data.
- `bench/lora/junk_lora.py`: a few-step marker-word adapter, for proving a new architecture.

## Measured (Dec 19, CPU box with 4 vCPU and 15 GB, no model loaded)

- Plumbing: the public Apache-2.0 text-to-SQL LoRA by gauravprasadgp on `ai/qwen3:0.6b`
  (`reshdesu/lora-test-qwen3-0.6b-sql`): answers changed on 3 of 4 prompts. Tool calls parsed on 7 of 8 prompts;
  the base scored 4 to 6 across template versions, so n=8 shows "not broken", not "better".
- Nemotron spike: `ai/nemotron-3-nano:4b` (hybrid Mamba and attention) takes a PEFT LoRA on `q/k/v/o_proj`,
  `in_proj` and `up/down_proj`; PEFT refuses Mamba `out_proj` and `conv1d`. llama.cpp converts it (labelled
  `nemotron_h_moe`; every tensor name matches the `nemotron_h` base). 71 tensors were merged across those layer
  types, and the marker word showed in every answer. 18 junk steps took 100 s on CPU.
- The junk adapter broke tool calls (0/8 against the base's 8/8). It was six chat lines with no tools, a high
  learning rate, and Hugging Face's chat template, while Ollama serves with its `nemotron-3-nano` renderer. A real
  adapter must train on tool-call examples rendered the way Ollama serves them.
- Cost on nemotron 4B: merge 62 s and 1.35 GB peak anonymous RAM (3.6 GB RSS counting the memory-mapped base,
  which the OS can drop); requantize 30 s; restore 22 s. Disk at the peak is base 2.9 GB + mix 3.9 GB + quantized
  2.8 GB + final 2.9 GB, plus Ollama's own copy when it imports the model (about 12 GB before clean-up). This is
  extrapolated to the 8 GB laptop, not run there.

## Rules for a real adapter

- Base and adapter pinned by digest; the adapter's config names its base, and the merge refuses any other.
- LICENSE and NOTICE in every adapter artifact.
- Training data stays on odin or a rental box and is scanned for secrets. A trained adapter is pushed, to a
  private repo, only if it beats the baseline (few-shot prompt and tripwires) on held-out data.
