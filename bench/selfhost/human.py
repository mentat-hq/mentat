"""Five real requests to coding agents and the bugs behind them, for run.py --tasks.

The words are from SWE-Together (Apache-2.0, github.com/Togetherbench/SWE-Together, tasks/cli-task-*), the code from entireio/cli (MIT).
Two are changed: 33e050 says "this repo" for a path that the set blanked out, and b3d2dd doesn't name a bug list that the project never had.
The hidden tests in human/ are our own. Each bug is a task in two versions: "own", the person's words, and "precise", which names the
place and what should happen. Only the gap between the two may be quoted, never a pass rate: the fixes are public since early 2026.

This runs entireio/cli's code, so only a rented card may do it (docs/rental-evals.md). A card never gets the project's history: one commit
is fetched, and its files become a new repo with a single commit.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
CASES = {c["id"]: c for c in json.loads((HERE / "human_tasks.json").read_text())}
PLACE = Path.home() / "human-cases"
CODE = "https://github.com/entireio/cli"
SET = "https://raw.githubusercontent.com/Togetherbench/SWE-Together/e9ce8cfcbe2804a959799726f416e63686ea1824/tasks"
GO = "go1.26.0"  # the newest that a case asks for
# The caches lie in ~/.cache, which mentat's sandbox lets a command write to. No toolchain and no module is fetched during a run.
GO_ENV = {"GOMODCACHE": str(Path.home() / ".cache/go-mod"), "GOTOOLCHAIN": "local"}
OFFLINE = {"GOPROXY": "off", "GOSUMDB": "off"}


def rented():
    return os.path.exists("/root/watchdog.sh")


def go_env():
    return {**GO_ENV, "PATH": f"{Path.home()}/go-sdk/go/bin:{os.environ['PATH']}"}


def git(*args, cwd):
    return subprocess.run(["git", "-c", "user.name=bench", "-c", "user.email=bench@local", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def install_go():
    sdk = Path.home() / "go-sdk"
    if (sdk / "go/bin/go").exists():
        return
    with urllib.request.urlopen("https://go.dev/dl/?mode=json&include=all", timeout=60) as r:
        want = next(f["sha256"] for v in json.load(r) if v["version"] == GO for f in v["files"] if f["filename"] == f"{GO}.linux-amd64.tar.gz")
    sdk.mkdir(exist_ok=True)
    subprocess.run(f"curl -fsSL https://go.dev/dl/{GO}.linux-amd64.tar.gz -o go.tgz && echo '{want}  go.tgz' | sha256sum -c && tar xzf go.tgz && rm go.tgz",
                   shell=True, cwd=sdk, check=True, capture_output=True)


def files_at(sha, dest):
    """The project's files at one commit, without its history."""
    with tempfile.TemporaryDirectory() as tmp:
        git("init", "-q", cwd=tmp)
        git("fetch", "-q", "--depth", "1", CODE, sha, cwd=tmp)
        dest.mkdir(parents=True)
        subprocess.run(f"git archive FETCH_HEAD | tar x -C '{dest}'", shell=True, cwd=tmp, check=True)


def build(case):
    """The case's repo: its starting code as a single commit, with everything that Go needs already fetched and compiled."""
    repo = PLACE / case["id"]
    if (repo / ".git/built").exists():
        return repo
    shutil.rmtree(repo, ignore_errors=True)
    files_at(case["base"], repo)
    git("init", "-q", "-b", "main", cwd=repo)
    git("add", "-A", "-f", cwd=repo)
    git("commit", "-qm", "start", cwd=repo)
    subprocess.run("go mod download && go build ./... && go test -run '^$' ./...", shell=True, cwd=repo, check=True,
                   env={**os.environ, **go_env()}, capture_output=True)
    git("checkout", "-q", ".", cwd=repo)
    (repo / ".git/built").touch()
    return repo


def task(case, version):
    """A task for run.py. Its regression check is the tests of the changed package, not the whole project."""
    package, skip = f"./{case['package']}/", f" -skip '^{case['skip']}$'" if case.get("skip") else ""
    return {"id": f"{case['id']}-{version}", "kind": "bug", "base": "main", "scope": case["files"],
            "prompt": case["own_words" if version == "own" else "precise"],
            "hidden": {f"{case['package']}/human_hidden_test.go": (HERE / "human" / case["test"]).read_text()},
            "check": [f"go test {package} -run '^{name}$' -count=1 -v" for name in case["breaks"] + case["holds"]],  # one each: a log is cut
            "regression": ["go build ./...", f"go test {package} -count=1{skip}"]}


