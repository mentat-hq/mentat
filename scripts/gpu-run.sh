#!/bin/bash
# Run one GPU job in the queue: wait for Ollama to go idle, then hold ~/.cache/mentat/gpu.lock while CMD runs.
# NAME is what `mentat gpu` and the live page show for it.
#   gpu-run.sh NAME CMD [ARGS...]
[ $# -ge 2 ] || { echo "usage: gpu-run.sh NAME CMD [ARGS...]" >&2; exit 2; }
# Its own systemd scope, so systemd-oomd can stop the job without the app that started it (Dec 23), or the reverse.
if [ -z "${MENTAT_OWN_SCOPE:-}" ] && systemd-run --user --scope --quiet --collect true 2>/dev/null; then
  export MENTAT_OWN_SCOPE=1
  exec systemd-run --user --scope --quiet --collect -- bash "$(readlink -f "$0")" "$@"
fi
name=$1; shift
# A job runs on this machine's engine; the benchmarks choose theirs themselves.
dir=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
"$dir/gpu-wait.sh" "${GPU_IDLE:-90}" "$name"
# Memory guard (Dec 17 freeze): wait until GPU_MIN_FREE_GB (default 6) of RAM is free, up to GPU_MEM_WAIT s (1800).
need=$(( ${GPU_MIN_FREE_GB:-6} * 1048576 )); until_t=$(( $(date +%s) + ${GPU_MEM_WAIT:-1800} )); said=0
while free_kb=$(awk '/^MemAvailable/{print $2}' /proc/meminfo); [ "$free_kb" -lt "$need" ]; do
  [ "$(date +%s)" -gt "$until_t" ] && { echo "gpu-run: gave up on $name, only $((free_kb/1048576)) GB RAM free" >&2; exit 3; }
  [ $(( $(date +%s) - said )) -ge 60 ] && { echo "gpu-run: $name waits, only $((free_kb/1048576)) GB RAM free" >&2; said=$(date +%s); }
  sleep 10
done
# Memory watch (Dec 18 freeze): the guard above only looks once, at the start. The engine's caches then grew by
# gigabytes mid-job and the PC froze. So a watcher stays beside the job: when free RAM is under GPU_STOP_FREE_GB
# (default 2) on two samples 5 s apart, it stops the job and unloads the models, and says so in gpu-run.log.
# The exec below keeps this shell's pid, so $$ is the flock that holds the lock for the job.
job=$$; stop_kb=$(( ${GPU_STOP_FREE_GB:-2} * 1048576 )); log=~/.cache/mentat/gpu-run.log
(
  me=$BASHPID; low=0
  tree() { local c; for c in $(pgrep -P "$1"); do [ "$c" = "$me" ] || { tree "$c"; echo "$c"; }; done; }
  # Still the job's child? (kill -0 would also say yes for a finished job nobody has reaped yet.)
  while sleep "${GPU_WATCH_EVERY:-5}" && [ "$(awk '{print $4}' "/proc/$me/stat" 2>/dev/null)" = "$job" ]; do
    free_kb=$(awk '/^MemAvailable/{print $2}' /proc/meminfo)
    if [ "$free_kb" -ge "$stop_kb" ]; then low=0; continue; fi
    low=$((low + 1)); [ "$low" -ge 2 ] || continue
    msg="$(date '+%F %T') gpu-run: stopped $name, only $((free_kb / 1024)) MB RAM free (limit ${GPU_STOP_FREE_GB:-2} GB)"
    echo "$msg" >&2; echo "$msg" >>"$log"
    pids=$(tree "$job"); [ -n "$pids" ] && kill -TERM $pids 2>/dev/null
    sleep 5; pids=$(tree "$job"); [ -n "$pids" ] && kill -KILL $pids 2>/dev/null
    for m in $(timeout 20 ollama ps 2>/dev/null | awk 'NR>1{print $1}'); do timeout 30 ollama stop "$m" >/dev/null 2>&1; done
    [ -f "$dir/gpu_queue.py" ] && timeout 60 python3 "$dir/gpu_queue.py" --free  # llama.cpp's models, and their caches in RAM
    exit 0
  done
) </dev/null &
# Once the lock is ours, llama.cpp's idle models leave the GPU (Ollama frees its own). Then the job takes over the shell.
exec -a "gpu-job:$name" flock ~/.cache/mentat/gpu.lock \
  bash -c '[ -f "$0" ] && python3 "$0" --free; exec "$@"' "$dir/gpu_queue.py" "$@"
