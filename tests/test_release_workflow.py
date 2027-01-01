"""What may publish a release, and what may not (.github/workflows/release.yml)."""
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

FOLDER = Path(__file__).resolve().parent.parent / ".github"
TEXT = (FOLDER / "workflows/release.yml").read_text(encoding="utf-8")
JOBS = dict(re.findall(r"^  ([\w-]+):.*\n((?:(?:    .*)?\n)+)", TEXT.split("\njobs:\n", 1)[1] + "\n", re.M))


def test_every_action_is_fixed_to_a_commit():
    """A tag of someone else's action can move. The comment says which version it is."""
    loose = [f"{path.name}: {used}" for path in sorted(FOLDER.rglob("*.yml")) for used in re.findall(r"uses: (.+)", path.read_text(encoding="utf-8"))
             if not used.startswith("./") and not re.fullmatch(r"[\w./-]+@[0-9a-f]{40}  # v[\d.]+", used)]
    assert not loose


def test_what_tests_or_builds_can_not_write():
    assert set(JOBS) == {"due", "tests", "film", "build", "notes", "windows-page", "windows-setup", "sandbox", "publish", "try", "latest", "update", "back", "page", "tell"}
    assert [job for job, text in JOBS.items() if "contents: write" in text] == ["notes", "publish", "latest", "back", "page"]
    assert re.search(r"^permissions:\n  contents: read\n\n", TEXT, re.M)
    assert "permissions:" not in JOBS["tests"] + JOBS["build"] + JOBS["film"]
    for job in ("notes", "publish", "latest", "back"):
        assert "ci_pytest" not in JOBS[job] and "setup-uv" not in JOBS[job]
    for job in ("publish", "latest", "back"):
        assert "actions/checkout" not in JOBS[job] and "\n    environment: release\n" in JOBS[job]
    assert "permissions:" not in JOBS["try"] + JOBS["update"]


def test_only_main_publishes_and_only_after_every_check():
    on = TEXT.split("\non:\n", 1)[1].split("\nconcurrency:", 1)[0]
    assert re.findall(r"^  (\w+):", on, re.M) == ["workflow_dispatch"]  # no pushed tag: that way would skip checks
    main = "github.ref == 'refs/heads/main' && inputs.publish"
    assert f"needs: [tests, build, notes, windows-page, windows-setup, sandbox]\n    if: {main}\n" in JOBS["publish"]
    assert f"group: release-${{{{ {main} && 'out' || github.run_id }}}}\n  cancel-in-progress: false" in TEXT
    for job, after in (("try", "publish"), ("latest", "publish, try"), ("update", "publish, latest")):
        assert f"needs: [build, {after}]\n    runs-on" in JOBS[job]  # no `if`: only when those passed
    assert "needs: [build, update]\n    permissions" in JOBS["page"]
    assert f"if: always() && {main}" in JOBS["tell"]
    assert set(re.search(r"needs: \[(.*)\]", JOBS["tell"])[1].split(", ")) == set(JOBS) - {"tell", "film"}
    assert TEXT.count("continue-on-error") == 2 and "\n    continue-on-error: true\n" in JOBS["film"] and "# v4\n        continue-on-error: true\n        timeout-minutes: 2\n        with:\n          pattern: films" in JOBS["build"]  # the films may fail, nothing else
    assert [job for job, text in JOBS.items() if "gh release create" in text] == ["publish"] and "--prerelease --latest=false" in JOBS["publish"]


def test_what_is_published_is_what_was_built_and_tagged():
    publish = JOBS["publish"]
    order = [publish.index(x) for x in ('"$SUMS" dist/SHA256SUMS "$NOTES" notes.md | sha256sum --strict -c\n', "\n          sha256sum --strict -c SHA256SUMS\n",
                                        "gh release create", 'commits/tags/$TAG" --jq .sha)" = "$GITHUB_SHA" ]', "diff -r . ../got")]
    assert order == sorted(order)
    assert "SUMS: ${{ needs.build.outputs.sums }}" in publish and "NOTES: ${{ needs.notes.outputs.sum }}" in publish


