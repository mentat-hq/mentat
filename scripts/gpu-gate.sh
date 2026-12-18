#!/bin/bash
# Put the Ollama gate (gpu_gate.py) in front of Ollama on odin, or take it away.
#   gpu-gate.sh on       Ollama moves to 127.0.0.1:11433; the gate listens on 127.0.0.1:11434, where every
#                        client already points, so mentat, agy, benches and `ollama run` all queue.
#   gpu-gate.sh off      back to Ollama on 11434, gate stopped. The quick way out.
#   gpu-gate.sh status
# Both switches restart Ollama (it unloads the model), so they wait their turn and hold the GPU lock
# while they switch: no running job is cut off. Changes made:
#   /etc/systemd/system/ollama.service.d/zz-gpu-gate.conf   OLLAMA_HOST=127.0.0.1:11433 (sudo)
#   ~/.config/systemd/user/mentat-gpu-gate.service          the gate, started at login
set -e
DROPIN=/etc/systemd/system/ollama.service.d/zz-gpu-gate.conf
UNIT=~/.config/systemd/user/mentat-gpu-gate.service
GATE=~/.cache/mentat/gpu_gate.py
dir=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)

wait_up() { for _ in $(seq 60); do curl -s -m 2 "http://127.0.0.1:$1/api/version" >/dev/null && return 0; sleep 1; done; echo "nothing answers on $1" >&2; return 1; }

apply_on() {
  [ -f "$GATE" ] || { echo "missing $GATE: run gpu-wait.sh --install first" >&2; exit 1; }
  write_unit
  printf '# Written by mentat gpu-gate.sh. Remove with: gpu-gate.sh off\n[Service]\nEnvironment="OLLAMA_HOST=127.0.0.1:11433"\n' \
    | sudo tee "$DROPIN" >/dev/null
  sudo systemctl daemon-reload && sudo systemctl restart ollama
  wait_up 11433
  systemctl --user daemon-reload && systemctl --user enable --now mentat-gpu-gate.service
  wait_up 11434 && echo "gate on: clients -> 11434 (gate) -> 11433 (ollama)"
}

write_unit() {
  mkdir -p "$(dirname "$UNIT")"
  cat > "$UNIT" <<UNITEOF
[Unit]
Description=mentat GPU gate: Ollama calls take turns behind ~/.cache/mentat/gpu.lock

[Service]
Type=notify
ExecStart=/usr/bin/python3 $GATE --listen 127.0.0.1:11434 --upstream 127.0.0.1:11433
# Fail-safe: restarted 2 s after any exit, and killed and restarted if /gate-health stops answering for 30 s.
Restart=always
RestartSec=2
WatchdogSec=30

[Install]
WantedBy=default.target
UNITEOF
}

apply_off() {
  systemctl --user disable --now mentat-gpu-gate.service 2>/dev/null || true
  rm -f "$UNIT"; systemctl --user daemon-reload
  sudo rm -f "$DROPIN"
  sudo systemctl daemon-reload && sudo systemctl restart ollama
  wait_up 11434 && echo "gate off: ollama on 11434"
}

case "$1" in
  on|off) GPU_IDLE=${GPU_IDLE:-30} exec "$dir/gpu-run.sh" "gate-$1" "$0" "_apply_$1" ;;
  _apply_on) apply_on ;;
  unit) GPU_IDLE=${GPU_IDLE:-30} exec "$dir/gpu-run.sh" "gate-unit" "$0" "_apply_unit" ;;
  _apply_unit)  # refresh the gate's user service; holds the lock, so no call is mid-stream through the gate
    [ -f "$DROPIN" ] || { echo "gate is off" >&2; exit 1; }
    write_unit && systemctl --user daemon-reload && systemctl --user restart mentat-gpu-gate.service && wait_up 11434 && echo "gate unit refreshed" ;;
  _apply_off) apply_off ;;
  status)
    if systemctl --user is-active -q mentat-gpu-gate.service; then echo "gate on"; else echo "gate off"; fi
    [ -f "$DROPIN" ] && echo "ollama moved to 11433 ($DROPIN)" || echo "ollama on 11434" ;;
  *) echo "usage: gpu-gate.sh on|off|status|unit" >&2; exit 2 ;;
esac
