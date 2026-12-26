#!/bin/bash
# Install (or --remove) the issue-triage systemd user timer on this PC: every 30 minutes, no GPU unless there is work.
# Reinstall after a rebuild: scripts/gpu-wait.sh --install && scripts/dev/install-triage-timer.sh
set -e
repo=$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)
unit=~/.config/systemd/user
if [ "$1" = --remove ]; then
  systemctl --user disable --now mentat-triage.timer 2>/dev/null || true
  rm -f "$unit/mentat-triage.service" "$unit/mentat-triage.timer"; systemctl --user daemon-reload; echo removed; exit 0
fi
[ -x ~/.cache/mentat/gpu-run.sh ] || { echo "run scripts/gpu-wait.sh --install first" >&2; exit 1; }
mkdir -p "$unit" ~/.local/share/mentat/triage
# --check needs no model: it exits 1 when nothing is untriaged, so the GPU queue is only joined when there is work.
# flock -n: a run still waiting for the GPU is never stacked up behind by the next tick. timeout: give up after 20 min.
cat >"$unit/mentat-triage.service" <<EOF
[Unit]
Description=mentat issue triage (local model fills Type, Priority, Effort, Agent)

[Service]
Type=oneshot
Nice=10
MemoryMax=2G
# Stay in this service, under its limit: gpu-run.sh would move itself out.
Environment=MENTAT_GPU_SCOPE=1
ExecStart=/bin/bash -c 'python3 $repo/scripts/dev/triage.py --check || exit 0; exec flock -n %h/.cache/mentat/triage.lock timeout 1200 %h/.cache/mentat/gpu-run.sh triage python3 $repo/scripts/dev/triage.py >>%h/.local/share/mentat/triage/service.log 2>&1'
EOF
cat >"$unit/mentat-triage.timer" <<EOF
[Unit]
Description=mentat issue triage every 30 minutes

[Timer]
OnBootSec=5min
OnUnitActiveSec=30min
Persistent=true

[Install]
WantedBy=timers.target
EOF
systemctl --user daemon-reload && systemctl --user enable --now mentat-triage.timer
systemctl --user list-timers mentat-triage.timer --no-pager | head -3
