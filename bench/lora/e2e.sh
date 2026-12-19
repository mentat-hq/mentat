#!/usr/bin/env bash
# End-to-end LoRA route on a clean machine (#400): pull the pinned ai/ base and our adapter from Docker Hub,
# merge, requantize with Ollama's own llama-quantize, load in Ollama, and check the adapter works.
# Needs: curl, python3, uv, zstd (only if Ollama isn't installed). CPU is enough for the 0.6B test pair.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=${WORK:-$(mktemp -d)}
mkdir -p "$WORK"
BASE_REPO=${BASE_REPO:-ai/qwen3}
BASE_REF=${BASE_REF:-sha256:34d2ca5e0ab03487bd1883013f2aca671fc5440dfa6dbacf9e439ef677ca0626}  # ai/qwen3:0.6b Q4_K_M
ADAPTER_REPO=${ADAPTER_REPO:-reshdesu/lora-test-qwen3-0.6b-sql}
ADAPTER_REF=${ADAPTER_REF:-sha256:014bc6918b5ecec4abc10e75e6128d679370f2cfd3b3d076cfd9c4642073010d}
TEMPLATE=${TEMPLATE:-$HERE/templates/qwen3.template}  # or RENDERER=<name> for models Ollama renders in Go
OLLAMA_VERSION=${OLLAMA_VERSION:-0.40.22}
OLLAMA_SHA256=${OLLAMA_SHA256:-6145ff43ff5238ad5ff4ddec271f45ab87e6f068dd6be8c288b95417e78c4bc2}  # its linux-amd64 .tar.zst
PY=(uv run -q -p 3.12 --no-project --with gguf==0.19.0 --with numpy==2.5.3 python)
QUANT=${QUANT:-Q4_K_M}
export OLLAMA_HOST=${OLLAMA_HOST:-127.0.0.1:11439}
t0=$(date +%s)
step() { echo "== [$(( $(date +%s) - t0 ))s] $*"; }

if [ -n "${OLLAMA_BIN:-}" ]; then :
elif command -v ollama >/dev/null && [ -z "${FRESH_OLLAMA:-}" ]; then OLLAMA_BIN=$(command -v ollama)
else
  step "download Ollama $OLLAMA_VERSION"
  mkdir -p "$WORK/ollama"
  curl -fsSL -o "$WORK/ollama.tar.zst" \
    "https://github.com/ollama/ollama/releases/download/v$OLLAMA_VERSION/ollama-linux-amd64.tar.zst"
  echo "$OLLAMA_SHA256  $WORK/ollama.tar.zst" | sha256sum -c --quiet || { echo "Ollama download checksum mismatch"; exit 2; }
  zstd -dc "$WORK/ollama.tar.zst" | tar -x -C "$WORK/ollama" --exclude='lib/ollama/cuda*' --exclude='lib/ollama/rocm*'
  rm -f "$WORK/ollama.tar.zst"
  OLLAMA_BIN=$WORK/ollama/bin/ollama
fi
LIB=$(dirname "$(dirname "$(readlink -f "$OLLAMA_BIN")")")/lib/ollama
QUANTIZE=$LIB/llama-quantize
[ -x "$QUANTIZE" ] || { echo "no llama-quantize in $LIB (this Ollama build doesn't ship it)"; exit 2; }
"$OLLAMA_BIN" --version 2>/dev/null | tail -1 || true

step "start a private Ollama on $OLLAMA_HOST"
OLLAMA_MODELS=$WORK/models "$OLLAMA_BIN" serve >"$WORK/ollama.log" 2>&1 &
SERVE=$!
trap 'kill $SERVE 2>/dev/null || true' EXIT
for _ in $(seq 60); do curl -fs "http://$OLLAMA_HOST/api/version" >/dev/null && break; sleep 1; done

step "pull base $BASE_REPO@$BASE_REF"
python3 -I "$HERE/oci.py" pull "$BASE_REPO" "$BASE_REF" "$WORK/base"
step "pull adapter $ADAPTER_REPO@$ADAPTER_REF"
python3 -I "$HERE/oci.py" pull "$ADAPTER_REPO" "$ADAPTER_REF" "$WORK/adapter"
BASE_GGUF=$(ls "$WORK"/base/*.gguf | grep -v -i mmproj | head -1)  # a vision base also has a projector GGUF
pinned=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["config"]["base"])' "$WORK/adapter/oci-config.json")
case "$pinned" in
  *"$BASE_REPO"*"@$BASE_REF") echo "adapter was built for $pinned" ;;
  *) echo "adapter was built for $pinned, not $BASE_REPO@$BASE_REF"; exit 2 ;;
esac

step "merge selftest"
"${PY[@]}" "$HERE/merge.py" --selftest

step "merge"
"${PY[@]}" "$HERE/merge.py" "$BASE_GGUF" "$WORK/adapter/adapter.gguf" \
  "$WORK/merged-mix.gguf"
step "requantize to $QUANT with Ollama's llama-quantize"
LD_LIBRARY_PATH=$LIB "$QUANTIZE" --allow-requantize "$WORK/merged-mix.gguf" "$WORK/merged-q.gguf" "$QUANT" \
  >"$WORK/quantize.log" 2>&1 || { tail -20 "$WORK/quantize.log"; exit 1; }
grep -E "quant size" "$WORK/quantize.log" || true
rm -f "$WORK/merged-mix.gguf"
step "restore untouched tensors from the base"
"${PY[@]}" "$HERE/merge.py" --restore "$BASE_GGUF" "$WORK/adapter/adapter.gguf" "$WORK/merged-q.gguf" "$WORK/merged.gguf"
rm -f "$WORK/merged-q.gguf"
step "verify: tensors the adapter doesn't touch are unchanged"
"${PY[@]}" "$HERE/merge.py" --verify "$BASE_GGUF" "$WORK/adapter/adapter.gguf" "$WORK/merged.gguf"

modelfile() {  # $1 = gguf
  echo "FROM $1"
  if [ -n "${RENDERER:-}" ]; then echo "RENDERER $RENDERER"; echo "PARSER $RENDERER"
  else echo 'TEMPLATE """'; cat "$TEMPLATE"; echo '"""'
       echo 'PARAMETER stop "<|im_start|>"'; echo 'PARAMETER stop "<|im_end|>"'; fi
  echo "PARAMETER temperature 0"
}
step "create models in Ollama"
modelfile "$BASE_GGUF" >"$WORK/mf-base"; modelfile "$WORK/merged.gguf" >"$WORK/mf-lora"
"$OLLAMA_BIN" create lora-e2e-base -f "$WORK/mf-base" >/dev/null
"$OLLAMA_BIN" create lora-e2e-lora -f "$WORK/mf-lora" >/dev/null

step "check: answers change, tool calls still parse"
python3 -I "$HERE/check.py" lora-e2e-base lora-e2e-lora --out "$WORK/check.json"
step "done; results in $WORK/check.json"
