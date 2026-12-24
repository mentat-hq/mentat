#!/usr/bin/env bash
# A new user's first install, on a machine that is thrown away afterwards (`vast.py run --install-test`).
#   sudo bash bench/remote/install_test.sh WHEEL OUTDIR
# Makes a user with an empty home and pipes install.sh into sh as the README does, with WHEEL in place of the release
# (a local server stands in for GitHub), then runs doctor and the demo test. Writes OUTDIR/<step>.log and
# OUTDIR/summary.md. Exit code 0 = every step passed.
# It adds a user with passwordless sudo and installs VS Code: never run it on a computer someone uses.
set -uo pipefail
wheel=$(realpath "$1"); mkdir -p "$2"; out=$(realpath "$2"); user=mentat-fresh; bad=0
if id "$user" >/dev/null 2>&1; then echo "user $user already exists: this machine is not fresh" >&2; exit 2; fi
useradd -m -s /bin/bash "$user" && echo "$user ALL=(ALL) NOPASSWD: ALL" >"/etc/sudoers.d/$user" || exit 2
home=$(getent passwd "$user" | cut -d: -f6)
serve=$(mktemp -d); chmod 755 "$serve"
install -m 644 "$wheel" "$serve/" || exit 2
python3 - "$serve/$(basename "$wheel")" "$(dirname "$0")/../../scripts/build_offline_bundle.py" <<'EOF' || exit 2
import re
import runpy
import sys
from pathlib import Path
whl = Path(sys.argv[1])
text = runpy.run_path(sys.argv[2])["pinned_installer"](whl, "install.sh")
text, n = re.subn(r'wheel="https://[^"]*/', 'wheel="http://127.0.0.1:8765/', text)
assert n == 1, "install.sh names no release wheel"
(whl.parent / "install.sh").write_text(text)
EOF
python3 -m http.server 8765 --bind 127.0.0.1 --directory "$serve" >"$out/server.log" 2>&1 &
server=$!; trap 'kill "$server"; rm -rf "$serve"' EXIT
{ echo "Install test: $(basename "$wheel")"; echo; } >"$out/summary.md"

step() {  # name, minutes, command: run as the new user, in a new login shell each time
  local t0=$SECONDS rc=0
  # env -i, not `su -`: a rented box can set HOME=/root for every user (/etc/environment), and nothing of root's may leak
  timeout "$((60 * $2))" sudo -u "$user" env -i HOME="$home" USER="$user" LOGNAME="$user" SHELL=/bin/bash LANG=C.UTF-8 \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    bash -lc "cd && export PATH=\"\$HOME/.local/bin:\$PATH\"; $3" >"$out/$1.log" 2>&1 </dev/null || rc=$?
  [ "$rc" = 0 ] && echo "- pass: $1 ($((SECONDS - t0)) s)" >>"$out/summary.md" ||
    { bad=1; echo "- FAIL: $1 (exit $rc, $((SECONDS - t0)) s)"; tail -n 5 "$out/$1.log" | cut -c1-200 | sed 's/^/    /'; } >>"$out/summary.md"
}

step no-uv 1 "! command -v uv"  # install.sh must fetch it itself
step setup 25 "set -o pipefail; curl -fsSL --retry 5 --retry-connrefused http://127.0.0.1:8765/install.sh | sh -s -- --yes"
step version 1 "mentat --version | grep -Fx \"\$(basename '$wheel' | cut -d- -f2)\""
step doctor 5 "mentat doctor --speed"
if command -v nvidia-smi >/dev/null; then  # a server that fell back to the CPU answers too, only slowly
  step gpu 1 "nvidia-smi --query-compute-apps=used_memory --format=csv,noheader | grep ."
fi
step no-ollama 1 "! command -v ollama && ! pgrep -x ollama"
step demo 65 "mentat demo --test"
cat "$out/summary.md"
exit "$bad"
