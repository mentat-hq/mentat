#!/usr/bin/env bash
# Use mentat from your phone: VS Code web on this machine, reachable only from your
# own Tailscale devices. See docs/phone.md.
#
#   scripts/phone/setup.sh install    set up and start (safe to run again)
#   scripts/phone/setup.sh status     show what is running
#   scripts/phone/setup.sh uninstall  stop and remove the services and the Serve rule
#
# Settings (environment variables):
#   MENTAT_PHONE_LOGIN       tailnet login allowed in (default: this machine's own login)
#   MENTAT_PHONE_HTTPS_PORT  port on your tailnet, served by Tailscale Serve (default 8765)
#   MENTAT_PHONE_LOCAL_PORT  localhost port of the auth gate (default 8766)
#   MENTAT_PHONE_FOLDER      folder opened by default (default: this repo)
#   MENTAT_PHONE_MEMORY      memory cap for VS Code web (default 3G)
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DATA="$HOME/.local/share/mentat-web"
UNITS="$HOME/.config/systemd/user"
HTTPS_PORT="${MENTAT_PHONE_HTTPS_PORT:-8765}"
LOCAL_PORT="${MENTAT_PHONE_LOCAL_PORT:-8766}"
FOLDER="${MENTAT_PHONE_FOLDER:-$REPO}"
MEMORY="${MENTAT_PHONE_MEMORY:-3G}"

die() { echo "error: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null || die "$1 not found: $2"; }

ts_json() { tailscale status --json 2>/dev/null; }
my_login() {
  ts_json | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["User"][str(d["Self"]["UserID"])]["LoginName"])'
}
dns_name() { ts_json | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))'; }

serve() {
  # Tailscale Serve only (tailnet). Never Funnel: that would put VS Code on the internet.
  if ! tailscale serve "$@" 2>/dev/null; then
    if sudo -n true 2>/dev/null; then sudo tailscale serve "$@"; else
      echo "Tailscale needs root for this. Run once:"
      echo "  sudo tailscale serve $*"
      echo "(or 'sudo tailscale set --operator=\$USER' once, then run this script again)"
      return 1
    fi
  fi
}

install() {
  need code "install VS Code (it provides 'code serve-web')"
  need node "install Node.js 18 or newer"
  need tailscale "install Tailscale and join your tailnet"
  need python3 "install Python 3"
  ts_json >/dev/null || die "Tailscale is not running or not logged in"
  [ -e /sys/class/net/tailscale0 ] || die "Tailscale runs without its own network interface here, so the gate can't tell who asks"
  local login="${MENTAT_PHONE_LOGIN:-$(my_login)}"
  [ -n "$login" ] || die "could not read your tailnet login; set MENTAT_PHONE_LOGIN"
  local node_bin code_bin
  node_bin="$(command -v node)"; code_bin="$(command -v code)"

  mkdir -p "$DATA/sock" "$DATA/server/extensions" "$DATA/server/data/Machine" "$UNITS"
  chmod 700 "$DATA" "$DATA/sock"
  cp "$REPO/scripts/phone/authproxy.mjs" "$DATA/authproxy.mjs"
  local settings="$DATA/server/data/Machine/settings.json"
  [ -f "$settings" ] || cat > "$settings" <<'EOF'
{
  "chat.disableAIFeatures": true,
  "workbench.colorTheme": "Default Dark Modern",
  "workbench.startupEditor": "none"
}
EOF

  cat > "$UNITS/mentat-web.service" <<EOF
[Unit]
Description=VS Code web for mentat, on a private socket behind mentat-web-auth
After=network-online.target

[Service]
# No TCP port and no token: only the auth gate (same user, 0700 folder) reaches the socket.
ExecStartPre=/bin/rm -f %h/.local/share/mentat-web/sock/vscode.sock
ExecStart=$code_bin serve-web --socket-path %h/.local/share/mentat-web/sock/vscode.sock --without-connection-token --server-data-dir %h/.local/share/mentat-web/server --accept-server-license-terms --disable-telemetry --default-folder $FOLDER
Restart=on-failure
RestartSec=15
MemoryMax=$MEMORY

[Install]
WantedBy=default.target
EOF
  cat > "$UNITS/mentat-web-auth.service" <<EOF
[Unit]
Description=Tailscale identity gate in front of mentat-web
After=mentat-web.service
BindsTo=mentat-web.service

[Service]
Environment=ALLOW_LOGIN=$login
Environment=SOCK=%h/.local/share/mentat-web/sock/vscode.sock
Environment=PORT=$LOCAL_PORT
ExecStart=$node_bin %h/.local/share/mentat-web/authproxy.mjs
Restart=on-failure
RestartSec=5

[Install]
WantedBy=mentat-web.service
EOF
  systemctl --user daemon-reload
  systemctl --user enable mentat-web.service mentat-web-auth.service >/dev/null
  systemctl --user restart mentat-web.service mentat-web-auth.service

  # First request makes serve-web download its server; then install mentat into it.
  python3 "$REPO/scripts/build_vsix.py" >/dev/null  # built, never committed
  local vsix="$REPO/dist/mentat-agent.vsix" server=""
  for _ in $(seq 1 60); do
    curl -s -o /dev/null --unix-socket "$DATA/sock/vscode.sock" http://localhost/ || true
    server="$(ls -td "$HOME"/.vscode/cli/serve-web/*/bin/code-server 2>/dev/null | head -1 || true)"
    [ -n "$server" ] && break; sleep 2
  done
  if [ -n "$server" ] && [ -f "$vsix" ]; then
    "$server" --extensions-dir "$DATA/server/extensions" --install-extension "$vsix" --force >/dev/null
    echo "mentat extension installed"
  else
    echo "warning: could not install the mentat extension (server or .vsix missing)"
  fi

  serve --bg --https="$HTTPS_PORT" "http://127.0.0.1:$LOCAL_PORT" >/dev/null || true
  echo
  echo "On your phone (Tailscale on, signed in as $login):"
  echo "  https://$(dns_name):$HTTPS_PORT/"
  echo "First time: tap Restricted Mode > Manage > Trust Parent."
}

status() {
  systemctl --user --no-pager status mentat-web.service mentat-web-auth.service 2>/dev/null | grep -E '●|Active:' || true
  tailscale serve status 2>/dev/null || true
}

uninstall() {
  systemctl --user disable --now mentat-web-auth.service mentat-web.service 2>/dev/null || true
  rm -f "$UNITS/mentat-web.service" "$UNITS/mentat-web-auth.service"
  rm -rf "$UNITS/mentat-web.service.wants"
  systemctl --user daemon-reload
  serve --https="$HTTPS_PORT" off >/dev/null || true
  echo "stopped. Settings and extensions stay in $DATA (delete it to remove them)."
}

case "${1:-}" in
  install) install ;;
  status) status ;;
  uninstall) uninstall ;;
  *) sed -n '2,16p' "$0"; exit 2 ;;
esac
