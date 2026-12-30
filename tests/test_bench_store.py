"""Rented evals from GitHub: scripts/bench_store.sh against a small S3 stand-in, and what evals.yml may hold."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import textwrap
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
needs_tools = pytest.mark.skipif(not os.environ.get("CI") and not all(map(shutil.which, ("age", "zstd", "curl"))), reason="needs age, zstd, curl")


@pytest.fixture
def bucket():
    files: dict[str, bytes] = {}

    class S3(BaseHTTPRequestHandler):
        def answer(self, code, body=b""):
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_PUT(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if "AWS4-HMAC-SHA256 Credential=ID/" not in self.headers["Authorization"]:
                return self.answer(403, b"<Error><Code>SignatureDoesNotMatch</Code></Error>" if "/BROKEN" in self.headers["Authorization"].replace("=", "/") else
                                   b"<Error><Code>AccessDenied</Code></Error>")
            if self.path in files and self.headers["If-None-Match"] == "*":
                return self.answer(412)
            files[self.path] = body
            return self.answer(200)

        def do_DELETE(self):
            files.pop(self.path)
            self.answer(204)

        def do_GET(self):
            if "?" in self.path:
                keys = "".join(f"<Contents><Key>{k.rsplit('/', 1)[1]}</Key></Contents>" for k in files)
                return self.answer(200, f"<List><IsTruncated>false</IsTruncated>{keys}</List>".encode())
            return self.answer(200, files[self.path]) if self.path in files else self.answer(404)

        def log_message(self, *_):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), S3)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/evals", files
    srv.shutdown()


@needs_tools
def test_a_result_comes_back_and_is_unreadable_without_the_key(tmp_path, bucket):
    url, files = bucket
    conf = tmp_path / ".config/mentat"
    conf.mkdir(parents=True)
    key = subprocess.run(["age-keygen", "-o", str(conf / "bench-store.key")], check=True, capture_output=True, text=True)
    env = {"HOME": str(tmp_path), "TMPDIR": str(tmp_path), "PATH": os.environ["PATH"], "BENCH_STORE_URL": url, "AWS_ACCESS_KEY_ID": "ID",
           "AWS_SECRET_ACCESS_KEY": "s3cret", "BENCH_STORE_PUBLIC": key.stderr.split()[-1]}

    def store(*args):
        return subprocess.run(["bash", str(ROOT / "scripts/bench_store.sh"), *args], check=False, env=env,
                              capture_output=True, text=True, timeout=60)

    run = tmp_path / "gh-a-vast-low"
    run.mkdir()
    (run / "summary.json").write_text('{"results": "PLAINTEXT"}')
    r = store("put", str(run), "a.age")
    assert r.returncode == 0, r.stderr
    assert b"PLAINTEXT" not in files["/evals/a.age"] and b"age-encryption" in files["/evals/a.age"]
    assert store("list").stdout.split() == ["a.age"]
    assert store("get", "a.age", str(tmp_path / "back")).returncode == 0
    assert (tmp_path / "back/gh-a-vast-low/summary.json").read_text() == '{"results": "PLAINTEXT"}'
    assert "already there" in store("get", "a.age", str(tmp_path / "back")).stderr
    before = files["/evals/a.age"]
    assert store("put", str(run), "a.age").returncode == 1 and files["/evals/a.age"] == before  # never replaced
    env["AWS_ACCESS_KEY_ID"] = "OTHER"
    assert store("put", str(run), "b.age").returncode == 1


@needs_tools
def test_a_cloud_session_opens_new_results_and_no_old_ones(tmp_path, bucket):
    url, files = bucket

    def key():
        made = subprocess.run(["age-keygen"], check=True, capture_output=True, text=True)
        return made.stdout.splitlines()[-1], made.stderr.split()[-1]

    (owner, owner_public), (reader, reader_public) = key(), key()
    conf = tmp_path / ".config/mentat"
    conf.mkdir(parents=True)
    (conf / "bench-store.key").write_text(owner + "\n")
    base = {"HOME": str(tmp_path), "TMPDIR": str(tmp_path), "PATH": os.environ["PATH"], "BENCH_STORE_URL": url}
    writer = base | {"AWS_ACCESS_KEY_ID": "ID", "AWS_SECRET_ACCESS_KEY": "s"}
    cloud = base | {"HOME": str(tmp_path / "cloud"), "BENCH_STORE_READ_ID": "READER", "BENCH_STORE_READ_SECRET": "s", "BENCH_STORE_READ_KEY": reader}

    def store(env, *args):
        return subprocess.run(["bash", str(ROOT / "scripts/bench_store.sh"), *args], check=False, env=env, capture_output=True, text=True, timeout=60)

    run = tmp_path / "gh-a-vast-low"
    run.mkdir()
    (run / "summary.json").write_text("{}")
    os.mkfifo(run / "pipe")
    assert store(writer | {"BENCH_STORE_PUBLIC": owner_public}, "put", str(run), "old.age").returncode == 0
    assert store(writer | {"BENCH_STORE_PUBLIC": f"{owner_public} {reader_public}"}, "put", str(run), "new.age").returncode == 0
    for who, env in (("owner", writer), ("cloud", cloud)):
        assert store(env, "get", "new.age", str(tmp_path / who)).returncode == 0
        assert (tmp_path / who / "gh-a-vast-low/summary.json").read_text() == "{}" and not (tmp_path / who / "gh-a-vast-low/pipe").exists()
    old = store(cloud, "get", "old.age", str(tmp_path / "closed"))
    assert old.returncode == 1 and "doesn't open old.age" in old.stderr and not (tmp_path / "closed").exists()
    assert store(cloud | {"BENCH_STORE_PUBLIC": reader_public}, "put", str(run), "forged.age").returncode == 1 and "/evals/forged.age" not in files
    assert not list(tmp_path.glob("tmp.*"))  # its copy of the key is gone


@needs_tools
def test_the_key_for_cloud_sessions_must_not_write(tmp_path, bucket):
    url, files = bucket
    copied = tmp_path / "copied"
    (tmp_path / "wl-copy").write_text(f'#!/bin/sh\n[ "$1" = --clear ] && echo cleared >>{copied} || cat >{copied}\n')
    (tmp_path / "wl-copy").chmod(0o755)
    env = {"HOME": str(tmp_path), "TMPDIR": str(tmp_path), "PATH": f"{tmp_path}:{os.environ['PATH']}", "BENCH_STORE_URL": url, "WAYLAND_DISPLAY": "x"}

    def make(key_id):
        return subprocess.run(["bash", str(ROOT / "scripts/dev/bench_read_key.sh")], check=False, env=env, input=f"{key_id}\ns3cret\n\n",
                              capture_output=True, text=True, timeout=60)

    for refused in ("ID", "BROKEN"):  # one that writes, and one whose refusal says nothing about writing
        made = make(refused)
        assert made.returncode == 1 and "may be able to write" in made.stderr and not files and not copied.exists()
    reads = make("READER")
    assert reads.returncode == 0, reads.stderr
    assert not files and re.search(r"^age1[0-9a-z]{58}$", reads.stdout.splitlines()[-1])
    assert "s3cret" not in reads.stdout and "AGE-SECRET" not in reads.stdout and not list(tmp_path.glob("tmp.*"))
    assert copied.read_text().endswith("\ncleared\n")
    assert re.findall(r"^(BENCH_STORE_\w+)=\S+$", copied.read_text(), re.M) == ["BENCH_STORE_URL", "BENCH_STORE_READ_ID", "BENCH_STORE_READ_SECRET", "BENCH_STORE_READ_KEY"]
    del env["WAYLAND_DISPLAY"]
    piped = make("READER")
    assert piped.returncode == 1 and "AGE-SECRET" not in piped.stdout + piped.stderr  # never into a log


def test_the_vast_key_is_taken_out_of_the_results(tmp_path):
    text = (ROOT / ".github/workflows/evals.yml").read_text()
    step = text.split("- name: No card of this run is left")[1].split("run: |\n", 1)[1].split("          for _ in")[0]
    folder = tmp_path / ".cache/mentat-bench/results/gh-x-vast-low/a b"
    folder.mkdir(parents=True)
    for key in ("ab/1.2" * 12, ""):
        (folder / "launcher.log").write_text("Bearer " + "ab/1.2" * 12 + ", ok\n")
        (folder / "rows.jsonl").write_text("{}\n")
        r = subprocess.run(["bash", "-eo", "pipefail", "-c", textwrap.dedent(step)], env={"PATH": os.environ["PATH"], "HOME": str(tmp_path), "VAST_API_KEY": key})
        assert r.returncode == 0 and (folder / "rows.jsonl").read_text() == "{}\n"
        assert ("(key), ok" in (folder / "launcher.log").read_text()) == bool(key)


def test_the_workflow_keeps_keys_on_main_and_inputs_out_of_the_shell():
    text = (ROOT / ".github/workflows/evals.yml").read_text()
    assert "environment: evals\n" in text and "MENTAT_LAUNCHER: gh-${{ github.run_id }}" in text
    assert "    if: github.ref == 'refs/heads/main' && github.event_name == 'workflow_dispatch' && github.triggering_actor == 'reshdesu'\n" in text
    assert "pull_request" not in text and "upload-artifact" not in text
    assert re.search(r"BENCH_STORE_PUBLIC: \$\{\{ vars\.BENCH_STORE_PUBLIC \}\} age1[0-9a-z]{58}\n", text)  # the owner's key, and the cloud sessions'
    assert all(re.search(r"@[0-9a-f]{40}\b", x) for x in text.splitlines() if "uses:" in x)
    steps = text.split("    steps:\n")[1]
    assert set(re.findall(r"\$\{\{ (\w+)", steps)) == {"secrets", "vars", "github", "job"}
    assert set(re.findall(r"\$\{\{ (github\S*)", steps)) == {"github.token"}
    for step in steps.split("\n      - ")[1:]:
        assert not ("VAST_API_KEY" in step and re.search(r"[*&]store", step))  # no step holds both keys
    for name in ("No card of this run is left", "Encrypt and store the results", "What Claude reads"):
        assert f"- name: {name}\n        if: always()\n" in steps
    others = [p.name for p in (ROOT / ".github/workflows").glob("*.yml") if "environment: evals" in p.read_text()]
    assert others == ["evals.yml"]
    assert set(re.findall(r"\bgit ([a-z-]+)", steps)) == {"fetch", "rev-parse", "show"} and "ref:" not in steps  # the code under test never runs beside the keys
    order = [steps.index(x) for x in ("bench_store.sh list", "vast.py run", "- name: No card of this run", "bench_store.sh put")]
    assert order == sorted(order)


@pytest.mark.skipif(not shutil.which("jq"), reason="needs jq")
def test_the_daily_limit_adds_up_what_earlier_runs_cost_or_may_cost(tmp_path):
    text = (ROOT / ".github/workflows/evals.yml").read_text()
    assert "run-name: \"${{ inputs.run }} (${{ inputs.pr && format('PR {0}, ', inputs.pr) }}up to $${{ inputs.cap }})\"" in text
    script = textwrap.dedent(text.split("- name: At most $5 for a pull request, or $20 in 24 hours")[1].split("run: |")[1].split("\n", 1)[1].split("      - name:")[0])
    assert script.count("limit=20 ") == 1
    script = script.replace("limit=20 ", "limit=10 ")  # counted out below with runs of $1
    (tmp_path / "gh").write_text('#!/bin/sh\ncase "$2" in *actions/runs/*/jobs?filter=all*) id=${2#*actions/runs/}; jq "$4" "$RUNS-${id%%/*}" ;;\n*evals.yml/runs*created=%3E%3D"$SINCE"*T*Z) cat "$RUNS" ;;\n*pulls/7) echo 2025-01-02T03:04:05Z ;; *pulls/9) case "$4" in *'"open"'*) ;; *) echo 2025-01-02T03:04:05Z ;; esac ;; --paginate) case "$3" in *pulls/[79]/commits*) echo aaa; echo bbb ;; *) exit 1 ;; esac ;; *) exit 1 ;; esac\n')
    (tmp_path / "gh").chmod(0o755)
    # A job's log comes through curl: -f, so that an error page is no log. A file "cut" ends it halfway.
    (tmp_path / "curl").write_text('#!/bin/sh\n[ "$1" = -sSfL ] || exit 9\ncase "$*" in *"Bearer t0ken https://api/repos/o/r/actions/jobs/3/logs") cat "$RUNS-log-3" && [ ! -e "$RUNS-cut" ] ;; *) exit 22 ;; esac\n')
    (tmp_path / "curl").chmod(0o755)
    assert "--max-time" in script and "--location-trusted" not in script  # that would hand the token to the log's host
    (tmp_path / "sleep").write_text("#!/bin/sh\n")
    assert "sleep 60" in script.split("runs=")[0]
    (tmp_path / "sleep").chmod(0o755)

    def allowed(titles, cap="1", attempt="1", total=None, listed=True, pr="", commit="aaa", status="completed", conclusion="success"):
        runs = [{"id": n, "display_title": t, "status": status, "conclusion": "skipped" if t == "not the owner" else conclusion} for n, t in enumerate(titles, 1)]
        if listed and len(runs) < 50:
            runs.append({"id": 50, "display_title": "me (up to $1)", "conclusion": None})
        (tmp_path / "runs").write_text(json.dumps({"total_count": total or len(runs), "workflow_runs": runs}))
        env = {"PATH": f"{tmp_path}:{os.environ['PATH']}", "RUNS": str(tmp_path / "runs"), "GITHUB_RUN_ID": "50", "CAP": cap,
               "GITHUB_RUN_ATTEMPT": attempt, "GITHUB_REPOSITORY": "o/r", "GITHUB_API_URL": "https://api", "GH_TOKEN": "t0ken", "PR": pr, "COMMIT": commit, "SINCE": "2025-01-02" if pr else "202"}
        return subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=ROOT, env=env, capture_output=True, text=True).returncode == 0

    assert allowed([]) and allowed(["a (up to $1)"] * 9) and not allowed(["a (up to $1)"] * 10)
    assert allowed(["a (up to $0.30)"] * 30) and not allowed(["a (up to $0.30)"] * 31)  # 9.00 and 9.30, plus 1
    assert not allowed(["evals", "x (up to $0) more", "y (up to $-9)", "z (up to $)", "w"] * 2)  # no readable cap: $1 each
    assert allowed(["a (up to $0)"] * 40 + ["a (up to $1)"] * 9 + ["me", "later"])  # this run is number 50
    for n in range(1, 11):
        (tmp_path / f"runs-{n}").write_text('{"total_count": 1, "jobs": [{"conclusion": "skipped", "steps": []}]}')
    assert allowed(["not the owner"] * 10)
    (tmp_path / "runs-1").write_text('{"total_count": 2, "jobs": [{"conclusion": "success", "steps": []}, {"conclusion": "skipped", "steps": []}]}')
    assert not allowed(["not the owner"] + ["a (up to $1)"] * 9)  # someone else re-ran one that had rented
    assert not allowed([], attempt="2") and not allowed([], total=101)
    assert not allowed(["a (up to $1)"], listed=False)  # not in the list yet itself: others may be missing too
    full = ["a (PR 7, up to $1)"] * 5
    assert allowed(full) and not allowed(full, pr="7") and allowed(full[1:], pr="7")  # its $5 is its own
    assert allowed(["a (up to $1)", "a (PR 77, up to $1)", "a (PR 7, up to $1) (up to $1)"] * 5, pr="7")
    assert allowed(["a (PR 7, up to $9)"] * 4, pr="7") and not allowed([], pr="9")  # a refused typo counts $1; closed: refused
    assert "[[ $PR =~ ^([1-9][0-9]*)?$ ]] ||" in text and "pull-requests: write " in text  # 07 would land in the shared daily limit
    ten = ["a (up to $1)"] * 10

    def ended(conclusion, *jobs, status="completed"):  # ten runs, and how its step that rents ended in each try
        for n in range(1, 11):
            steps = [[{"name": "Check", "conclusion": "skipped"}] + [{"name": "Rent, run, destroy", "conclusion": c} for c in j] for j in jobs]
            (tmp_path / f"runs-{n}").write_text(json.dumps({"total_count": len(jobs), "jobs": [{"conclusion": "failure", "steps": s} for s in steps]}))
        return allowed(ten, status=status, conclusion=conclusion)

    assert ended("failure", ["skipped"]) and ended("cancelled", ["skipped"], ["skipped"])  # refused before it rented: $0
    for jobs in ([["failure"]], [["success"]], [["cancelled"]], [[None]], [[]], [], [["success"], ["skipped"]]):  # it may have rented, once
        assert not ended("failure", *jobs)
    assert not ended(None, ["skipped"], status="in_progress") and not ended("success", ["skipped"])
    assert '- name: Rent, run, destroy\n' in text

    def cost(said, gone="success", tries=1, conclusion="success", status="completed", pr=""):  # ten runs with $1 caps
        job = {"id": 3, "conclusion": conclusion, "steps": [{"name": "Rent, run, destroy", "conclusion": conclusion}, {"name": "No card of this run is left", "conclusion": gone}]}
        for n in range(1, 11):
            (tmp_path / f"runs-{n}").write_text(json.dumps({"total_count": tries, "jobs": [job] * tries}))
        (tmp_path / "runs-log-3").write_text("2026-12-27T01:02:03.4Z x\n" + "".join(f"2026-12-27T01:02:03.4Z {x}\n" for x in said))
        return allowed([t.replace("(", f"(PR {pr}, ") for t in ten[:5]] if pr else ten, status=status, conclusion=conclusion, pr=pr)

    spent = ["Run: done, $0.3, and $0.1 for machines that were no use"]
    assert cost(spent) and cost(["Run: stopped: instance is gone, $0.4"], conclusion="failure")
    assert cost(["Run: done, $0.9"]) and not cost(["Run: done, $0.91"])  # 9.00 and 9.10, plus 1
    assert not cost(["Run: done, $1.1"])  # over its cap: what it cost counts
    assert not cost(spent, gone="failure") and not cost(spent, tries=2) and not cost(spent, status="in_progress")
    assert not cost(spent, pr="7")  # its $5 is a sum of caps
    assert not cost([]) and not cost(spent * 2)
    assert cost(["\x1b[36;1mcolors\x1b[0m", *spent])
    (tmp_path / "runs-cut").touch()
    assert not cost(spent)  # the log broke off: the caps count
    (tmp_path / "runs-cut").unlink()
    assert cost(spent)
    (tmp_path / "runs-log-3").unlink()
    assert not allowed(ten)  # no log
    for n in range(1, 11):
        (tmp_path / f"runs-{n}").unlink()
    assert allowed(ten[1:], conclusion="failure") and not allowed(ten, conclusion="failure")  # GitHub doesn't answer: the caps count
    assert not allowed(["a (PR x, up to $1)"] * 10)  # no readable pull request: the shared $10
    assert not allowed([], pr="7", commit="ccc") and not allowed([], pr="8")  # not its code, no such pull request
    (tmp_path / "gh").write_text("#!/bin/sh\nexit 1\n")
    assert not allowed([])  # can't count: no run


@pytest.mark.skipif(not shutil.which("jq"), reason="needs jq")
def test_a_decision_test_without_a_verdict_ends_red(tmp_path):
    text = (ROOT / ".github/workflows/evals.yml").read_text()
    script = textwrap.dedent(text.split("- name: What Claude reads")[1].split("run: |\n", 1)[1])
    out = tmp_path / ".cache/mentat-bench/results/gh-x-vast-low"
    out.mkdir(parents=True)

    (tmp_path / "gh").write_text(f'#!/bin/sh\necho "$2" >>{tmp_path}/told; cat >{tmp_path}/body\n')
    (tmp_path / "gh").chmod(0o755)

    def green(result, what="decision-test", pr="", status="success"):
        file = out / ("summary.json" if what == "tasks" else "verdict.json")
        file.unlink(missing_ok=True)
        if result is not None:
            file.write_text(result)
        env = {"PATH": f"{tmp_path}:{os.environ['PATH']}", "HOME": str(tmp_path), "NAME": "gh-x", "TIER": "low", "WHAT": what, "GITHUB_STEP_SUMMARY": str(tmp_path / "said"),
               "PR": pr, "STATUS": status, "GITHUB_REPOSITORY": "o/r", "GITHUB_RUN_ID": "5"}
        r = subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=ROOT, env=env, capture_output=True, text=True)
        assert r.stdout.startswith("Run: ")  # what it says comes first, either way
        return r.returncode == 0

    assert green('{"verdict": "Stop: low is out", "decided": true}')
    assert not any(map(green, ('{"verdict": "No verdict: 2 of 2 runs failed", "decided": false}', '{"verdict": "No verdict: a run broke", "decided": true}', '{"verdict": "x"}',
                                '{"decided": false}{"decided": true}', "{cut", "", None)))
    assert green('{"results": [{"id": "pr201"}]}', "tasks") and not green('{"results": []}', "tasks") and not green(None, "tasks")
    assert green(None, "install-test")  # its own step has failed then

    (tmp_path / "told").unlink()
    good = '{"verdict": "Keep", "decided": true}'
    assert green(good) and not (tmp_path / "told").exists()  # green, and no pull request to tell
    assert green(good, pr="7") and "Verdict: Keep" in json.loads((tmp_path / "body").read_text())["body"]
    assert not green(None) and "ended without a result" in (tmp_path / "body").read_text()
    assert (tmp_path / "told").read_text().split() == ["repos/o/r/issues/7/comments", "repos/o/r/issues/345/comments"]
    assert not green(None, "install-test", status="failure") and len((tmp_path / "told").read_text().split()) == 3
    (tmp_path / "gh").write_text("#!/bin/sh\nexit 1\n")
    assert green(good, pr="7")  # GitHub's no doesn't turn a good result red


def test_what_is_public_is_short_and_plain(tmp_path):
    spec = importlib.util.spec_from_file_location("public_result", ROOT / "bench/remote/public_result.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    (tmp_path / "vast.json").write_text(json.dumps({"end": "stopped: root@1.2.3.4 said no", "cost": 0.21}))
    (tmp_path / "verdict.json").write_text(json.dumps({"verdict": "low is out\n::warning::[x](http://e.vil) @you " + "k" * 30 + ""}))
    rows = [{"n": 1, "arm": "low", "task": "pr230", "seed": 42, "end": "timeout", "pass": False, "wall_s": 1800, "note": "SECRET"},
            {"n": 2, "arm": "medium", "task": "pr230", "seed": 42, "end": "done", "pass": True, "wall_s": 900}, {"voids": [2]}]
    (tmp_path / "rows.jsonl").write_text("\n".join(map(json.dumps, rows)) + "\n{cut off")
    text = mod.public(tmp_path).splitlines()
    assert text[0] == "Run: stopped: root ... said no, $0.21"
    assert text[1].startswith("Verdict: low is out") and not re.search(r"[\[\]@/]|::|k{9}", text[1])
    assert text[2:] == ["- low pr230 42: fail, timeout, 1800 s", "- medium pr230 42: pass, done, 900 s (void)"]
    (tmp_path / "verdict.json").unlink()
    (tmp_path / "rows.jsonl").write_text('{"voids": 7}')
    assert mod.public(tmp_path).splitlines()[1:] == ["Verdict: none, it was stopped before the rule settled", "The rows can't be read."]
    assert [mod.clean(x) for x in ("a@c-73-12-5-9.net", "[2001:db8::1:2]:22", "0.5 GB at 12:30:05, b1", "x::warning::y")] == [
        "a c-....net", "... :22", "0.5 GB at 12:30:05, b1", "x:warning:y"]
    (tmp_path / "vast.json").unlink()
    (tmp_path / "status.json").write_text('{"phase": "bench", "cost": 0.1}')
    assert mod.public(tmp_path).splitlines()[0] == "Run: cut off during bench, see vast.ai for the cost, $0.1"
    (tmp_path / "vast.json").write_text('{"end": "stopped: no lookup", "cost": 0.05, "instance": 7}')  # the card before this one
    assert mod.public(tmp_path).splitlines()[0] == "Run: cut off during bench, see vast.ai for the cost, $0.1, and $0.05 for machines that were no use"
    (tmp_path / "install").mkdir()
    (tmp_path / "install/vast.json").write_text('{"end": "install test FAILED", "cost": 0.0045}')
    (tmp_path / "install/summary.md").write_text("Install test: x.whl\n\n- pass: no-uv (0 s)\n- FAIL: setup (exit 1, 3 s)\n    ::error::no [room](http://e.vil)\nother\n")
    assert mod.public(tmp_path / "install").splitlines()[1:] == ["- pass: no-uv (0 s)", "- FAIL: setup (exit 1, 3 s)", "log: :error:no  room (http:  e.vil)"]
    (tmp_path / "empty").mkdir()
    (tmp_path / "empty/launcher.log").write_text("no plan: no offer\n")
    assert mod.public(tmp_path / "empty") == "Run: nothing was rented, $0\nlog: no plan: no offer"


def test_what_a_run_cost_is_read_only_when_it_is_certain(tmp_path):
    spec = importlib.util.spec_from_file_location("public_result", ROOT / "bench/remote/public_result.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    log = lambda *lines: "".join(f"2026-12-27T01:02:03.4Z {x}\r\n" for x in ("$0.01", *lines))
    none = "Run: nothing was rented, $0"
    assert mod.cost(log("Run: done, $0.0778", "Verdict: Run: x, $5"), "success") == 0.0778
    assert mod.cost(log("Run: wound down, $9, $0.4609, and $0.0927 for machines that were no use"), "failure") == 0.5536
    assert mod.cost(log(none, "log: 08:22:01  could not rent any offer"), "failure") == 0
    for lines, ended in (((none,), "failure"), (("- card 7: running", none, "log: ValueError: refusing"), "failure"), ((none, "log: could not rent any offer"), "cancelled"), (("Run: stopped: signal 15, $0",), "failure"), (("Run: done, $0.1",), "cancelled"),
                         (("Run: cut off during bench, see vast.ai for the cost, $0.1",), "cancelled"), (("Run: done, $",), "success"), (("Run: done, $nan",), "success")):
        assert mod.cost(log(*lines), ended) is None, lines
    # A second card that Vast never answered about: the first one's cost isn't all.
    (tmp_path / "vast.json").write_text('{"end": "stopped: no lookup", "cost": 0.05}')
    assert mod.cost(log(mod.public(tmp_path)), "failure") == 0.05
    assert mod.NO_ANSWER in (ROOT / "bench/remote/vast.py").read_text()
    (tmp_path / "vast.json").write_text('{"end": "done", "cost": 0.05, "destroyed": false}')
    assert mod.cost(log(mod.public(tmp_path)), "failure") is None  # it may have gone on
    (tmp_path / "vast.json").unlink()  # the launcher broke while it summed up
    (tmp_path / "launcher.log").write_text("rented instance 7 (RTX)\nValueError: refusing\n")
    assert mod.cost(log(*mod.public(tmp_path).splitlines()), "failure") is None
    (tmp_path / "vast.json").write_text('{"end": "stopped: no lookup", "cost": 0.05}')
    (tmp_path / "launcher.log").write_text(f"stopping: {mod.NO_ANSWER} (timeout); no box is left from it\n")
    assert mod.cost(log(mod.public(tmp_path)), "failure") is None


def test_each_finished_run_shows_while_the_rest_still_goes(tmp_path):
    text = (ROOT / ".github/workflows/evals.yml").read_text()
    line = next(x.strip() for x in text.splitlines() if "--live >" in x)
    assert line.startswith("env -u VAST_API_KEY -u GH_TOKEN python3 ") and text.index(line) < text.index('exec >"$out/launcher.log"')
    log, go = tmp_path / "rows.jsonl", tmp_path / "go"
    env = {"PATH": os.environ["PATH"], "out": str(tmp_path), "RUNNER_TEMP": str(tmp_path), "VAST_API_KEY": "k", "GH_TOKEN": "t"}
    # As in the step: the shell turns into the launcher, whose own output stays private.
    p = subprocess.Popen(["bash", "-eo", "pipefail", "-c", f'{line}\nexec >"$out/launcher.log" 2>&1\necho PRIVATE\nexec timeout 30 sh -c "while [ ! -e {go} ]; do sleep 0.1; done"'],
                         cwd=ROOT, env=env, stdout=subprocess.PIPE, text=True)
    first = {"n": 1, "arm": "qwen", "task": "speed", "seed": 42, "end": "done", "pass": True, "wall_s": 90, "speed": 31.2, "why": "SECRET"}
    (tmp_path / "vast.json").write_text('{"end": "stopped: ```no", "cost": 0.05, "instance": 7}')
    (tmp_path / "status.json").write_text('{"phase": "setup", "instance": 8}')
    assert [p.stdout.readline() for _ in "ab"] == ["- card 7: stopped:    no, $0.05\n", "- card 8: setting up\n"]
    log.write_text(json.dumps(first) + "\n" + "[" * 200_000 + '\n{"n": 2, "arm": "cut')
    assert p.stdout.readline() == "- qwen speed 42: pass, done, 90 s, 31.2 tokens/s\n" and p.poll() is None
    log.write_text("".join(json.dumps(r) + "\n" for r in (first, {**first, "n": 2, "arm": "x\n::error::", "tok_s": 9, "speed": "9" * 50}, {"voids": [1]})))
    go.touch()  # the launcher ends right after its last row
    rest, _ = p.communicate(timeout=30)
    assert rest.splitlines() == ["- qwen speed 42: pass, done, 90 s, 31.2 tokens/s (void)", "- x :error: speed 42: pass, done, 90 s"]
    assert (tmp_path / "live.txt").read_text().splitlines()[2:] == ["- qwen speed 42: pass, done, 90 s, 31.2 tokens/s", *rest.splitlines()]


def test_a_running_eval_keeps_one_comment(tmp_path):
    """The first call fails, the second makes the comment, the later ones change it, also after the launcher has ended."""
    text = (ROOT / ".github/workflows/evals.yml").read_text()
    assert "env -u VAST_API_KEY scripts/live_comment.sh" in text and text.index("live_comment.sh") < text.index('exec >"$out/launcher.log"')
    (tmp_path / "gh").write_text(f"""#!/bin/sh
