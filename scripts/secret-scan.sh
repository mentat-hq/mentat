#!/usr/bin/env bash
# Scan git history for committed secrets with gitleaks (config: .gitleaks.toml).
#   scripts/secret-scan.sh              scan commits not yet on origin/main (use as a pre-push check)
#   scripts/secret-scan.sh <range>      scan one range, e.g. base..head
#   scripts/secret-scan.sh --all        scan the full history
#   scripts/secret-scan.sh --staged     scan staged changes only (used by .githooks/pre-commit)
# Needs gitleaks on PATH: `go install github.com/zricethezav/gitleaks/v8@v8.30.1`.
# Never bypass with --no-verify; fix the finding or add an explained entry to .gitleaks.toml.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
if ! command -v gitleaks >/dev/null 2>&1; then
  echo "secret-scan: gitleaks not found (go install github.com/zricethezav/gitleaks/v8@v8.30.1)" >&2
  exit 2
fi
args=(git --no-banner --redact --config .gitleaks.toml)
case "${1:-}" in
  --all) ;;
  --staged) args+=(--staged) ;;
  "") args+=(--log-opts="origin/main..HEAD") ;;
  *) args+=(--log-opts="$1") ;;
esac
exec gitleaks "${args[@]}" .
