#!/usr/bin/env bash
# In a new WSL Ubuntu, as root (.github/workflows/netgate.yml): an ordinary user turns the sandbox on with `mentat sietch on`,
# then runs NETGATE's replay. Only for a computer that is thrown away: that user gets sudo without a password.
set -euo pipefail
[ "${CI:-}" = true ] || grep -qi microsoft /proc/version || { echo "only in WSL"; exit 1; }
apt-get update -qq
apt-get install -y -qq git curl make gcc nodejs npm openssl > /dev/null
useradd -m -s /bin/bash t
echo "t ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/t
git config --system --add safe.directory '*'
git clone -q "$PWD" /home/t/mentat
chown -R t:t /home/t/mentat
su - t -c '
set -e
curl -LsSf https://astral.sh/uv/install.sh | sh > /dev/null 2>&1
export PATH="$HOME/.local/bin:$PATH"
cd ~/mentat
uv sync -q --group dev
uv run mentat sietch | head -1
uv run mentat sietch on < /dev/null
uv run --group dev python scripts/dev/netgate_replay.py'