def test_the_words_go_out_beside_the_wheel_and_are_checked():
    """A mentat that isn't updated yet shows them (updates.py `coming`), so no release may miss the file."""
    assert 'cp src/mentat/news.json dist/ || echo "{}" >dist/news.json' in JOBS["build"]
    assert re.search(r"sha256sum mentat-\*\.whl .* mentat-python-x86_64\.tar\.gz .* news\.json \| tee SHA256SUMS", JOBS["build"]) and "            dist/news.json\n" in JOBS["build"]
    assert re.search(r"files=\(.* news\.json SHA256SUMS\)\n.* = 7 \] && \[ \"\$\{#files\[@\]\}\" = 7 \]", JOBS["publish"])


def test_nothing_runs_when_nothing_is_due():
    for job in ("tests", "film", "build", "sandbox"):
        assert re.search(r"needs: (due|\[due, film\])\n    if: needs.due.outputs.go == 'true'", JOBS[job])


def test_the_sandbox_is_attacked_at_the_commit_that_is_released():
    text = (FOLDER / "workflows/sietch-attack.yml").read_text(encoding="utf-8")
    assert "uses: ./.github/workflows/sietch-attack.yml" in JOBS["sandbox"] and re.search(r"^  workflow_call:", text, re.M)
    assert re.findall(r"^ +([\w-]+: write)", text, re.M) == re.findall(r"^ +([\w-]+: write)", JOBS["sandbox"], re.M)  # more than its caller gives stops every release
    assert "ref:" not in text and "|| github.run_id }}" in text and "|| inputs.release)" in text and "      - if: ${{ !inputs.release }}\n" in text


def test_the_films_never_stop_a_release():
    """The job's own time limit would end it as cancelled, which no `continue-on-error` covers: its steps end before."""
    film = JOBS["film"]
    whole = int(re.search(r"^    timeout-minutes: (\d+)", film, re.M)[1])
    limits = [int(n) for n in re.findall(r"^        timeout-minutes: (\d+)", film, re.M)]
    assert len(limits) == len(re.findall(r"^      - ", film, re.M)) and sum(limits) < whole
    assert "          pattern: films" in JOBS["build"] and "name: films" not in JOBS["build"]
    assert 'pack src/mentat/news.json "$RUNNER_TEMP/films" >>"$GITHUB_STEP_SUMMARY" || echo' in JOBS["build"]


def test_a_called_check_takes_the_built_wheel_and_asks_for_no_more_rights():
    """One that asks for more than its caller gives stops every release before it starts."""
    for name in ("wsl-page", "wsl-setup"):
        text = (FOLDER / f"workflows/{name}.yml").read_text(encoding="utf-8")
        assert f"uses: ./.github/workflows/{name}.yml\n    with:\n      wheel: true" in TEXT
        assert re.search(r"^  workflow_call:", text, re.M) and "name: release-files" in text
        assert re.findall(r"^ *permissions:\n(.*)\n", text, re.M) == ["  contents: read"]
        assert "|| github.run_id }}" in text  # a run by hand on main would else cancel the release's


START = (FOLDER / "workflows/release-start.yml").read_text(encoding="utf-8")
STARTER_GH = """#!%s
import os, sys
from pathlib import Path
args, log = sys.argv[1:], Path(os.environ["LOG"])
path = next(a for a in args if a.startswith("repos/"))
if "-X" in args:
    log.write_text(log.read_text() + path.split("/actions/")[1] + " " + " ".join(args[4:]) + "\\n")
elif "issues?labels=hold-release&state=open" in path:
    print(os.environ["HOLD"])
elif "branch=main&created=%%3E%%3D" + os.environ["TURN"] + "&" in path:
    if os.environ["RAN"] == "no answer":
        sys.exit(1)
    print("9 null 1 x" if "dispatches" in log.read_text() and os.environ["LISTED"] else os.environ["RAN"])
else:
    sys.exit(f"asked for another turn: {path}")
""" % sys.executable


