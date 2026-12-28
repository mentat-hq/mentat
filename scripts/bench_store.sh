#!/usr/bin/env bash
# Results of rented evals in a bucket (any S3-style service), encrypted so that only the keys named when they were stored open them.
#   scripts/bench_store.sh put DIR NAME    pack, encrypt, upload and read back; never replaces a file that is there
#   scripts/bench_store.sh list            the names in the bucket
#   scripts/bench_store.sh get NAME [DIR]  download, decrypt and unpack (default: ~/.cache/mentat-bench/results)
# Settings come from the environment or ~/.config/mentat/bench-store.env:
#   BENCH_STORE_URL     https://HOST/BUCKET          AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY   key for that bucket
#   BENCH_STORE_PUBLIC  age public keys, for put     ~/.config/mentat/bench-store.key           age private key, for get
# Claude's cloud sessions have a key that only reads, under names no other tool looks for:
#   BENCH_STORE_READ_ID, BENCH_STORE_READ_SECRET     BENCH_STORE_READ_KEY                       age private key, for get
set -euo pipefail
umask 077
conf=${XDG_CONFIG_HOME:-$HOME/.config}/mentat
die() { echo "bench store: $*" >&2; exit 1; }
# shellcheck source=/dev/null
[ ! -f "$conf/bench-store.env" ] || { set -a; . "$conf/bench-store.env"; set +a; }
[ -z "${BENCH_STORE_READ_ID:-}" ] || { AWS_ACCESS_KEY_ID=$BENCH_STORE_READ_ID AWS_SECRET_ACCESS_KEY=${BENCH_STORE_READ_SECRET:-}; }
for v in BENCH_STORE_URL AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY; do [ -n "${!v:-}" ] || die "$v isn't set"; done
for c in curl age zstd; do command -v "$c" >/dev/null || die "$c isn't installed (sudo apt install $c)"; done
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT

s3() {  # the key goes in through stdin, so it never shows in the process list
  printf 'user = "%s:%s"\n' "$AWS_ACCESS_KEY_ID" "$AWS_SECRET_ACCESS_KEY" |
    curl -K - -sS --fail --retry 5 --retry-connrefused --max-time 1800 --aws-sigv4 "aws:amz:${BENCH_STORE_REGION:-auto}:s3" "$@"
}
name_ok() { [[ $1 =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || die "a name is letters, digits, dot, dash and underscore: $1"; }

case ${1:-} in
put)
  [ $# = 3 ] || die "put DIR NAME"
  dir=${2%/}; name_ok "$3"; [ -d "$dir" ] || die "no folder $dir"
  [ -n "${BENCH_STORE_PUBLIC:-}" ] || die "BENCH_STORE_PUBLIC isn't set"
  read -rd '' -ra to <<<"$BENCH_STORE_PUBLIC" || true  # all lines
  tar -C "$(dirname "$dir")" -cf - "$(basename "$dir")" | zstd -q | age "${to[@]/#/-r=}" >"$tmp/up"
  s3 -o /dev/null -T "$tmp/up" -H "x-amz-content-sha256: $(sha256sum "$tmp/up" | cut -d' ' -f1)" -H 'If-None-Match: *' \
    "$BENCH_STORE_URL/$3" || echo "bench store: upload not accepted, checking what is there" >&2  # a retry can meet its own file
  s3 -o "$tmp/back" "$BENCH_STORE_URL/$3" || die "$3 isn't in the bucket: upload refused"
  cmp -s "$tmp/up" "$tmp/back" || die "$3 in the bucket isn't the file just sent"
  echo "stored $3 ($(stat -c %s "$tmp/up") bytes, encrypted)" ;;
list)
  s3 "$BENCH_STORE_URL?list-type=2" >"$tmp/list"
  { grep -o '<Key>[^<]*' "$tmp/list" || true; } | sed 's/<Key>//'
  ! grep -q '<IsTruncated>true' "$tmp/list" || echo "bench store: only the first 1,000 names are shown" >&2 ;;
get)
  [ $# -ge 2 ] || die "get NAME [DIR]"
  name_ok "$2"; dest=${3:-$HOME/.cache/mentat-bench/results}
  s3 -o "$tmp/down" "$BENCH_STORE_URL/$2"
  mkdir "$tmp/x"
  key=$conf/bench-store.key
  [ -z "${BENCH_STORE_READ_KEY:-}" ] || { key=$tmp/key; printf '%s\n' "$BENCH_STORE_READ_KEY" >"$key"; }
  age -d -i "$key" -o "$tmp/open" "$tmp/down" || die "this key doesn't open $2: it was stored for other keys"
  zstd -dqc "$tmp/open" | tar -C "$tmp/x" --no-same-owner --no-same-permissions -xf -
  find "$tmp/x" ! -type f ! -type d -delete  # it comes from a rented machine: no links, nor pipes that never end
  mkdir -p "$dest"
  for d in "$tmp"/x/*; do
    [ ! -e "$dest/$(basename "$d")" ] || die "$dest/$(basename "$d") is already there"
    mv "$d" "$dest/"; echo "$dest/$(basename "$d")"
  done ;;
*) sed -n '2,11s/^# \{0,1\}//p' "$0"; exit 2 ;;
esac
