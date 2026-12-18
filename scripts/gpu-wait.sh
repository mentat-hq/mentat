#!/bin/bash
# Wait until Ollama on odin has been idle for IDLE seconds (default 90): no generation lines in its log and
# no bench run.py alive. Queues GPU work between agents instead of competing. NAME shows in the queue.
#   gpu-wait.sh [IDLE] [NAME]       then hold the lock: flock ~/.cache/mentat/gpu.lock CMD
#   gpu-wait.sh --install           copy this script and gpu_queue.py into ~/.cache/mentat
# Prints the queue (gpu_queue.py) when it starts waiting and every 5 minutes, to stderr.
dir=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
if [ "$1" = --install ]; then
  dest=~/.cache/mentat; mkdir -p "$dest"
  src=$dir/../src/mentat/gpuqueue.py; [ -f "$src" ] || src=$dir/gpu_queue.py
  # Write a new file and rename it over the old one: running copies keep reading the old file.
  for pair in "$dir/gpu-wait.sh:gpu-wait.sh" "$dir/gpu-run.sh:gpu-run.sh" "$src:gpu_queue.py"; do
    from=${pair%%:*}; to=$dest/${pair##*:}
    cp "$from" "$to.new" && chmod +x "$to.new" && mv -f "$to.new" "$to"
  done
  echo "installed in $dest"; exit 0
fi
idle=${1:-90}
queue=$dir/gpu_queue.py
show() { [ -f "$queue" ] && python3 "$queue" >&2; }
n=0
while true; do
  busy=$(journalctl -u ollama --since "-${idle} sec" --no-pager 2>/dev/null | grep -c "print_timing\|POST")
  bench=$(pgrep -f "^[^ ]*python[^ ]* [^ ]*bench/selfhost/run.py" | wc -l)
  [ "$busy" = 0 ] && [ "$bench" = 0 ] && exit 0
  [ $((n % 10)) = 0 ] && show
  n=$((n + 1))
  sleep 30
done
