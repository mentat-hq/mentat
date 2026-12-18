#!/bin/bash
# Run one GPU job in the queue: wait for Ollama to go idle, then hold ~/.cache/mentat/gpu.lock while CMD runs.
# NAME is what `mentat gpu` and the live page show for it.
#   gpu-run.sh NAME CMD [ARGS...]
[ $# -ge 2 ] || { echo "usage: gpu-run.sh NAME CMD [ARGS...]" >&2; exit 2; }
name=$1; shift
dir=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
"$dir/gpu-wait.sh" "${GPU_IDLE:-90}" "$name"
# Memory guard (Dec 17 freeze): wait until GPU_MIN_FREE_GB (default 6) of RAM is free, up to GPU_MEM_WAIT s (1800).
need=$(( ${GPU_MIN_FREE_GB:-6} * 1048576 )); until_t=$(( $(date +%s) + ${GPU_MEM_WAIT:-1800} )); said=0
while free_kb=$(awk '/^MemAvailable/{print $2}' /proc/meminfo); [ "$free_kb" -lt "$need" ]; do
  [ "$(date +%s)" -gt "$until_t" ] && { echo "gpu-run: gave up on $name, only $((free_kb/1048576)) GB RAM free" >&2; exit 3; }
  [ $(( $(date +%s) - said )) -ge 60 ] && { echo "gpu-run: $name waits, only $((free_kb/1048576)) GB RAM free" >&2; said=$(date +%s); }
  sleep 10
done
exec -a "gpu-job:$name" flock ~/.cache/mentat/gpu.lock "$@"