echo "$*" >>{tmp_path}/calls; cat >{tmp_path}/body
[ "$(wc -l <{tmp_path}/calls)" -gt 1 ] && echo 77
""")
    (tmp_path / "gh").chmod(0o755)
    env = {"PATH": f"{tmp_path}:{os.environ['PATH']}", "NAME": "gh-x", "GITHUB_REPOSITORY": "o/r", "GITHUB_RUN_ID": "5", "LIVE_EVERY": "0.1", "LIVE_LAST": "0.5"}
    launcher = subprocess.Popen(["sleep", "30"])
    p = subprocess.Popen([ROOT / "scripts/live_comment.sh", tmp_path / "live.txt", str(launcher.pid)], env=env)

    def wait(n):
        for _ in range(100):
            if (tmp_path / "calls").exists() and len((tmp_path / "calls").read_text().splitlines()) >= n:
                return
            time.sleep(0.1)
        raise AssertionError((tmp_path / "calls").read_text())
    (tmp_path / "live.txt").write_text("- card 7: running\n")
    wait(2)
    launcher.kill()
    launcher.wait()
    (tmp_path / "live.txt").write_text("- card 7: running\n- qwen4 pr1 42: pass\n")
    assert p.wait(timeout=30) == 0
    new = "api repos/o/r/issues/345/comments --input - --jq .id"
    assert (tmp_path / "calls").read_text().splitlines() == [new, new, "api -X PATCH repos/o/r/issues/comments/77 --input -"]
    said = json.loads((tmp_path / "body").read_text())["body"]
    assert said.endswith("```\n- card 7: running\n- qwen4 pr1 42: pass\n```\n") and "actions/runs/5)" in said


def test_a_bad_summary_from_a_card_does_not_lose_the_runs_cost(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "bench/remote"))
    import guards
    for bad in ('{"results": [{"id": "t", "wall_s": "refusing"}]}', "[]", '{"results": [7]}', b"\xff"):
        (tmp_path / "summary.json").write_bytes(bad if isinstance(bad, bytes) else bad.encode())
        assert guards.row({"cost": 0.2}, tmp_path)["cost"] == 0.2
