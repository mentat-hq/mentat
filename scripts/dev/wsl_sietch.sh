#!/usr/bin/env bash
# In a new WSL Ubuntu, as root (.github/workflows/netgate.yml): an ordinary user turns the sandbox on with `mentat sietch on`,
# then runs NETGATE's replay. Only for a computer that is thrown away: that user gets sudo without a password.
set -euo pipefail
[ "${1:-}" = throwaway ] || { echo "only for a computer that is thrown away: give the word throwaway"; exit 1; }
apt-get update -qq
apt-get install -y -qq git curl make gcc openssl sqlite3 xz-utils > /dev/null
# Ubuntu's own Node (18) doesn't look at the proxy variables in fetch()
node=https://nodejs.org/dist/latest-v24.x
curl -sSfL "$node/$(curl -sSfL $node/SHASUMS256.txt | grep -o 'node-v.*-linux-x64.tar.xz')" | tar xJ -C /usr/local --strip-components=1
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
