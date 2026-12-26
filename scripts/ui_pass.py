#!/usr/bin/env python3
"""Let the merge queue and main reuse a UI check that already passed on the very same code (docs/merge-queue.md).

  ui_pass.py hash                 print the hash of everything a picture or its score depends on, at HEAD
  ui_pass.py find REF             print the run id whose pass covers this queue commit, or nothing
  ui_pass.py mockups REF          print the run id whose drawn mockups this queue commit can start from, or nothing
  ui_pass.py merged SHA           print the run id whose pass covers this commit on main, or nothing

The PR's run uploads an artifact named `ui-pass-<hash>` after its gate passed. In the queue, `find` takes the PR number
from the queue branch, looks only at real-vscode runs that passed for that PR's own head commit in this repo (never a
fork's), and accepts one only if it left the hash the queue commit has. Any doubt (main changed an input, another VS Code
version, an API error, an odd branch name) finds nothing, and the queue draws everything again.
The queue moves main to the very commit it tested. So `merged` takes the queue's own passed run on that commit: its pass
if it drew everything, else the pass of the PR it took over, found again with the same rules.
`mockups` takes the same runs of the PR, whatever main changed since: fidelity.mjs checks each mockup before it uses it.
`find`, `mockups` and `merged` need GITHUB_REPOSITORY, GITHUB_TOKEN; all need VSCODE_VERSION.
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
SHARDS = 12  # the workflow's draw jobs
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
    return next((r["id"] for r in queued(api, ref) if left(api, r, f"ui-pass-{want}")), None) if want else None


def mockups(api: pw.Api, ref: str, want: str) -> int | None:
    return next((r["id"] for r in queued(api, ref) if left(api, r, "mockups")), None) if want else None


def queued(api: pw.Api, ref: str, workflow: str = WORKFLOW) -> list[dict]:
    """The runs that passed on the head commit of the PR behind this queue branch."""
    m = re.fullmatch(r"(?:refs/heads/)?gh-readonly-queue/main/pr-(\d+)-[0-9a-f]{40}", ref)
    return passed(api, api.get(f"/repos/{api.repo}/pulls/{m[1]}")["head"]["sha"], "pull_request", workflow) if m else []


def merged(api: pw.Api, sha: str, want: str) -> int | None:
    if not re.fullmatch(r"[0-9a-f]{40}", sha) or not want:
        return None
    for r in passed(api, sha, "merge_group"):
        run = r["id"] if left(api, r, f"ui-pass-{want}") else find(api, r.get("head_branch") or "", want)
        if run and has_pictures(api, run):
            return run
    return None


def passed(api: pw.Api, sha: str, event: str, workflow: str = WORKFLOW) -> list[dict]:
    """This repo's runs of the workflow that passed on this commit, never a fork's."""
    runs = api.get(f"/repos/{api.repo}/actions/workflows/{workflow.rsplit('/', 1)[1]}/runs?head_sha={sha}&event={event}&status=success&per_page=20")
    return [r for r in runs["workflow_runs"]
            if (r["head_sha"], r["event"], r["conclusion"], r["path"].split("@")[0]) == (sha, event, "success", workflow)
            and (r.get("head_repository") or {}).get("full_name") == api.repo]


def left(api: pw.Api, run: dict, name: str) -> bool:
    """Did this run leave this artifact?"""
    found = api.get(f"/repos/{api.repo}/actions/runs/{run['id']}/artifacts?name={name}")["artifacts"]
    return any(a["name"] == name and not a["expired"] for a in found)


def has_pictures(api: pw.Api, run: int) -> bool:
    """Every draw job's pictures are still there: main scores them again."""
    found = api.get(f"/repos/{api.repo}/actions/runs/{run}/artifacts?per_page=100")["artifacts"]
    return {f"shard-{i}" for i in range(1, SHARDS + 1)} <= {a["name"] for a in found if not a["expired"]}


def main(argv: list[str]) -> int:
    vscode = os.environ.get("VSCODE_VERSION", "")
    if argv == ["hash"]:
        print(input_hash(vscode))
    elif len(argv) == 2 and argv[0] in ("find", "mockups", "merged"):
        look = {"find": find, "mockups": mockups, "merged": merged}[argv[0]]
        try:
            print(look(pw.Api(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]), argv[1], input_hash(vscode)) or "")
        except Exception as e:  # noqa: BLE001  the workflow warns and runs the full check
            print(f"could not look for a pass: {type(e).__name__}: {e}", file=sys.stderr)
            return 1
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
