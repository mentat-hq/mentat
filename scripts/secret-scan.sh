#!/usr/bin/env bash
# Scan git history for committed secrets with gitleaks (config: .gitleaks.toml).
#   scripts/secret-scan.sh              scan commits not yet on origin/main (use as a pre-push check)
#   scripts/secret-scan.sh <range>      scan one range, e.g. base..head
#   scripts/secret-scan.sh --all        scan the full history
#   scripts/secret-scan.sh --staged     scan staged changes only (used by .githooks/pre-commit)
# Installs a pinned gitleaks into ~/.cache/mentat/bin on first use (needs Go), else fails with the install command.
# Never bypass with --no-verify; fix the finding or add an explained entry to .gitleaks.toml.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
GL_VERSION=v8.30.1
GL_BIN="${XDG_CACHE_HOME:-$HOME/.cache}/mentat/bin"
export PATH="$GL_BIN:$PATH"
if ! command -v gitleaks >/dev/null 2>&1; then
  # Install the pinned version locally; Go verifies modules against its checksum database.
  if command -v go >/dev/null 2>&1; then
    echo "secret-scan: installing gitleaks $GL_VERSION into $GL_BIN" >&2
    GOBIN="$GL_BIN" go install "github.com/zricethezav/gitleaks/v8@$GL_VERSION" >&2 || true
  fi
  if ! command -v gitleaks >/dev/null 2>&1; then
    echo "secret-scan: gitleaks missing. Run: GOBIN=$GL_BIN go install github.com/zricethezav/gitleaks/v8@$GL_VERSION" >&2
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