def start(tmp_path: Path, now: str, turn: str, ran: str = "", hold: str = "", listed: str = "yes") -> tuple[int, list[str]]:
    """release-start.yml's script at that time: how it ended and what it asked GitHub to start."""
    tools, log = tmp_path / "bin", tmp_path / "log"
    tools.mkdir(exist_ok=True)
    log.write_text("")
    for name, text in (("gh", STARTER_GH), ("sleep", "#!/bin/sh\n"), ("date", f'#!/bin/sh\n[ $# != 2 ] || exec /usr/bin/env PATH=/usr/bin:/bin date -u -d {now} "$2"\nexec /usr/bin/env PATH=/usr/bin:/bin date "$@"\n')):
        (tools / name).write_text(text)
        (tools / name).chmod(0o755)
    done = subprocess.run(["bash", "-e", "-c", textwrap.dedent(START.split("        run: |\n")[1].split("\n      - if:")[0])], capture_output=True, text=True, timeout=60, env={
        "PATH": f"{tools}:{os.environ['PATH']}", "GITHUB_REPOSITORY": "o/m", "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
        "LOG": str(log), "TURN": turn, "RAN": ran, "HOLD": hold, "LISTED": listed})
    assert not done.stderr, done.stderr
    return done.returncode, log.read_text().splitlines()


STARTED = ["workflows/release.yml/dispatches -f ref=main -F inputs[publish]=true"]


@pytest.mark.parametrize("now, turn", [
    ("2027-01-01T14:00:00Z", "2027-01-01T14:00:00Z"),  # a Friday
    ("2027-01-01T13:59:59Z", "2026-12-30T14:00:00Z"),
    ("2027-01-03T23:00:00Z", "2027-01-01T14:00:00Z"),
    ("2027-01-04T13:00:00Z", "2027-01-01T14:00:00Z"),
    ("2027-01-04T15:00:00Z", "2027-01-04T14:00:00Z"),
    ("2027-01-05T02:00:00Z", "2027-01-04T14:00:00Z"),
])
def test_whatever_comes_first_after_the_hour_starts_the_release(tmp_path, now, turn):
    assert start(tmp_path, now, turn) == (0, STARTED)


def test_a_turn_that_is_taken_starts_no_second_release(tmp_path):
    at = ("2027-01-01T15:00:00Z", "2027-01-01T14:00:00Z")
    for ran in ("7 null 1 2027-01-01T14:50:00Z", "7 success 1 2027-01-01T14:50:00Z", "7 cancelled 1 2027-01-01T14:50:00Z", "7 failure 2 2027-01-01T14:50:00Z"):
        assert start(tmp_path, *at, ran=ran) == (0, [])
    failed = "7 failure 1 2027-01-01T14:50:00Z"
    assert start(tmp_path, *at, ran=failed) == (0, ["runs/7/rerun-failed-jobs "])
    assert start(tmp_path, "2027-01-03T15:00:00Z", at[1], ran=failed) == (0, [])  # its time is over
    for ran in ("", failed):  # not after a release was taken back
        assert start(tmp_path, *at, ran=ran, hold="an issue") == (0, [])
    assert start(tmp_path, *at, listed="") == (1, STARTED)
    assert start(tmp_path, *at, ran="no answer") == (1, [])


@pytest.mark.skipif(not shutil.which("jq"), reason="no jq here")
def test_only_a_run_that_may_publish_takes_the_turn():
    pick = re.search(r"--jq '(\[\.workflow_runs.*)'", START)[1]
    runs = [{"id": i, "display_title": title, "conclusion": None, "run_attempt": 1, "updated_at": "then"} for i, title in ((9, "Release, tests only"), (8, "Release"), (7, "Release"))]
    said = lambda runs: subprocess.run(["jq", "-r", pick], input=json.dumps({"workflow_runs": runs}), capture_output=True, text=True, check=True).stdout
    assert said(runs) == "8 null 1 then\n" and said(runs[:1]) == ""


