"""Runs the label clean-up step of issue-triage.yml against a fake `gh`."""

import os
import re
import subprocess
import textwrap
from pathlib import Path

import pytest

WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/issue-triage.yml"


def cleanup_script() -> str:
    block = re.search(r"run: \|\n((?: {10}.*\n)+)", WORKFLOW.read_text())  # the first step's script
    script = textwrap.dedent(block.group(1))
    assert script.rstrip().endswith("done"), "extraction stopped short of the clean-up loop's end"
    return script


def run_cleanup(tmp_path: Path, fake_gh: str) -> subprocess.CompletedProcess:
    gh = tmp_path / "gh"
    gh.write_text(f"#!/bin/sh\n{fake_gh}\n")
    gh.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}", "REPO": "o/r"}
    return subprocess.run(["bash", "-c", cleanup_script()], env=env, capture_output=True, text=True)


@pytest.mark.parametrize("labels, deleted", [
    (["parked", "needs-triage"], []),
    (["parked", "bug", "effort: M"], ["bug", "effort: M"]),
])
def test_label_cleanup_passes_with_and_without_matches(tmp_path, labels, deleted):
    listed = " ".join(f"'{name}'" for name in labels)
    run = run_cleanup(tmp_path, f'case "$*" in *DELETE*) ;; *) printf "%s\\n" {listed} ;; esac')
    assert run.returncode == 0, run.stderr
    assert run.stdout.splitlines() == [f"deleted label {name}" for name in deleted]


def test_label_cleanup_fails_when_the_label_list_fails(tmp_path):
    assert run_cleanup(tmp_path, "exit 1").returncode != 0
