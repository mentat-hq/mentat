#!/bin/bash
# Install (or --remove) the hands-off rental eval timers on odin (bench/remote/evals.py, docs/rental-evals.md):
#   mentat-eval-bundle.timer  Mondays 09:00: plans this week's evals and opens one batch issue to approve with a thumbs-up
#   mentat-eval-tick.timer    hourly: runs an approved batch one box at a time, sweeps, comments results
# They run from their own detached worktree of origin/main, refreshed before every run, so whatever branch the
# main checkout is on never changes what rents. No GPU and no Ollama on odin: the boxes are rented through vast.py.
set -e
gitdir=$(cd "$(dirname "$(readlink -f "$0")")" && git rev-parse --path-format=absolute --git-common-dir)
src=~/.cache/mentat-bench/evals-src
unit=~/.config/systemd/user
if [ "$1" = --remove ]; then
  systemctl --user disable --now mentat-eval-bundle.timer mentat-eval-tick.timer 2>/dev/null || true
  rm -f "$unit"/mentat-eval-{bundle,tick}.{service,timer}; systemctl --user daemon-reload
  git --git-dir="$gitdir" worktree remove --force "$src" 2>/dev/null || true; echo removed; exit 0
fi
command -v vastai >/dev/null || { echo "vastai is not installed (pip install vastai; vastai set api-key ...)" >&2; exit 1; }
gh auth status >/dev/null 2>&1 || { echo "gh is not logged in" >&2; exit 1; }
mkdir -p "$unit" ~/.cache/mentat-bench/evals
git --git-dir="$gitdir" fetch -q origin main
[ -d "$src" ] || git --git-dir="$gitdir" worktree add -q --detach "$src" origin/main
refresh="git -C $src fetch -q origin main && git -C $src checkout -q --detach -f origin/main"
for job in bundle tick; do
  if [ $job = bundle ]; then args="bundle --post"; when="OnCalendar=Mon *-*-* 09:00"; what="plan this week's rental evals"
  else args="tick"; when="OnCalendar=hourly"; what="run an approved rental eval batch"; fi
  cat >"$unit/mentat-eval-$job.service" <<UNIT
[Unit]
Description=mentat: $what
After=network-online.target

[Service]
Type=oneshot
Nice=10
TimeoutStartSec=infinity
Environment=PATH=%h/.local/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=/bin/bash -c '$refresh && exec python3 $src/bench/remote/evals.py $args >>%h/.cache/mentat-bench/evals/$job.log 2>&1'
UNIT
  cat >"$unit/mentat-eval-$job.timer" <<UNIT
[Unit]
Description=mentat: $what

[Timer]
$when
Persistent=true
RandomizedDelaySec=5min

[Install]
WantedBy=timers.target
UNIT
done
systemctl --user daemon-reload && systemctl --user enable --now mentat-eval-bundle.timer mentat-eval-tick.timer
systemctl --user list-timers 'mentat-eval-*' --no-pager | head -4