def test_the_starter_looks_after_every_merge_and_runs_no_code():
    assert re.findall(r"^  (\w+):", START.split("\non:\n", 1)[1].split("\npermissions:", 1)[0], re.M) == ["push", "schedule", "workflow_run"]
    assert f'workflows: ["{re.match(r"name: (.+)", TEXT)[1]}"]' in START and "branches: [main]" in START
    assert "uses:" not in START and "github.event." not in START and "      - if: failure()" in START and "  group: release-start\n  cancel-in-progress: false" in START
    # a run that publishes has exactly the name that the starter looks for
    assert TEXT.startswith("name: Release\nrun-name: Release${{ !inputs.publish && ', tests only' || '' }}  #") and '.display_title == "Release")' in START


# ---------- the scripts that write, against a made-up GitHub ----------

GH = """#!%s
import json, os, re, shutil, sys
from pathlib import Path
file, args = Path(os.environ["STATE"]), sys.argv[1:]
s = json.loads(file.read_text())
def done(said="", code=0):
    file.write_text(json.dumps(s))
    print(said)
    sys.exit(code)
def option(name):
    return args[args.index(name) + 1]
def latest():
    return s["latest"] if s["latest"] in s["full"] else max(s["full"], key=lambda t: int(t.split(".")[-1]))
if args[:2] == ["issue", "create"]:
    s["issues"].append([option("--title"), option("--label"), Path(option("--body-file")).read_text()])
    done()
if args[:2] == ["release", "create"]:
    assert "--prerelease" in args and "--latest=false" in args
    s["pre"].append(args[2])
    s["tags"].setdefault(args[2], option("--target"))
    s["log"].append("create")
    done()
if args[:2] == ["release", "download"]:
    if s["download"] == "fails":
        done(code=1)
    for f in Path(".").iterdir():
        shutil.copy(f, option("--dir"))
    if s["download"] == "differs":
        (Path(option("--dir")) / "install.sh").write_text("other")
    done()
assert args[0] == "api"
path, what = next(a for a in args if a.startswith("repos/"))[len("repos/o/m/"):], option("--jq") if "--jq" in args else ""
method = option("-X") if "-X" in args else "GET"
fields = dict(args[i + 1].split("=", 1) for i, a in enumerate(args) if a in ("-f", "-F"))
for i, (m, part, times) in enumerate(s["fail"]):
    if m == method and part in path and times:
        s["fail"][i][2] -= 1
        done('{"message": "Server Error"}', 1)
if method == "DELETE":
    s["drafts"].remove(path.split("/")[-1])
    done()
if method == "PATCH":
    tag = path.split("/")[-1]
    s["log"].append([tag, fields])
    if "prerelease" in fields:
        for name in ("pre", "full"):
            s[name] = [t for t in s[name] if t != tag]
        s["pre" if fields["prerelease"] == "true" else "full"].append(tag)
    if fields.get("make_latest") == "true":
        assert tag in s["full"]
        s["latest"] = tag
    done(tag)
if path == "releases/latest":
    done(latest())
if m := re.fullmatch("releases/tags/(.*)", path):
    done({".id": m[1], ".prerelease": json.dumps(m[1] in s["pre"])}[what])
if path.startswith("releases?"):
    tag = re.search('tag_name == "(.*?)"', what)[1]
    done("\\n".join([d + " true" for d in s["drafts"]] + [t + " false" for t in s["pre"] + s["full"] if t == tag]))
if path.startswith("issues?labels=hold-release&state=open"):
    title = re.search('title == "(.*?)"', what)
    done("\\n".join(str(i) for i, x in enumerate(s["issues"], 1) if not title or title[1] == x[0]))
if m := re.fullmatch("git/matching-refs/tags/(.*)", path):
    done(s["tags"].get(m[1], ""))
if m := re.fullmatch("commits/tags/(.*)", path):
    done(s["tags"][m[1]])
raise SystemExit(f"the made-up GitHub doesn't know {args}")
""" % sys.executable


