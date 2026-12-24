#!/usr/bin/env bash
# The Python tests as GitHub runs them: ci.yml on every pull request, release.yml before it publishes. One script, so a
# tool that a test starts to need can't be added to one and forgotten in the other. Run by CI only: it installs with sudo.
set -euo pipefail
cd "$(dirname "$0")/.."
sudo apt-get install -y -qq age >/dev/null || { sudo apt-get update -qq && sudo apt-get install -y -qq age; }  # test_bench_store
xdist=()
if grep -q 'name = "pytest-xdist"' uv.lock; then xdist=(-n auto --dist worksteal); fi
exec uv run --group dev pytest -q "${xdist[@]}"