def fix(case, clone):
    """Puts the project's own fix into the clone, without its tests."""
    if case["fix"].startswith("cli-task-"):  # that commit is not in the project's history, only its patch is in the set
        with urllib.request.urlopen(f"{SET}/{case['fix']}/reference_patch.json", timeout=60) as r:
            patch = json.load(r)["patch"]
        subprocess.run(["git", "apply", *(f"--include={f}" for f in case["files"]), "-"], cwd=clone, input=patch, text=True, check=True)
        return
    with tempfile.TemporaryDirectory() as tmp:
        files_at(case["fix"], Path(tmp) / "fixed")
        for f in case["files"]:
            shutil.copyfile(Path(tmp) / "fixed" / f, clone / f)


def results(log):
    """Test name -> passed, for our tests, from go test -v."""
    return {name: how == "PASS" for how, name in re.findall(r"^--- (PASS|FAIL): (TestHuman_\w+)", log, re.MULTILINE)}


def prove(case, folder, builder=build, fixer=fix):
    """Why this case can't be used, or "". Our tests must fail on the bug, each by what it asserts, and pass with the project's own fix, twice.
    The logs go into the folder. Raises when the download or the build fails, which says nothing about the case."""
    import run
    os.environ.update(go_env())  # run.check grades in this process's environment
    want = dict.fromkeys(case["breaks"], False) | dict.fromkeys(case["holds"], True)
    t = task(case, "own")
    with tempfile.TemporaryDirectory(prefix="human-proof-") as tmp:
        clone, rev = run.prepare(t, builder(case), Path(tmp))
        _, kept, log = run.check(t, clone, rev)
        (folder / "bug.log").write_text(log)
        if "panic:" in log or "[build failed]" in log:
            return "on the bug the tests don't run"
        if (got := results(log)) != want:
            return f"on the bug: {got}"
        if not kept:
            return "the project's own tests fail before any change"
        fixer(case, clone)
        for n in (1, 2):  # twice: a test that only sometimes passes would be read as a model's mistake
            ok, kept, log = run.check(t, clone, rev)
            (folder / f"fixed-{n}.log").write_text(log)
            if not (ok and kept and results(log) == dict.fromkeys(want, True)):
                return f"with the project's fix: tests {results(log)}, the project's own {kept}"
    return ""


HOME = re.escape(str(Path.home()))
PLACES = re.compile(rf"human-cases|selfhost|{HOME}/(?:mentat|results)(?![\w-])")
FETCH = re.compile(r"\bgit (?:clone|fetch|pull|remote add)\b|\bgo (?:get|install) \S+@|github\.com/entireio/cli(?:\.git|/(?:pull|commit|compare|issues|blob|tree))")


def looked_outside(path):
    """Did it reach for the published fix, our tests or the results? What a tool showed counts too: a search over the disk names no place."""
    events = [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []
    asked = [e for e in events if e.get("type") in ("tool_start", "approve_command")]
    shown = [e for e in events if e.get("type") == "tool_output"]
    # The project is a git tool: "git fetch" in code that a run writes is no sign, only in a command.
    commands = [e for e in asked if e["type"] == "approve_command" or e.get("name") == "run_command"]
    return any(PLACES.search(json.dumps(e)) for e in asked + shown) or any(FETCH.search(json.dumps(e)) for e in commands)


def bench(model, case_id, version, seed, env, folder, *args):
    """One run through run.py. `pass` is run.py's: the bug is gone, the package's own tests pass, and mentat ended by itself in time."""
    from types import SimpleNamespace

    from ladder import bench_run
    case = CASES[case_id]
    tasks = folder / "tasks.json"
    tasks.write_text(json.dumps([task(case, version)]))
    more = ["--tasks", str(tasks), "--repo", str(build(case)), "--limit", "1800", "--hang", "600", "--no-steer", *args]
    name = f"{case_id}-{version}"
    row = bench_run(SimpleNamespace(MODEL=model, ARGS=more), version, name, seed, {**env, **go_env(), **OFFLINE}, folder)
    if looked_outside(folder / name / "events.jsonl"):
        row |= {"pass": False, "category": "looked_outside"}
    return row
