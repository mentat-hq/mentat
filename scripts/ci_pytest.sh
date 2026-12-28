#!/usr/bin/env bash
# The Python tests as GitHub runs them: ci.yml on every pull request, release.yml before it publishes. One script, so a
# tool that a test starts to need can't be added to one and forgotten in the other. Run by CI only: it installs with sudo.
set -euo pipefail
cd "$(dirname "$0")/.."
sudo apt-get install -y -qq age >/dev/null || { sudo apt-get update -qq && sudo apt-get install -y -qq age; }  # test_bench_store
xdist=()
if grep -q 'name = "pytest-xdist"' uv.lock; then xdist=(-n auto --dist worksteal); fi
code=0
uv run --group dev pytest -q --durations=25 "${xdist[@]}" || code=$?  # MENTAT_TESTS_PART=1/3: only that part of the tests (tests/conftest.py)
if [ "$code" != 0 ]; then uv run --group dev python scripts/ci_retry.py "$code"; fi  # only in the merge queue, else this fails too
case "${MENTAT_TESTS_PART:-1/1}" in 1/*) ;; *) exit 0 ;; esac  # the rest once, not in every part
# Once more as root, whose commands the sandbox must hold too. A test that is skipped or renamed counts as a failure here.
sudo env -u MENTAT_TESTS_PART "PATH=$PATH" PYTHONDONTWRITEBYTECODE=1 "$PWD/.venv/bin/python" -m pytest -q -p no:cacheprovider \
  tests/test_sietch_inventory.py tests/test_sietch.py::test_what_only_root_reads_is_closed_but_for_what_is_opened \
  tests/test_hands_off.py::test_a_calculation_cannot_change_kernel_settings | tee /dev/stderr | grep "^4 passed in " >/dev/null
