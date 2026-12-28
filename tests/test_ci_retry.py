"""The merge queue's second try (scripts/ci_retry.py): when it happens, and that a test which fails again stays red."""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import ci_retry  # noqa: E402

ONE = ["tests/test_a.py::test_b"]


@pytest.mark.parametrize("event,code,failed,late,why", [
    ("merge_group", 1, ONE, 0, ""), 
    ("pull_request", 1, ONE, 0, "only the merge queue"), ("push", 1, ONE, 0, "only the merge queue"),
    ("", 1, ONE, 0, "only the merge queue"), ("merge_group", 1, ONE * 2, 0, "2 tests failed"),
    ("merge_group", 2, ONE, 0, "ended with 2"), ("merge_group", 1, [], 0, "no failed test"),
    ("merge_group", 1, ["tests/test_a.py"], 0, "no failed test"), ("merge_group", 1, ONE, 1, "ended on"),
])
def test_when_there_is_a_second_try(event, code, failed, late, why):
    said = ci_retry.why_not(event, code, failed, ci_retry.ENDS + timedelta(days=late))
    assert why in said if why else said == ""


@pytest.fixture
def project(tmp_path, monkeypatch):
    """Tests of its own. The shaky one passes from its second run on."""
    (tmp_path / "test_it.py").write_text(
        "import os, pathlib, pytest\nseen = pathlib.Path(__file__).with_name('seen')\n"
        "def test_shaky():\n    assert 'MENTAT_TESTS_PART' not in os.environ\n    was = seen.exists()\n    seen.touch()\n    assert was\n"
        "def test_broken(): assert False\ndef test_left_out(): pytest.skip('no')\ndef test_slow():\n    import time\n    time.sleep(30)\n")
    monkeypatch.setattr(ci_retry, "ROOT", tmp_path)
    monkeypatch.setattr(ci_retry, "ENDS", date.max)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "merge_group")
    monkeypatch.setenv("MENTAT_TESTS_PART", "2/3")

    def run(*names, code=1):
        cache = tmp_path / ".pytest_cache/v/cache"
        cache.mkdir(parents=True, exist_ok=True)
        (cache / "lastfailed").write_text(json.dumps({f"test_it.py::{n}": True for n in names}))
        return ci_retry.main(code)
    return run


def test_a_test_that_passes_this_time_is_named(project, tmp_path, capsys):
    (tmp_path / "seen").touch()
    assert project("test_shaky") == 0
    assert f"::warning title={ci_retry.TITLE}::test_it.py::test_shaky\n" in capsys.readouterr().out


@pytest.mark.parametrize("names", [["test_shaky"], ["test_broken"], ["test_left_out"], ["test_gone"]])
def test_one_that_fails_again_stays_red_and_is_not_named(project, names, capsys):
    assert project(*names) == 1
    assert "::warning" not in capsys.readouterr().out


def test_two_failed_tests_stay_red(project, tmp_path):
    (tmp_path / "seen").touch()
    (tmp_path / "test_it.py").write_text("def test_shaky(): pass\ndef test_other(): pass\n")
    assert project("test_other", "test_shaky") == 1


def test_one_that_does_not_end_stays_red(project, monkeypatch, capsys):
    monkeypatch.setattr(ci_retry, "SECONDS", 1)
    assert project("test_slow") == 1
    assert "not done after 1 s" in capsys.readouterr().out


def test_only_a_test_can_make_the_tests_fail():
    """What fails after the tests ends with 1 too, but is named nowhere: beside one shaky test it would pass unseen."""
    said = (ROOT / "tests/conftest.py").read_text(encoding="utf-8")
    assert "pytest_sessionfinish" not in said and "pytest_unconfigure" not in said


def test_no_second_try_outside_the_queue(project, tmp_path, monkeypatch):
    (tmp_path / "seen").touch()
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    assert project("test_shaky") == 1


def test_the_tests_script_ends_with_what_the_second_try_said():
    said = (ROOT / "scripts/ci_pytest.sh").read_text(encoding="utf-8")
    assert "set -euo pipefail" in said and '|| code=$?' in said
    assert 'if [ "$code" != 0 ]; then uv run --group dev python scripts/ci_retry.py "$code"; fi' in said