def run(tmp_path: Path, job: str, state: dict, **env: str) -> tuple[int, dict, str]:
    """That job's last script, as GitHub runs it."""
    script = re.split(r"\n        run: \|.*\n", JOBS[job])[-1]
    tools = tmp_path / "bin"
    tools.mkdir(exist_ok=True)
    for name, text in (("gh", GH), ("sleep", "#!/bin/sh\n")):
        (tools / name).write_text(text)
        (tools / name).chmod(0o755)
    file = tmp_path / "state.json"
    file.write_text(json.dumps({"full": ["v0.2.8", "v0.2.9"], "pre": [], "drafts": [], "tags": {}, "latest": "", "issues": [], "fail": [], "log": [], "download": ""} | state))
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    done = subprocess.run(["bash", "-e", "-c", textwrap.dedent(script)], cwd=work, capture_output=True, text=True, timeout=60, env={
        "PATH": f"{tools}:{os.environ['PATH']}", "STATE": str(file), "GH_REPO": "o/m", "TAG": "v0.2.10", "BEFORE": "v0.2.9", "RUN": "the run", "GITHUB_SHA": "abc",
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"), "GITHUB_OUTPUT": str(tmp_path / "output"), **env})
    return done.returncode, json.loads(file.read_text()), done.stdout + done.stderr


OUT = {"full": ["v0.2.8", "v0.2.9", "v0.2.10"], "latest": "v0.2.10"}


def test_the_way_back_runs_whatever_ended_the_release():
    assert "if: always() && needs.publish.result == 'success' && needs.latest.result != 'skipped' && needs.update.result != 'success'\n" in JOBS["back"]
    assert "needs: [build, publish, latest, update]" in JOBS["back"]


@pytest.mark.parametrize("made, fail", [
    ("success", []),  # the update from the release before failed
    ("cancelled", []),  # the run was cut off just after it became the latest one
    ("failure", [["PATCH", "", 2], ["GET", "releases/latest", 1], ["GET", "issues", 1]]),  # GitHub itself stumbles
])
def test_a_bad_release_is_taken_back_and_holds_the_next_ones(tmp_path, made, fail):
    code, now, said = run(tmp_path, "back", OUT | {"fail": fail}, MADE_LATEST=made)
    assert code == 0, said
    assert now["latest"] == "v0.2.9" and now["pre"] == ["v0.2.10"]
    assert [tag for tag, _ in now["log"]] == ["v0.2.9", "v0.2.10"]  # the good one first: there is always a latest one
    [(title, label, body)] = now["issues"]
    assert (title, label) == ("v0.2.10 was taken back", "hold-release") and "the run" in body and "`mentat update --back`" in body
    code, again, said = run(tmp_path, "back", now | {"fail": []}, MADE_LATEST=made)  # a second try changes nothing
    assert code == 0 and (again["latest"], again["pre"], again["issues"]) == (now["latest"], now["pre"], now["issues"]), said


def test_a_release_that_nobody_was_offered_is_left_alone(tmp_path):
    code, now, said = run(tmp_path, "back", {"pre": ["v0.2.10"]}, MADE_LATEST="failure")
    assert code == 0 and not now["log"] and not now["issues"], said


def test_either_change_alone_takes_it_back(tmp_path):
    """GitHub may refuse a workflow's token a change to a release whose commit has other workflow files than main."""
    for stuck in ("v0.2.9", "v0.2.10"):
        code, now, said = run(tmp_path, "back", OUT | {"fail": [["PATCH", stuck, 99]]}, MADE_LATEST="success")
        assert code == 0 and f"could not change {stuck}" in said and len(now["issues"]) == 1, said
        assert now["latest"] == "v0.2.9" or "v0.2.10" not in now["full"]


def test_what_can_not_be_taken_back_is_red_and_still_holds_the_next_ones(tmp_path):
    code, now, said = run(tmp_path, "back", OUT | {"fail": [["PATCH", "", 99]]}, MADE_LATEST="success")
    assert code == 1 and "the latest release is v0.2.10, not v0.2.9" in said and len(now["issues"]) == 1


def test_the_way_back_never_goes_past_a_newer_release(tmp_path):
    """Somebody starts an old run again."""
    code, now, said = run(tmp_path, "back", {"full": ["v0.2.9", "v0.2.11"], "pre": ["v0.2.10"], "latest": "v0.2.11"}, MADE_LATEST="success")
    assert code == 0 and now["latest"] == "v0.2.11" and not now["issues"], said


def publish(tmp_path: Path, state: dict, **env: str) -> tuple[int, dict, str]:
    work = tmp_path / "work"
    (work / "dist").mkdir(parents=True)
    for name in ("mentat-0.2.10-py3-none-any.whl", "mentat-offline.tar.gz", "mentat-python-x86_64.tar.gz", "install.ps1", "install.sh", "news.json"):
        (work / "dist" / name).write_text(name)
    (work / "notes.md").write_text("notes")
    total = lambda *files, cwd: subprocess.run(["sha256sum", *files], cwd=cwd, capture_output=True, text=True, check=True).stdout
    (work / "dist/SHA256SUMS").write_text(total(*sorted(p.name for p in (work / "dist").iterdir()), cwd=work / "dist"))
    return run(tmp_path, "publish", state, **{"SUMS": total("dist/SHA256SUMS", cwd=work).split()[0], "NOTES": total("notes.md", cwd=work).split()[0]} | env)


@pytest.mark.parametrize("left, makes", [
    ({}, ["create"]),
    ({"drafts": ["7"]}, ["create"]),  # the upload of the first try was cut off
    ({"pre": ["v0.2.10"], "tags": {"v0.2.10": "abc"}}, []),  # the first try failed after it was out
])
def test_it_goes_out_as_a_prerelease_also_at_a_second_try(tmp_path, left, makes):
    code, now, said = publish(tmp_path, left)
    assert code == 0, said
    assert now["pre"] == ["v0.2.10"] and now["full"] == ["v0.2.8", "v0.2.9"] and now["log"] == makes and not now["drafts"]
    assert (tmp_path / "output").read_text() == "before=v0.2.9\n"


@pytest.mark.parametrize("download", ["fails", "differs"])
def test_files_that_are_not_the_tested_ones_go_no_further(tmp_path, download):
    code, _, said = publish(tmp_path, {"download": download})
    assert code and not (tmp_path / "output").exists(), said


@pytest.mark.parametrize("state, env, why", [
    ({"issues": [["x", "hold-release", ""]]}, {}, "held back by"),
    ({"tags": {"v0.2.10": "other"}}, {}, "there is a tag v0.2.10 at another commit"),
    ({"full": ["v0.2.11"]}, {}, "v0.2.10 isn't newer than v0.2.11"),
    ({}, {"SUMS": "0" * 64}, "WARNING"),
])
def test_what_stops_it_before_anything_is_out(tmp_path, state, env, why):
    code, now, said = publish(tmp_path, state, **env)
    assert code and why in said and not now["log"] and not now["pre"], said


def test_the_latest_one_is_changed_only_from_the_one_before(tmp_path):
    code, now, said = run(tmp_path, "latest", {"pre": ["v0.2.10"]})
    assert code == 0 and now["latest"] == "v0.2.10" and not now["pre"], said
    code, now, said = run(tmp_path, "latest", {"pre": ["v0.2.10"], "full": ["v0.2.9", "v0.2.11"]})
    assert code == 1 and not now["log"], said
    code, now, said = run(tmp_path, "latest", {"pre": ["v0.2.10"], "issues": [["x", "hold-release", ""]]})
    assert code == 1 and not now["log"], said
