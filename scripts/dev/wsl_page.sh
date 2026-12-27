#!/usr/bin/env bash
# In a new WSL Ubuntu, as root (.github/workflows/wsl-page.yml): mentat from this checkout, for an ordinary user, and a second account.
# Only for a computer that is thrown away.
set -euo pipefail
[ "${1:-}" = throwaway ] || { echo "only for a computer that is thrown away: give the word throwaway"; exit 1; }
apt-get update -qq
apt-get install -y -qq git curl nodejs > /dev/null
useradd -m -s /bin/bash t
useradd -m -s /bin/bash other
git config --system --add safe.directory '*'
git clone -q "$PWD" /home/t/mentat
chown -R t:t /home/t/mentat
su - t -s /bin/bash -c 'curl -LsSf https://astral.sh/uv/install.sh | sh > /dev/null 2>&1; cd ~/mentat && ~/.local/bin/uv sync -q'
