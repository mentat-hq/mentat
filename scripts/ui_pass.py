#!/usr/bin/env python3
"""Let the merge queue reuse a UI check that the PR itself already passed on the very same code (docs/merge-queue.md).

  ui_pass.py hash                 print the hash of everything a picture or its score depends on, at HEAD
  ui_pass.py find REF             print the run id whose pass covers this queue commit, or nothing

The PR's run uploads an artifact named `ui-pass-<hash>` after its gate passed. In the queue, `find` takes the PR number
from the queue branch, looks only at real-vscode runs that passed for that PR's own head commit in this repo (never a
fork's), and accepts one only if it left the hash the queue commit has. Any doubt (main changed an input, another VS Code
version, an API error, an odd branch name) finds nothing, and the queue draws everything again.
`find` needs GITHUB_REPOSITORY, GITHUB_TOKEN; both need VSCODE_VERSION.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pr_watch as pw  # noqa: E402  (Api, the GitHub client)

WORKFLOW = ".github/workflows/real-vscode.yml"
# Everything a picture or its score depends on. The agent (src) runs behind the panel, so all of it counts.
INPUTS = ("vscode-extension", "src", "pyproject.toml", "uv.lock", "scripts/uicheck", "scripts/mockups", "scripts/vscode-real-check.mjs",
          "scripts/real-vscode-ci.sh", "scripts/ssh-test-hosts.sh", "tests/ssh_hosts", WORKFLOW, "scripts/ui_pass.py")


def input_hash(vscode: str, root: str | Path = ".") -> str:
    """"" when the VS Code version is unknown: such a run neither leaves a pass nor reuses one."""
    if not re.fullmatch(r"\d+\.\d+\.\d+", vscode):
        return ""
    tree = subprocess.run(["git", "ls-tree", "HEAD", "--", *INPUTS], cwd=root, capture_output=True, text=True, check=True, timeout=30).stdout
    if len(tree.splitlines()) != len(INPUTS):
        return ""
    return hashlib.sha256(f"{vscode}\n{tree}".encode()).hexdigest()


def find(api: pw.Api, ref: str, want: str) -> int | None:
    m = re.fullmatch(r"(?:refs/heads/)?gh-readonly-queue/main/pr-(\d+)-[0-9a-f]{40}", ref)
    if not m or not want:
        return None
    sha = api.get(f"/repos/{api.repo}/pulls/{m[1]}")["head"]["sha"]
    runs = api.get(f"/repos/{api.repo}/actions/workflows/real-vscode.yml/runs?head_sha={sha}&event=pull_request&status=success&per_page=20")
    for r in runs["workflow_runs"]:
        if (r["head_sha"], r["event"], r["conclusion"], r["path"].split("@")[0]) != (sha, "pull_request", "success", WORKFLOW):
            continue
        if (r.get("head_repository") or {}).get("full_name") != api.repo:
            continue
        found = api.get(f"/repos/{api.repo}/actions/runs/{r['id']}/artifacts?name=ui-pass-{want}")["artifacts"]
        if any(a["name"] == f"ui-pass-{want}" and not a["expired"] for a in found):
            return int(r["id"])
    return None


def main(argv: list[str]) -> int:
    vscode = os.environ.get("VSCODE_VERSION", "")
    if argv == ["hash"]:
        print(input_hash(vscode))
    elif len(argv) == 2 and argv[0] == "find":
        try:
            print(find(pw.Api(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]), argv[1], input_hash(vscode)) or "")
        except Exception as e:  # noqa: BLE001  the workflow warns and runs the full check
            print(f"could not look for the PR's pass: {type(e).__name__}: {e}", file=sys.stderr)
            return 1
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
