#!/usr/bin/env bash
# In a new WSL Ubuntu, as root (.github/workflows/wsl-page.yml): mentat from this checkout, for an ordinary user, and a second account.
# With a second word, wheel: mentat from dist/mentat-*.whl, the checkout has only the checks.
# Only for a computer that is thrown away.
set -euo pipefail
[ "${1:-}" = throwaway ] || { echo "only for a computer that is thrown away: give the word throwaway"; exit 1; }
apt-get update -qq
apt-get install -y -qq git curl nodejs > /dev/null
useradd -m -s /bin/bash t
useradd -m -s /bin/bash other
git config --system --add safe.directory '*'
git clone -q "$PWD" /home/t/mentat
from=/home/t/mentat
if [ "${2:-}" = wheel ]; then
  cp dist/mentat-*.whl /home/t/
  from=$(ls /home/t/mentat-*.whl)
fi
chown -R t:t /home/t/mentat*
su - t -s /bin/bash -c 'curl -LsSf https://astral.sh/uv/install.sh | sh > /dev/null 2>&1; cd ~/mentat && ~/.local/bin/uv sync -q'
if [ "$from" != /home/t/mentat ]; then  # page.mjs runs what is in src
  su - t -s /bin/bash -c 'rm -r ~/mentat/src/mentat && python3 -m zipfile -e ~/mentat-*.whl ~/wheel && mv ~/wheel/mentat ~/mentat/src/'
fi
su - t -s /bin/bash -c "~/.local/bin/uv tool install -q '$from' && ~/.local/bin/mentat --version" | tee /tmp/version
if [ "$from" != /home/t/mentat ]; then
  version=${from#*/mentat-}
  grep -qwF "${version%%-*}" /tmp/version || { echo "that isn't $from"; exit 1; }
fi
