#!/bin/bash
# Run one GPU job in the queue: wait for Ollama to go idle, then hold ~/.cache/mentat/gpu.lock while CMD runs.
# NAME is what `mentat gpu` and the live page show for it.
#   gpu-run.sh NAME CMD [ARGS...]
[ $# -ge 2 ] || { echo "usage: gpu-run.sh NAME CMD [ARGS...]" >&2; exit 2; }
name=$1; shift
dir=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
"$dir/gpu-wait.sh" "${GPU_IDLE:-90}" "$name"
exec -a "gpu-job:$name" flock ~/.cache/mentat/gpu.lock "$@"
