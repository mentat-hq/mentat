#!/usr/bin/env bash
# Scan git history for committed secrets with gitleaks (config: .gitleaks.toml).
#   scripts/secret-scan.sh              scan commits not yet on origin/main (use as a pre-push check)
#   scripts/secret-scan.sh <range>      scan one range, e.g. base..head
#   scripts/secret-scan.sh --all        scan the full history
#   scripts/secret-scan.sh --staged     scan staged changes only (used by .githooks/pre-commit)
# Installs a pinned gitleaks into ~/.cache/mentat/bin on first use: a checksummed download on Linux, with Go elsewhere.
# Never bypass with --no-verify; fix the finding or add an explained entry to .gitleaks.toml.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
GL_VERSION=v8.30.1
GL_BIN="${XDG_CACHE_HOME:-$HOME/.cache}/mentat/bin"
export PATH="$GL_BIN:$PATH"
if ! command -v gitleaks >/dev/null 2>&1; then
  # Linux: the release's own binary, only if it matches the checksum written here. A new version needs new checksums.
  case "$(uname -s)-$(uname -m)" in
    Linux-x86_64) arch=x64 sum=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb ;;
    Linux-aarch64) arch=arm64 sum=e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080 ;;
    *) arch="" ;;
  esac
  mkdir -p "$GL_BIN"
  if [ -n "$arch" ]; then
    echo "secret-scan: downloading gitleaks $GL_VERSION into $GL_BIN" >&2
    tmp=$(mktemp -d "$GL_BIN/.new-XXXXXX")
    url="https://github.com/gitleaks/gitleaks/releases/download/$GL_VERSION/gitleaks_${GL_VERSION#v}_linux_$arch.tar.gz"
    if curl -fsSL --proto '=https' -o "$tmp/gl.tgz" "$url" && echo "$sum  $tmp/gl.tgz" | sha256sum -c --quiet - >&2; then
      tar -xzf "$tmp/gl.tgz" -C "$tmp" gitleaks && mv "$tmp/gitleaks" "$GL_BIN/gitleaks"
    fi
    rm -rf "$tmp"
  elif command -v go >/dev/null 2>&1; then
    # Other systems: Go verifies modules against its checksum database.
    echo "secret-scan: installing gitleaks $GL_VERSION into $GL_BIN" >&2
    GOBIN="$GL_BIN" go install "github.com/zricethezav/gitleaks/v8@$GL_VERSION" >&2 || true
  fi
  if ! command -v gitleaks >/dev/null 2>&1; then
    echo "secret-scan: gitleaks missing. Check the internet connection and try again, or with Go 1.24.11 or newer run: GOBIN=$GL_BIN go install github.com/zricethezav/gitleaks/v8@$GL_VERSION" >&2
    exit 2
  fi
fi
args=(git --no-banner --redact --config .gitleaks.toml)
case "${1:-}" in
  --all) ;;
  --staged) args+=(--staged) ;;
  "") args+=(--log-opts="origin/main..HEAD") ;;
  *) args+=(--log-opts="$1") ;;
esac
exec gitleaks "${args[@]}" .
