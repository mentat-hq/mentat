#!/usr/bin/env python3
"""One more try for a test that failed by chance in the merge queue. Run by scripts/ci_pytest.sh after a red pytest.

Only in the queue, where such a failure throws a finished pull request out: its own run passed the same tests. At most
MOST failed tests, each once and alone. Each that passes then is named on the run, and the flake ledger lists it
(scripts/flake_ledger.py). Anything else stays red. An experiment (docs/merge-queue.md): after ENDS nothing is tried again.

  python scripts/ci_retry.py PYTEST_EXIT_CODE      exits 0 if every failed test passed this time, else 1
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MOST, SECONDS, ENDS, TITLE = 3, 120, date(2027, 1, 4), "Passed on the second try"


def why_not(event: str, code: int, failed: list[str], today: date) -> str:
    if event != "merge_group":
        return "only the merge queue tries again"
    if today > ENDS:
        return f"the trial ended on {ENDS}"
    if code != 1:
        return f"pytest ended with {code}, which is more than failed tests"
    if not failed or not all("::" in name for name in failed):
        return "pytest named no failed test"
    return f"{len(failed)} tests failed, more than {MOST}" if len(failed) > MOST else ""


def passes(name: str) -> bool:
    """Alone, in a new process. A test that is skipped this time has not passed."""
    env = {k: v for k, v in os.environ.items() if k != "MENTAT_TESTS_PART"}
    try:
        run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", name], cwd=ROOT, env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=SECONDS)
    except subprocess.TimeoutExpired:
        print(f"{name}: not done after {SECONDS} s")
        return False
    print(run.stdout)
    return run.returncode == 0 and re.search(r"^1 passed\b", run.stdout, re.M) is not None


def main(code: int) -> int:
    said = ROOT / ".pytest_cache/v/cache/lastfailed"
    failed = sorted(json.loads(said.read_text(encoding="utf-8"))) if said.exists() else []
    if no := why_not(os.environ.get("GITHUB_EVENT_NAME", ""), code, failed, datetime.now(timezone.utc).date()):
        print(f"No second try: {no}")
        return 1
    print(f"Once more, each alone: {', '.join(failed)}", flush=True)
    if not all([passes(name) for name in failed]):
        return 1
    for name in failed:
        print(f"::warning title={TITLE}::" + name.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A"))
    return 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1])))
