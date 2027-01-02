"""GitHub runs the Python tests in parts and the page's own checks beside the recipes: nothing may fall between them."""
import os
import re
import subprocess
import sys
from pathlib import Path

import conftest
import pytest

ROOT = Path(__file__).resolve().parent.parent
CI = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")


def _names(part=""):
    env = os.environ | {"MENTAT_TESTS_PART": part}
    run = subprocess.run([sys.executable, "-m", "pytest", "-q", "--collect-only", "-p", "no:cacheprovider", "tests/test_ci_pass.py", "tests/test_ci_guards.py"],
                         cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    return run, [x for x in run.stdout.splitlines() if "::" in x]


def test_every_test_is_in_exactly_one_part():
    parts = [_names(f"{k}/3")[1] for k in (1, 2, 3)]
    assert all(parts) and sorted(sum(parts, [])) == sorted(_names()[1])


def test_the_cases_of_a_test_stay_together():
    assert conftest._part_of("tests/test_a.py::test_b[x-1]", 3) == conftest._part_of("tests/test_a.py::test_b[y]", 3) == conftest._part_of("tests/test_a.py::test_b", 3)


@pytest.mark.parametrize("part", ["0/3", "4/3", "3", "a/b", "1/3 "])
def test_a_wrong_part_stops_the_run(part):
    run, _ = _names(part)
    assert run.returncode and "expected K/N" in run.stdout + run.stderr


def test_ci_runs_every_part():
    parts = re.search(r"\n        part: \[(.*?)\]", CI)[1].split(", ")
    assert parts == [f"{k}/{len(parts)}" for k in range(1, len(parts) + 1)]
    assert "MENTAT_TESTS_PART: ${{ matrix.part }}\n        run: scripts/ci_pytest.sh" in CI


def test_ci_runs_every_check_of_the_page_once():
    """page_browser.mjs and page_start.mjs are what the checks share. page_snowflake.mjs needs a real account, so a person runs it."""
    checks = {p.stem for p in (ROOT / "scripts/uicheck").glob("page*.mjs")} - {"page_browser", "page_start", "page_snowflake"}
    shards = re.search(r"\n        shard: \[(.*?)\]", CI)[1].split(", ")
    lists = re.findall(r"\n            (\d)\) for check in (.*?); do node scripts/uicheck/\$check\.mjs; done ;;", CI)
    assert {k for k, _ in lists} <= set(shards) and len({k for k, _ in lists}) == len(lists)
    assert sorted(" ".join(names for _, names in lists).split()) == sorted(checks)
