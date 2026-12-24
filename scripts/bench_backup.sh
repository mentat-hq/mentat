#!/usr/bin/env bash
# A second, encrypted copy of the raw bench results, so a dead disk or a wiped cache doesn't take them (docs/self-hosting-benchmark.md).
#   bench_backup.sh --to PLACE    once: use PLACE (a folder, or s3:https://HOST/BUCKET), make the first copy, read all of it back
#   bench_backup.sh               copy what is new, read a seventh of the copy back (all of it each week), restore one run
#   bench_backup.sh --daily       run it every day (systemd user timer); a failure shows a desktop notification
# Needs restic (apt install restic). It encrypts here, before anything leaves. The copy only grows: a run deleted here stays in it.
# The password is made on this machine and never printed. Without it the copy can't be read, so keep it elsewhere too.
# A bucket's key goes in ~/.config/mentat/bench-backup.env: AWS_ACCESS_KEY_ID=... and AWS_SECRET_ACCESS_KEY=...
set -euo pipefail
umask 077
conf=${XDG_CONFIG_HOME:-$HOME/.config}/mentat
cache=${XDG_CACHE_HOME:-$HOME/.cache}
place=$conf/bench-backup.place
export RESTIC_PASSWORD_FILE=$conf/bench-backup.key
# shellcheck disable=SC1091
if [ -f "$conf/bench-backup.env" ]; then chmod 600 "$conf/bench-backup.env"; set -a; . "$conf/bench-backup.env"; set +a; fi
fail() {
  echo "bench backup FAILED: $*" >&2
  if [ -n "${INVOCATION_ID:-}" ] && command -v notify-send >/dev/null; then notify-send "Bench backup failed" "$*" || true; fi
  exit 1
}
trap 'fail "stopped at line $LINENO"' ERR
same_disk() {  # an unplugged disk leaves its empty folder behind, and that one is on this disk
  case $1 in *:*) return ;; esac
  local d=$1; [ -d "$d" ] || d=${d%/*}
  [ -z "${BENCH_BACKUP_SAME_DISK:-}" ] || return 0
  [ "$(stat -c %d "$d")" != "$(stat -c %d "$cache")" ] || fail "$1 is on the same disk as the results (disk not plugged in?)"
}
command -v restic >/dev/null || fail "restic is not installed (sudo apt install restic)"

if [ "${1:-}" = --daily ]; then
  [ -s "$place" ] || fail "no place chosen yet: bench_backup.sh --to PLACE"
  bin=${XDG_DATA_HOME:-$HOME/.local/share}/mentat/bench_backup.sh; unit=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
  mkdir -p "${bin%/*}" "$unit"
  install -m 755 "$0" "$bin.new"; mv -f "$bin.new" "$bin"  # its own copy: a branch switch in the checkout changes nothing
  printf '[Unit]\nDescription=mentat: second copy of the bench results\n[Service]\nType=oneshot\nNice=10\nExecStart="%s"\n' "$bin" >"$unit/mentat-bench-backup.service"
  printf '[Timer]\nOnCalendar=*-*-* 12:20\nPersistent=true\n[Install]\nWantedBy=timers.target\n' >"$unit/mentat-bench-backup.timer"
  systemctl --user daemon-reload; systemctl --user enable --now mentat-bench-backup.timer
  exit 0
fi

if [ "${1:-}" = --to ]; then
  to=${2:?--to needs a place}
  case $to in  # a folder: its parent must exist, so an unplugged disk never becomes a folder on this one
    *:*) ;;
    *) to=$(realpath -m -- "$to"); [ -d "${to%/*}" ] || fail "${to%/*} is not there (disk not plugged in?)" ;;
  esac
  same_disk "$to"
  mkdir -p "$conf"
  if [ ! -s "$RESTIC_PASSWORD_FILE" ]; then
    head -c 24 /dev/urandom | base64 >"$RESTIC_PASSWORD_FILE"
    echo "New password in $RESTIC_PASSWORD_FILE: save it in your password manager, the copy can't be read without it."
  fi
  restic -r "$to" cat config >/dev/null 2>&1 || restic -r "$to" init >/dev/null || fail "can't create a backup at $to"
  echo "$to" >"$place"; part=1/1
elif [ $# -gt 0 ]; then
  sed -n '2,8s/^# \{0,1\}//p' "$0"; exit 2
fi

[ -s "$place" ] || fail "no place chosen yet: bench_backup.sh --to PLACE"
RESTIC_REPOSITORY=$(cat "$place"); export RESTIC_REPOSITORY
[ "${RESTIC_REPOSITORY#*:}" != "$RESTIC_REPOSITORY" ] || [ -d "$RESTIC_REPOSITORY" ] || fail "$RESTIC_REPOSITORY is not there (disk not plugged in?)"
same_disk "$RESTIC_REPOSITORY"
restic cat config >/dev/null 2>&1 || fail "can't open $RESTIC_REPOSITORY (offline, disk not plugged in, or another key or password)"

src=()
for d in "$cache/mentat-bench" "$cache/mentat/think-budget"; do [ -d "$d" ] && src+=("$d"); done
[ ${#src[@]} -gt 0 ] || fail "no bench results in $cache"
restic unlock >/dev/null  # only locks left by a run that died
# Git checkouts in there (evals-src, main) are on GitHub already, so they stay out.
code=0; note=
restic backup --quiet --tag mentat-bench --exclude .git --exclude-if-present .git "${src[@]}" || code=$?
case $code in
  0) ;;
  3) note=", but some files changed or vanished while it ran: the next run gets them" ;;  # a bench is writing; the rest is saved
  *) fail "restic backup" ;;
esac
restic check --quiet --read-data-subset="${part:-$(date +%u)/7}" || fail "the copy is damaged or can't be read"

# Prove it can come back: the newest run that finished over 10 minutes ago, restored and compared with the original.
# Restored beside the originals, since /tmp can be memory.
run=
while IFS=' ' read -r _ dir; do
  if grep -q '"finished"' "$dir/summary.json" && ! git -C "$dir" rev-parse >/dev/null 2>&1; then run=$dir; break; fi
done < <(find "${src[@]}" -name summary.json -mmin +10 -printf '%T@ %h\n' | sort -rn)
[ -n "$run" ] || fail "no finished run to test a restore with"
tmp=$(mktemp -d -p "$cache"); trap 'rm -rf "$tmp"' EXIT
restic restore latest --quiet --tag mentat-bench --target "$tmp" --include "$run" >/dev/null || fail "restic restore"
diff -r --no-dereference "$run" "$tmp$run" >/dev/null || fail "the restored $run differs from the original"
echo "bench backup ok: $(restic stats --mode raw-data latest | sed -n 's/^ *Total Size: *//p') in $RESTIC_REPOSITORY, checked, and $(basename "$run") restored$note"
