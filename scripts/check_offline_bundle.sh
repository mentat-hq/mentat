#!/usr/bin/env bash
# Installs dist/mentat-offline.tar.gz the way a clean computer without internet would: new home, empty uv cache, no Python
# on the PATH, and no network where the kernel lets us take it away (uv itself runs with --offline either way).
# First without mentat's Python, which has to be refused, then with its file beside the bundle.
set -euo pipefail
dist="$(cd "$(dirname "$0")/.." && pwd)/dist"
box=$(mktemp -d); trap 'rm -rf "$box"' EXIT
tar -xzf "$dist/mentat-offline.tar.gz" -C "$box"
cut=()
if unshare -rn true 2>/dev/null; then cut=(unshare -rn)
elif sudo -n unshare -n true 2>/dev/null; then cut=(sudo unshare -n sudo -u "$USER")
else echo "note: can't take the network away here, so only uv --offline does"; fi
home="$box/home"; mkdir -p "$home/path"
for tool in bash dirname gzip head ls mkdir mktemp mv rm tar uname uv; do ln -s "$(command -v "$tool")" "$home/path/$tool"; done
install() { "${cut[@]}" env -i HOME="$home" PATH="$home/path" bash "$box/mentat-offline/install.sh" 2>&1; }
if said=$(install); then echo "FAILED: it installed without its Python"; exit 1; fi
grep -F "Put mentat-python-$(uname -m).tar.gz beside" <<<"$said" || { echo "$said"; exit 1; }
cp "$dist/mentat-python-$(uname -m).tar.gz" "$box/"
install
env -i HOME="$home" PATH="/usr/bin:/bin" "$home/.local/bin/mentat" --version
"$home/.local/share/uv/tools/mentat/bin/python" -c 'import sys; assert sys.base_prefix.startswith(sys.argv[1]), sys.base_prefix' "$home/.local/share/mentat/python/"
[ -z "$(ls -d "$home"/.local/share/mentat/python/.new-* 2>/dev/null)" ]
echo "The offline bundle installs on its own Python."
