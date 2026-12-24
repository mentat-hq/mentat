#!/usr/bin/env bash
# Installs dist/mentat-offline.tar.gz the way a clean computer without internet would: new home, empty uv cache, and no
# network where the kernel lets us take it away (uv itself runs with --offline either way). Once with uv, once with pip
# (where the system's Python refuses pip, as on Ubuntu, that is overruled here: the question is whether the files are all there).
set -euo pipefail
tar="$(cd "$(dirname "$0")/.." && pwd)/dist/mentat-offline.tar.gz"
box=$(mktemp -d); trap 'rm -rf "$box"' EXIT
tar -xzf "$tar" -C "$box"
cut=()
if unshare -rn true 2>/dev/null; then cut=(unshare -rn)
elif sudo -n unshare -n true 2>/dev/null; then cut=(sudo unshare -n sudo -u "$USER")
else echo "note: can't take the network away here, so only uv --offline and pip --no-index do"; fi
uv=$(command -v uv)
for how in uv pip; do
  home="$box/$how"; mkdir -p "$home/path"
  if [ "$how" = uv ]; then ln -s "$uv" "$home/path/uv"; fi
  ln -s "$(command -v python3)" "$home/path/python3"
  for tool in bash dirname head ls; do ln -s "$(command -v "$tool")" "$home/path/$tool"; done
  "${cut[@]}" env -i HOME="$home" PATH="$home/path" PIP_BREAK_SYSTEM_PACKAGES=1 bash "$box/mentat-offline/install.sh"
  env -i HOME="$home" PATH="/usr/bin:/bin" "$home/.local/bin/mentat" --version
done
echo "The offline bundle installs with uv and with pip."
