#!/usr/bin/env bash
# Throwaway SSH hosts for testing mentat's SSH module. Docker containers on a private bridge network, a
# fresh test key, and an ssh config that only names them. Never touches your ~/.ssh or real hosts.
#   scripts/ssh-test-hosts.sh up [DIR]    build, start, write DIR/ssh_config (default /tmp/mentat-ssh-hosts)
#   scripts/ssh-test-hosts.sh down [DIR]  remove the containers, network and DIR
# Then: MENTAT_SSH_HOSTS=DIR uv run --group dev pytest -q tests/test_ssh_live.py
set -euo pipefail
cmd="${1:-up}"; dir="${2:-/tmp/mentat-ssh-hosts}"
here="$(cd "$(dirname "$0")/.." && pwd)"
net=mentat-ssh-test; img=mentat-ssh-test-host
if [ "$cmd" = down ]; then
  for k in plain pw ro; do docker rm -f "mentat-ssh-$k" >/dev/null 2>&1 || true; done
  docker network rm "$net" >/dev/null 2>&1 || true
  rm -rf "$dir"; echo "removed"; exit 0
fi
mkdir -p "$dir"; chmod 700 "$dir"
[ -f "$dir/id_test" ] || ssh-keygen -q -t ed25519 -N '' -C mentat-test -f "$dir/id_test"
docker build -q --network host -t "$img" "$here/tests/ssh_hosts" >/dev/null
docker network inspect "$net" >/dev/null 2>&1 || docker network create "$net" >/dev/null
: > "$dir/ssh_config"; : > "$dir/known_hosts"
for k in plain pw ro; do
  docker rm -f "mentat-ssh-$k" >/dev/null 2>&1 || true
  docker run -d --name "mentat-ssh-$k" --network "$net" -e KIND="$k" -e PUBKEY="$(cat "$dir/id_test.pub")" "$img" >/dev/null
done
for k in plain pw ro; do
  ip=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "mentat-ssh-$k")
  for _ in $(seq 1 30); do ssh-keyscan -T 2 "$ip" 2>/dev/null | grep -q ed25519 && break; sleep 0.5; done
  [ "$k" = pw ] || ssh-keyscan -T 2 "$ip" 2>/dev/null >> "$dir/known_hosts"
  cat >> "$dir/ssh_config" <<CFG
Host test-$k
  HostName $ip
  User mentat
  IdentityFile $dir/id_test
  IdentitiesOnly yes
  UserKnownHostsFile $dir/known_hosts
CFG
done
echo '{"hosts": {"test-ro": {"mode": "read-only"}}}' > "$dir/hosts.json"
echo "up: $dir/ssh_config (test-plain, test-pw, test-ro); test-pw's host key is not trusted yet"
