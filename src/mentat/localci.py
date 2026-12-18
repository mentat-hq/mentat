"""Run the project's CI checks locally before a push (#localci).

Finding out from GitHub minutes later that CI failed means the worker has moved on and lost the context. So the
harness runs the same commands first, in the worker's folder, and refuses the push while one fails.

Where the commands come from: `.mentat/ci` (one command per line) wins. Otherwise the `run:` steps of the CI
workflow's job named `checks` (else the only job, else the first job of a workflow that runs on pull requests),
from `.github/workflows/*.yml`. Steps that use an action (`uses:`), have an `if:`, or need GitHub's `${{ }}`
values are skipped: they set up the runner, which this machine already is.
"""
from __future__ import annotations

import re
from pathlib import Path

DEFAULT_TIMEOUT = 600


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _scalar(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        return v[1:-1]
    return v


def parse_jobs(text: str) -> tuple[dict[str, dict], bool]:
    """{job: {"timeout": minutes|None, "steps": [{"name", "run", "uses", "if"}]}} and whether the workflow runs on
    pull requests. A small reader for the GitHub workflow layout, not a full YAML parser."""
    lines = text.splitlines()
    on_pr = bool(re.search(r"^\s*(?:on:.*\bpull_request\b|pull_request\s*:|-\s*pull_request\b)", text, re.M))
    jobs: dict[str, dict] = {}
    i, n = 0, len(lines)
    while i < n and not re.match(r"^jobs:\s*$", lines[i]):
        i += 1
    i += 1
    job_indent = None
    job = None
    step = None
    steps_indent = None
    while i < n:
        raw = lines[i]
        if not raw.strip() or raw.lstrip().startswith("#"):
            i += 1
            continue
        ind = _indent(raw)
        if ind == 0:
            break
        s = raw.strip()
        if job_indent is None:
            job_indent = ind
        if ind == job_indent and s.endswith(":"):
            job = {"timeout": None, "steps": []}
            jobs[s[:-1].strip()] = job
            step, steps_indent = None, None
            i += 1
            continue
        if job is None:
            i += 1
            continue
        m = re.match(r"timeout-minutes:\s*(\d+)", s)
        if m and ind == job_indent + 2:
            job["timeout"] = int(m.group(1))
        if s == "steps:":
            steps_indent = ind
            i += 1
            continue
        if steps_indent is not None and ind > steps_indent:
            body = s
            if s.startswith("- "):
                step = {"name": "", "run": "", "uses": "", "if": ""}
                job["steps"].append(step)
                body = s[2:].strip()
                key_indent = ind + 2
            else:
                key_indent = ind
            m = re.match(r"([A-Za-z_-]+):\s*(.*)$", body)
            if step is not None and m:
                key, val = m.group(1), m.group(2)
                if key == "run" and val.strip() in ("|", ">", "|-", ">-", "|+"):
                    block = []
                    i += 1
                    while i < n and (not lines[i].strip() or _indent(lines[i]) > key_indent):
                        block.append(lines[i])
                        i += 1
                    pad = min((_indent(b) for b in block if b.strip()), default=0)
                    step["run"] = "\n".join(b[pad:] for b in block).strip("\n")
                    continue
                if key in ("name", "run", "uses", "if"):
                    step[key] = _scalar(val)
        i += 1
    return jobs, on_pr


def commands(root: Path) -> tuple[list[tuple[str, str]], int, str]:
    """([(name, command)], timeout in seconds, where they came from). Empty list when there is nothing to run."""
    root = Path(root)
    custom = root / ".mentat" / "ci"
    if custom.is_file():
        cmds = [(ln.strip()[:40], ln.strip()) for ln in custom.read_text(errors="replace").splitlines()
                if ln.strip() and not ln.strip().startswith("#")]
        return cmds, DEFAULT_TIMEOUT, ".mentat/ci"
    wf_dir = root / ".github" / "workflows"
    files = sorted(list(wf_dir.glob("*.yml")) + list(wf_dir.glob("*.yaml"))) if wf_dir.is_dir() else []
    pick = None
    for f in files:
        try:
            jobs, on_pr = parse_jobs(f.read_text(errors="replace"))
        except OSError:
            continue
        if "checks" in jobs:
            pick = (f, "checks", jobs["checks"])
            break
        if on_pr and jobs and pick is None:
            name = next(iter(jobs))
            pick = (f, name, jobs[name])
    if pick is None:
        return [], DEFAULT_TIMEOUT, ""
    f, name, job = pick
    cmds = []
    for k, st in enumerate(job["steps"], 1):
        run = st.get("run", "")
        if not run or st.get("uses") or st.get("if") or "${{" in run:
            continue
        cmds.append((st.get("name") or run.splitlines()[0][:40] or f"step {k}", run))
    timeout = (job["timeout"] or DEFAULT_TIMEOUT // 60) * 60
    return cmds, timeout, f"{f.relative_to(root).as_posix()} job {name}"
