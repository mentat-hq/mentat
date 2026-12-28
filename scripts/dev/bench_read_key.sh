#!/usr/bin/env bash
# A second key for the results of rented evals, for Claude's cloud sessions: it reads new results, and nothing else.
#   bash scripts/dev/bench_read_key.sh     docs/rental-evals.md#from-github
# Asks for a bucket key that only reads, checks that, makes an age key, and copies the lines for the cloud environment.
# Nothing secret is saved. It is only printed, once, where no clipboard tool is installed.
set -euo pipefail
umask 077
die() { echo "$*" >&2; exit 1; }
env_file=${XDG_CONFIG_HOME:-$HOME/.config}/mentat/bench-store.env
url=${BENCH_STORE_URL:-}
[ -n "$url" ] || [ ! -f "$env_file" ] || url=$(. "$env_file"; echo "${BENCH_STORE_URL:-}")
[ -n "$url" ] || die "No BENCH_STORE_URL in $env_file."
for c in curl age-keygen; do command -v "$c" >/dev/null || die "$c is missing: sudo apt install curl age"; done

echo "This needs a new key for the bucket ${url##*/}: only that bucket, \"Object Read only\"."
read -rp "Access Key ID: " id
read -rsp "Secret Access Key (stays hidden): " secret; echo
id=${id//[[:space:]]/} secret=${secret//[[:space:]]/}
[ -n "$id" ] && [ -n "$secret" ] || die "Both are needed."
answer=$(mktemp); finish=(rm -f "$answer"); trap '"${finish[@]}"' EXIT
s3() {  # prints the answer's status, its text goes to $answer. The key goes in through stdin, so it never shows in the process list
  printf 'user = "%s:%s"\n' "$id" "$secret" |
    curl -K - -sS -o "$answer" -w '%{http_code}' --max-time 60 --aws-sigv4 "aws:amz:${BENCH_STORE_REGION:-auto}:s3" "$@"
}
code=$(s3 "$url?list-type=2") || die "The bucket can't be reached."
[ "$code" = 200 ] || die "This key can't read the bucket (answer $code). Is it for the bucket ${url##*/}?"
code=$(s3 -X PUT --data-binary "" -H 'If-None-Match: *' "$url/write-test") || die "The bucket can't be reached."
if [ "$code" != 403 ] || ! grep -q '<Code>AccessDenied</Code>' "$answer"; then
  [[ $code != 2* ]] || s3 -X DELETE "$url/write-test" >/dev/null || true
  die "This key may be able to write (answer $code). Make one with \"Object Read only\"."
fi
echo "The key reads and can't write."

private=$(age-keygen 2>/dev/null | grep '^AGE-SECRET-KEY-')
public=$(age-keygen -y <<<"$private")
lines="BENCH_STORE_URL=$url
BENCH_STORE_READ_ID=$id
BENCH_STORE_READ_SECRET=$secret
BENCH_STORE_READ_KEY=$private"
clip=() empty=()
if [ -n "${WAYLAND_DISPLAY:-}" ] && command -v wl-copy >/dev/null; then clip=(wl-copy) empty=(wl-copy --clear)
elif [ -n "${DISPLAY:-}" ] && command -v xclip >/dev/null; then clip=(xclip -selection clipboard) empty=(xclip -selection clipboard /dev/null)
elif [ -n "${DISPLAY:-}" ] && command -v xsel >/dev/null; then clip=(xsel -bi) empty=(xsel -bc)
fi
if [ ${#clip[@]} -gt 0 ] && printf '%s\n' "$lines" | "${clip[@]}" >/dev/null 2>&1; then
  trap '"${finish[@]}"; "${empty[@]}" >/dev/null 2>&1 || true' EXIT
  echo "Copied 4 lines. Never send them to anyone, Claude included. Paste them into the cloud environment's variables and save."
  read -rp "Then press Enter here, which empties the clipboard. A clipboard history would keep them. "
else
  [ -t 1 ] || die "No clipboard tool, and this isn't a terminal: sudo apt install wl-clipboard"
  printf '\nPaste these 4 lines into the cloud environment'\''s variables and save. Never send them to anyone, Claude included:\n\n%s\n\n' "$lines"
  read -rp "Then press Enter here, which clears the screen. "
  clear || true
fi
echo "Send Claude this line, it isn't secret:"
echo "$public"
