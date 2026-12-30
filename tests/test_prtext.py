"""PR text written by the harness (prtext): fixed template, harness facts, walls refused."""

import io
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from mentat import agent, facts, guards, plan, prtext

# Real bodies mentat (gemma4:12b) wrote on Dec 17.
PR126 = ("This PR fixes the 'dots' turn rail style to match the amber/spice palette, ensure proper alignment, "
         "and correct the shape to perfect circles.")
PR127 = """Standardized the UI elements to use the amber/spice color palette and circular shapes for the turn rail dots.

- Updated .local-dot background to var(--m-spice) and added .turn-dot (10x10px circle) in vscode-extension/media/panel.css.
- Replaced var(--m-teal) with var(--m-spice) for mIco strokes in vscode-extension/media/panel.js.
- Replaced #f48771 with var(--m-ember) for 'Rejected' text.
- Replaced #9ca3af with var(--m-sand) for the default icon background.

Generated with mentat · gemma4:12b · offline"""
WALL = ("I have made several changes to the codebase in order to address the issue that was reported. First I "
        "looked at the panel and found the dots, then I changed the CSS so that the dots are round, and I also "
        "updated the JavaScript so the colours match, and finally I made sure everything else still works. "
        "The tests should pass now. Let me know if you need anything else changed or further improvements.")


def test_one_sentence_pr_is_sent_back():
    p = prtext.split_body(PR126)
    assert p["summary"].startswith("Fixes the 'dots'")  # "This PR fixes" filler dropped
    assert any("bullets" in x for x in prtext.wall_problems("Fix dots turn rail style", p))


def test_wall_is_sent_back():
    probs = prtext.wall_problems("Fix the dots", prtext.split_body(WALL))
    assert any("summary is" in x for x in probs) and any("bullets" in x for x in probs)


def test_pr127_passes_and_drops_its_own_attribution():
    p = prtext.split_body(PR127)
    assert prtext.wall_problems("Update panel UI to amber/spice palette and circular dots", p) == []
    assert len(p["bullets"]) == 4 and not any("Generated" in b for b in p["bullets"])


def test_headings_and_test_claims_are_dropped_closes_kept():
    p = prtext.split_body("## Summary\nRound dots.\n\n## Changes\n- a\n- b\n\n## Testing\n- all tests pass\n\nFixes #134")
    assert p == {"summary": "Round dots.", "bullets": ["a", "b"], "closes": [134], "extra": []}


def test_vague_or_long_title():
    ok = {"summary": "x.", "bullets": ["a", "b"], "closes": [], "extra": []}
    assert prtext.wall_problems("Update", ok) and prtext.wall_problems("x " * 50, ok)
    assert prtext.tidy_title("This PR adds round dots.") == "Adds round dots"


def test_check_label_and_result():
    assert prtext.check_label("cd x && uv run --group dev pytest -q 2>&1 | tail -5") == "uv run --group dev pytest -q"
    assert prtext.check_label("git status") == ""
    ok, line = prtext.check_result("exit code 0\n....\n350 passed, 1 skipped in 30.1s")
    assert ok and line == "350 passed, 1 skipped in 30.1s"
    ok, line = prtext.check_result("FAILED (exit code 1)\nE assert 1\n1 failed, 3 passed in 0.2s")
    assert not ok and line.startswith("1 failed")


def _repo(tmp_path: Path) -> Path:
    run = lambda *a: subprocess.run(a, cwd=tmp_path, check=True, capture_output=True)
    run("git", "init", "-q", "-b", "main")
    run("git", "config", "user.name", "t")
    run("git", "config", "user.email", "t@t")
    (tmp_path / "panel.css").write_text("a\n")
    run("git", "add", ".")
    run("git", "commit", "-qm", "init")
    run("git", "switch", "-qc", "mentat/dots")
    (tmp_path / "panel.css").write_text("a\nb\nc\n")
    run("git", "commit", "-qam", "Round dots (fixes #134)")
    return tmp_path


def test_the_base_is_the_one_asked_for_else_the_remotes_default(tmp_path):
    run = lambda *a: subprocess.run(a, cwd=tmp_path, check=True, capture_output=True)
    root = _repo(tmp_path)
    run("git", "branch", "-m", "main", "trunk")
    run("git", "switch", "-qc", "develop", "trunk")
    (root / "app.js").write_text("console.log(1)\n")
    run("git", "add", ".")
    run("git", "commit", "-qm", "Log on develop")
    run("git", "update-ref", "refs/remotes/origin/trunk", "trunk")
    run("git", "update-ref", "refs/remotes/origin/develop", "develop")
    run("git", "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    for name in ("one.txt", "two.txt"):
        (root / name).write_text("x\n")
        run("git", "add", ".")
        run("git", "commit", "-qm", name)
    assert [f[0] for f in prtext.diff_facts(root)["files"]] == ["app.js", "one.txt", "two.txt"]
    assert prtext.debug_artifacts(root) == ["app.js: console.log("]
    for flag in ("--base develop", "--base=develop", "-B develop", "-Bdevelop"):
        cmd = f"git push && {_gh_cmd()} {flag}"
        assert prtext.create_base(cmd) == "develop"
        assert prtext.debug_artifacts(root, prtext.create_base(cmd)) == []
        _, body, err = prtext.rewrite_gh_create(cmd, root, {})
        assert not err and "one.txt" in body and "two.txt" in body and "app.js" not in body
    assert prtext.create_base(_gh_cmd()) == ""


def test_rewrite_fills_template_from_facts(tmp_path):
    root = _repo(tmp_path)
    cmd = f'git push -u origin mentat/dots && gh pr create --base main --title "Dots rail: round dots" --body {PR127!r}'
    checks = {"uv run --group dev pytest -q": (True, "350 passed in 30s")}
    new, body, err = prtext.rewrite_gh_create(cmd, root, checks, "fix #122 please", "Generated with mentat · g · offline")
    assert not err
    assert new.startswith("git push -u origin mentat/dots && gh pr create --title 'Dots rail: round dots' --body-file ")
    assert "--base main" in new
    assert Path(new.split("--body-file ")[1].split()[0]).read_text() == body
    assert body.startswith("Standardized the UI elements")
    # What changed is the diff (git's numbers), with the model's bullets as notes under the file they describe
    assert "## What changed\n- `panel.css` (+2 −0)\n  - Updated .local-dot" in body
    assert "- Total: 1 file (+2 −0)" in body
    assert "## How it was tested\n- `uv run --group dev pytest -q`: 350 passed in 30s" in body
    assert "Closes #122. Closes #134." in body  # from the request and the commit
    assert body.rstrip().endswith("Generated with mentat · g · offline") and body.count("Generated") == 1


def test_rewrite_refuses_once_then_cleans_up(tmp_path):
    root = _repo(tmp_path)
    cmd = f"gh pr create --title 'Fix dots turn rail style' --body {PR126!r}"
    _, _, err = prtext.rewrite_gh_create(cmd, root, {})
    assert err.startswith("PR NOT OPENED") and "Example" in err
    _, body, err = prtext.rewrite_gh_create(cmd, root, {}, lenient=True)
    assert not err and "- `panel.css` (+2 −0)" in body and "Not tested" in body
    _, _, err = prtext.rewrite_gh_create('gh pr create --title t --body "$(cat <<EOF\nx\nEOF\n)"', root, {})
    assert "plain quoted" in err


def test_workspace_records_checks_and_rewrites_pr(tmp_path):
    root = _repo(tmp_path)
    ui = agent.JsonUI(out=io.StringIO(), allow=["git", "python3"])
    a = agent.Agent(root, "gemma4:12b", ui=ui)
    seen = []
    bodies = []

    def _approve(c):
        seen.append(c)
        if "--body-file " in c:
            bodies.append(Path(c.split("--body-file ")[1].split()[0]).read_text())
        return False  # don't really call gh

    ui.approve_command = _approve
    a.ws.checks_seen.clear()
    a.ws.checks_seen.update({"python3 -m pytest -q": (True, "3 passed in 0.1s")})
    r = a.ws.run_command(f"gh pr create --title 'Fix dots turn rail style' --body {PR126!r}")
    assert r.startswith("error: [fix-arg] PR NOT OPENED") and not seen
    a.ws.run_command(f"gh pr create --title 'Dots rail: round dots' --body {PR127!r}")
    assert "--body-file" in seen[0]
    body_path = Path(seen[0].split("--body-file ")[1].split()[0])
    assert not body_path.exists()
    assert "3 passed in 0.1s" in bodies[0] and "Generated with mentat · gemma4:12b · offline" in bodies[0]


def test_run_command_records_check_results(tmp_path):
    ui = agent.JsonUI(out=io.StringIO(), allow=[Path(sys.executable).name])
    a = agent.Agent(tmp_path, "gemma4:12b", ui=ui)
    ui.approve_command = lambda c: True
    (tmp_path / "test_ok.py").write_text("def test_ok():\n    assert True\n")
    (tmp_path / "test_fail.py").write_text("def test_fail():\n    assert False\n")
    a.ws.run_command(f"{sys.executable} -m pytest -q -p no:cacheprovider test_ok.py")
    assert any(ok and "1 passed" in line for ok, line in a.ws.checks_seen.values())
    a.ws.run_command(f"{sys.executable} -m pytest -q -p no:cacheprovider test_fail.py")
    assert any((not ok) and "1 failed" in line for ok, line in a.ws.checks_seen.values())


def test_pr_text_is_the_diff_plus_a_short_why():
    # Dec 18 review item 3: the PR text for #161 claimed a case its code didn't handle, and gemma's bullets named
    # files the PR never touched (PR 215). The model now gives only the why; files and tests are facts.
    parts = prtext.split_body("Clicking a dot now scrolls to its turn. All tests pass and I verified it in VS Code. "
                              "It also fixes the jump arrow.\n\n- panel.js: scroll on click\n- settings.css: new colours"
                              "\n- rail-styles recipe asserts the scroll")
    facts = {"files": [("vscode-extension/media/panel.js", 12, 3), ("scripts/uicheck/recipes/rail-styles.json", 4, 0)],
             "added": 16, "removed": 3}
    body = prtext.compose("Dots rail: click scrolls to the turn", parts, facts, {}, [])
    assert body.startswith("Clicking a dot now scrolls to its turn. It also fixes the jump arrow.\n")
    assert "All tests pass" not in body and "verified" not in body
    assert "- `vscode-extension/media/panel.js` (+12 −3)\n  - panel.js: scroll on click" in body
    assert "- `scripts/uicheck/recipes/rail-styles.json` (+4 −0)\n  - rail-styles recipe asserts the scroll" in body
    assert "settings.css" not in body          # names a file this PR doesn't change
    assert "- Not tested: no tests or checks ran in this task." in body


def test_is_pr_create_ignores_quoted_commit_messages():
    assert not prtext.is_pr_create('git commit -m "Harness: gate gh pr create on passing tests"')
    assert not prtext.is_pr_create("echo 'gh pr create --title x'")
    assert prtext.is_pr_create("git push -u origin mentat/x && gh pr create --title 'Fix x' --body 'y'")
    assert prtext.tidy_title("Fix dots (Refs #463; Left on #463: panel)") == "Fix dots"
    assert prtext._extract_labels(["-l=no-issue"]) == {"no-issue"}


def test_tidy_title_and_rewrite_move_refs_and_left_on_to_issue_footer(tmp_path):
    assert prtext.tidy_title("Fix dots. Refs #463. Left on #463: panel and docs") == "Fix dots"
    root = _repo(tmp_path)
    cmd = f'gh pr create --title "Dots rail: round dots. Refs #463. Left on #463: panel and docs" --body {PR127!r}'
    new, body, err = prtext.rewrite_gh_create(cmd, root, {"pytest": (True, "2 passed")})
    assert not err
    assert "--title 'Dots rail: round dots'" in new
    assert "## Issue\nCloses #134.\nRefs #463.\nLeft on #463: panel and docs" in body


def test_changed_bullets_two_pass_and_diff_symbols(tmp_path):
    files = [(".mentat/coauthor", 1, 0), ("src/prtext.py", 5, 1), ("src/agent.py", 2, 0)]
    bullets = ["Update prtext coauthor handling", "Fix agent loop"]
    out = prtext.changed_bullets(bullets, files)
    assert out[0] == "`.mentat/coauthor` (+1 −0)"
    assert "Update prtext coauthor handling" in out[1]
    assert "Fix agent loop" in out[2]

    # Exact filename match (pass 1) beats stem match (pass 2)
    files2 = [("src/foo.py", 1, 0), ("src/bar.py", 1, 0)]
    out2 = prtext.changed_bullets(["Update bar.py to call foo"], files2)
    assert out2[0] == "`src/foo.py` (+1 −0)"
    assert "Update bar.py to call foo" in out2[1]

    # diff_facts extracts modified symbols from `git diff -U0` @@ headers
    run = lambda *a: subprocess.run(a, cwd=tmp_path, check=True, capture_output=True)
    run("git", "init", "-q", "-b", "main")
    run("git", "config", "user.name", "t")
    run("git", "config", "user.email", "t@t")
    (tmp_path / "mod.py").write_text("def existing_fn():\n    x = 1\n    y = 2\n    return x + y\n")
    run("git", "add", ".")
    run("git", "commit", "-qm", "init")
    run("git", "switch", "-qc", "mentat/syms")
    (tmp_path / "mod.py").write_text("def existing_fn():\n    x = 1\n    y = 2\n    return x + y + 1\n")
    run("git", "commit", "-qam", "tweak")
    facts = prtext.diff_facts(tmp_path)
    assert facts["symbols"]["mod.py"] == ["existing_fn"]
    sym_bullets = prtext.changed_bullets(["Update return"], facts["files"], facts["symbols"])
    assert "`mod.py` (+1 −1) (`existing_fn`)" in sym_bullets[0]


def test_check_label_anchored_and_check_result_ignores_pipe_ok():
    for bad in ["python3 -m pytest --version", "pytest --co -q", "ruff --version 2>&1 | head -1", 'grep -r "uicheck"', "ls -F scripts/uicheck", "echo '2 passed' # pytest", "git log"]:
        assert prtext.check_label(bad) == "", bad
    assert prtext.check_label("uv run --group dev pytest -q") == "uv run --group dev pytest -q"
    assert prtext.check_label("/usr/bin/python3 -m pytest -q") == "/usr/bin/python3 -m pytest -q"
    assert prtext.check_label("ruff check src/") == "ruff check src/"
    assert prtext.check_label("node scripts/webcheck.mjs vscode-extension/extension.js") == (
        "node scripts/webcheck.mjs vscode-extension/extension.js"
    )
    ok, line = prtext.check_result('exit code 0\nfoo ok"| webview\n5 passed in 0.2s')
    assert ok and line == "5 passed in 0.2s"
    ok2, line2 = prtext.check_result('exit code 0\nfoo ok"| webview')
    assert ok2 and line2 == "OK"


def test_final_checks_epochs_and_compose_not_run(tmp_path):
    root = _repo(tmp_path)
    ui = agent.JsonUI(out=io.StringIO(), allow=["git"])
    a = agent.Agent(root, "gemma4:12b", ui=ui)
    a.ws.checks_seen.clear()
    a.ws.checks_epoch.clear()
    a.ws.checks_seen["ruff check"] = (False, "1 error")
    a.ws.checks_epoch["ruff check"] = 0
    a.ws.undo.append(("edit", "panel.css"))
    a.ws.checks_seen["pytest"] = (True, "2 passed")
    a.ws.checks_epoch["pytest"] = 1
    a.ws.checks_seen["manual"] = (True, "OK")
    assert a.ws.final_checks() == {"pytest": (True, "2 passed"), "manual": (True, "OK")}

    body = prtext.compose(
        "Dots rail: round dots",
        {"summary": "Round dots.", "bullets": ["panel.css: circle"]},
        {"files": [("panel.css", 2, 0)], "added": 2, "removed": 0},
        a.ws.final_checks(),
        [134],
        not_run=["the fidelity gate"],
    )
    assert "- Not run: the fidelity gate" in body


def _gh_cmd(title="Dots rail: round dots", body=PR127, extra=""):
    return f"gh pr create --title {title!r} --body {body!r}" + (f" {extra}" if extra else "")


def test_pre_create_gate_blocks_stale_tests_dirty_tree_debug_and_missing_issue(tmp_path):
    root = _repo(tmp_path)
    ui = agent.JsonUI(out=io.StringIO(), allow=["git"])
    a = agent.Agent(root, "gemma4:12b", ui=ui)
    ui.approve_command = lambda c: False

    # 1. Stale tests when undo has edits
    a.ws.undo.append(("edit", "panel.css"))
    a.ws.tests_ok_at = None
    out = a.ws.run_command(_gh_cmd())
    assert "NOT RUN: run the project's tests first" in out

    # 2. Uncommitted tracked changes
    a.ws.tests_ok_at = len(a.ws.undo)
    (root / "panel.css").write_text("dirty\n")
    out = a.ws.run_command(_gh_cmd())
    assert "working tree has uncommitted changes" in out
    subprocess.run(["git", "checkout", "--", "panel.css"], cwd=root, check=True)

    # 3. Added debug statements in non-test source files (#280)
    (root / "app.py").write_text("def f():\n    breakpoint()\n")
    (root / "tests").mkdir()
    (root / "tests" / "test_app.py").write_text("def test_f():\n    breakpoint()\n")
    subprocess.run(["git", "add", "app.py", "tests/test_app.py"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "add debug"], cwd=root, check=True)
    assert prtext.debug_artifacts(root) == ["app.py: breakpoint("]
    out = a.ws.run_command(_gh_cmd())
    assert "diff adds debug statements (app.py: breakpoint()" in out
    (root / "app.py").write_text("def f():\n    return 1\n")
    subprocess.run(["git", "commit", "-qam", "remove debug"], cwd=root, check=True)

    # 4. Missing issue link (unless --label no-issue) and Refs without Left on
    run = lambda *args: subprocess.run(args, cwd=root, check=True, capture_output=True)
    run("git", "switch", "-qc", "agy/no-issue-branch", "main")
    (root / "panel.css").write_text("a\nb\n")
    run("git", "commit", "-qam", "No issue ref")
    out = a.ws.run_command(_gh_cmd())
    assert "missing issue link" in out
    out_refs = a.ws.run_command(_gh_cmd(body=PR127 + "\n\nRefs #463"))
    assert "'Refs #N' PR must include a 'Left on #N: ...' line" in out_refs
    seen = []
    ui.approve_command = lambda c: seen.append(c) or False
    a.ws.run_command(_gh_cmd(extra="--label no-issue"))
    assert seen and "--label no-issue" in seen[0]

    # 5. A number nobody named (#311: "the worktree is issue311, so linking #311")
    a.ws.task_hint = "The tests of css fail in /tmp/issue311/project. Fix them and open a pull request. See line 12."
    closes = _gh_cmd(body=PR127 + "\n\nCloses #311")
    assert "nobody named issue #311" in a.ws.run_command(closes) and "--label no-issue" in a.ws.run_command(closes)
    for named in ("Fix #311", "fix issue 311.", "see https://github.com/o/r/issues/311"):
        a.ws.task_hint = named
        assert "nobody named" not in a.ws.run_command(closes), named
    a.ws.task_hint, a.ws.issues_read = "Fix the oldest bug", ["311\tOPEN\tCSS is broken"]
    assert "nobody named" not in a.ws.run_command(closes)
    a.ws.issues_read = []
    a.steer = [{"text": "this closes #311"}]   # the person says it while the worker runs
    assert a._take_steer() and "nobody named" not in a.ws.run_command(closes)
    a.ws.issues_read = []
    run("git", "commit", "-q", "--allow-empty", "-m", "Round dots (fixes #134)")   # maybe the person's own commit
    seen.clear()
    a.ws.run_command(_gh_cmd())
    assert seen
    run("git", "switch", "-qc", "agy/311-dots")
    assert "nobody named" not in a.ws.run_command(closes)


def test_needs_review_label_and_main_git_guard(tmp_path):
    root = _repo(tmp_path)

    # mentat/* branch auto-adds --label needs-review without duplicating
    new, _, err = prtext.rewrite_gh_create(_gh_cmd(), root, {})
    assert not err and "--label needs-review" in new
    new2, _, err2 = prtext.rewrite_gh_create(_gh_cmd(extra="--label needs-review"), root, {})
    assert not err2 and new2.count("needs-review") == 1

    # any other branch gets no such label
    subprocess.run(["git", "switch", "-qc", "agy/topic"], cwd=root, check=True, capture_output=True)
    new3, _, err3 = prtext.rewrite_gh_create(_gh_cmd(), root, {})
    assert not err3 and "needs-review" not in new3

    # main_git_guard does NOT suggest `gh pr merge <n> --auto --squash`
    subprocess.run(["git", "switch", "-q", "main"], cwd=root, check=True, capture_output=True)
    ui = agent.JsonUI(out=io.StringIO(), allow=["git"])
    a = agent.Agent(root, "gemma4:12b", ui=ui)
    guard = a.ws.main_git_guard("git commit -m x")
    assert guard and "gh pr merge" not in guard


def test_pr_create_on_mentat_branch_emits_new_chat_boundary(tmp_path, monkeypatch):
    root = _repo(tmp_path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text("#!/bin/sh\necho 'https://github.com/org/repo/pull/42'\n")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")

    infos = []
    ui = agent.JsonUI(out=io.StringIO(), allow=["gh"])
    ui.info = lambda text: infos.append(text)
    ui.approve_command = lambda c: True
    a = agent.Agent(root, "gemma4:12b", ui=ui)

    out = a.ws.run_command(_gh_cmd())
    expected = "PR #42 opened on mentat/dots — start a New chat before picking up another issue."
    assert expected in out
    assert expected in infos


def test_rewrite_strips_hallucinated_close_flag_and_tracks_own_body_file(tmp_path):
    root = _repo(tmp_path)
    cmd = (
        "gh pr create --title 'Fix: skip install' "
        "--body 'Skip install when present.\n- src/mentat/windows.py: skip install' "
        "--close '#534' --label needs-review"
    )
    new, body, err = prtext.rewrite_gh_create(cmd, root, {"pytest": (True, "2 passed")}, lenient=True)
    assert not err
    assert "--close" not in new and "#534" not in new
    assert "--label needs-review" in new
    assert "Closes #534." in body
    body_file = new.split("--body-file ")[1].split()[0]
    assert body_file in prtext.OWN_BODY_FILES

    # Boolean-style --close drops --close without eating --label
    cmd_bool = (
        "gh pr create --title 'Fix: skip install' "
        "--body 'Skip install when present.\n- src/mentat/windows.py: skip install' "
        "--close --label needs-review"
    )
    new_bool, _, err_bool = prtext.rewrite_gh_create(cmd_bool, root, {"pytest": (True, "2 passed")}, lenient=True)
    assert not err_bool
    assert "--close" not in new_bool
    assert "--label needs-review" in new_bool


def test_prepush_failure_blocks_pr_create_and_merge_even_after_narrow_pytest(tmp_path, monkeypatch):
    root = _repo(tmp_path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (
        ("gh", "#!/bin/sh\necho 'https://github.com/org/repo/pull/42'\n"),
        ("pytest", "#!/bin/sh\necho '1 passed'\n"),
    ):
        p = bin_dir / name
        p.write_text(body)
        p.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")

    scripts = root / "scripts"
    scripts.mkdir()
    prepush = scripts / "prepush.sh"
    prepush.write_text("#!/bin/sh\nexit 1\n")
    prepush.chmod(0o755)
    subprocess.run(["git", "add", "scripts/prepush.sh"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "add prepush"], cwd=root, check=True)

    ui = agent.JsonUI(out=io.StringIO(), allow=["gh"])
    ui.approve_command = lambda c: True
    a = agent.Agent(root, "gemma4:12b", ui=ui)

    # 1. prepush.sh fails -> narrow pytest passes -> gh pr create & merge are STILL blocked
    out = a.ws.run_command("./scripts/prepush.sh")
    assert out.startswith("FAILED (exit code 1)")
    assert a.ws.prepush_failed_at == len(a.ws.undo)

    assert "1 passed" in a.ws.run_command("pytest -q")
    assert a.ws.tests_ok_at == len(a.ws.undo)

    blocked_create = a.ws.run_command(_gh_cmd())
    assert "scripts/prepush.sh failed since your last edit" in blocked_create
    blocked_merge = a.ws.run_command("gh pr merge 42 --auto --squash")
    assert "scripts/prepush.sh failed since your last edit" in blocked_merge

    # 2. prepush.sh passes -> clears prepush_failed_at, sets tests_ok_at, allows gh pr create
    prepush.write_text("#!/bin/sh\necho 'All checks passed'\n")
    subprocess.run(["git", "commit", "-qam", "fix prepush"], cwd=root, check=True)
    assert "All checks passed" in a.ws.run_command("./scripts/prepush.sh")
    assert a.ws.prepush_failed_at is None
    assert a.ws.tests_ok_at == len(a.ws.undo)
    assert "https://github.com/org/repo/pull/42" in a.ws.run_command(_gh_cmd())

    # 3. prepush.sh fails -> new edit advances len(undo) -> narrow pytest passes -> old prepush_failed_at no longer blocks
    prepush.write_text("#!/bin/sh\nexit 1\n")
    subprocess.run(["git", "commit", "-qam", "break prepush again"], cwd=root, check=True)
    assert a.ws.run_command("./scripts/prepush.sh").startswith("FAILED (exit code 1)")
    assert a.ws.prepush_failed_at == len(a.ws.undo)

    a.ws.undo.append(("edit", "panel.css"))
    assert "1 passed" in a.ws.run_command("pytest -q")
    assert a.ws.tests_ok_at == len(a.ws.undo)
    assert "https://github.com/org/repo/pull/42" in a.ws.run_command(_gh_cmd())


def test_long_worktree_check_label_and_action_entry():
    cmd = (
        "uv run pytest -q "
        ".mentat/worktrees/dogfood-unblocker-590-very-long-worktree-slug/tests/test_shai_hulud.py "
        "tests/test_command_rules.py"
    )
    assert 120 < len(cmd) <= 300
    assert prtext.check_label(cmd) == cmd

    entry = agent.action_entry("run_command", {"command": cmd}, "exit code 0\n12 passed in 0.5s")
    assert entry["result"] == "12 passed in 0.5s"
    assert 100 < len(entry["what"]) <= 500

    pr_cmd = "git add src/a.py\ngh pr create --title 'Fix' --body-file /tmp/b.md"
    pr_entry = agent.action_entry("run_command", {"command": pr_cmd}, "exit code 0\nhttps://github.com/o/r/pull/42")
    assert pr_entry["url"] == "https://github.com/o/r/pull/42"


def test_multiline_check_label_and_action_entry():
    cases = [
        ("export PYTHONPATH=$PYTHONPATH:$(pwd)/src\nuv run pytest -q", "uv run pytest -q"),
        ("# comment\nuv run --group dev pytest -q -n auto", "uv run --group dev pytest -q -n auto"),
        ("git status\nscripts/prepush.sh", "scripts/prepush.sh"),
        ("# don't skip\nuv run pytest -q", "uv run pytest -q"),
        ("# don't skip\nscripts/prepush.sh", "scripts/prepush.sh"),
        ('git commit -m "Fix\n\nuv run pytest -q"', ""),
    ]
    for cmd, want in cases:
        assert prtext.check_label(cmd) == want, cmd

    entry = agent.action_entry(
        "run_command",
        {"command": "export PYTHONPATH=$PYTHONPATH:$(pwd)/src\nuv run pytest -q"},
        "exit code 0\n5 passed in 0.2s",
    )
    assert entry["check"] == "uv run pytest -q"


def test_cleanup_body_files_unlinks_and_ignores_missing(tmp_path):
    existing = tmp_path / "mentat-pr-existing.md"
    existing.write_text("body")
    missing = tmp_path / "mentat-pr-missing.md"
    prtext.OWN_BODY_FILES.add(str(existing))
    prtext.OWN_BODY_FILES.add(str(missing))

    prtext._cleanup_body_files()

    assert not existing.exists()
    assert str(existing) not in prtext.OWN_BODY_FILES
    assert str(missing) not in prtext.OWN_BODY_FILES


def test_run_command_unlinks_pr_body_file_after_gh_create(tmp_path, monkeypatch):
    root = _repo(tmp_path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text("#!/bin/sh\necho 'https://github.com/org/repo/pull/99'\n")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")

    seen_cmds = []
    ui = agent.JsonUI(out=io.StringIO(), allow=["gh"])
    ui.approve_command = lambda c: seen_cmds.append(c) or True
    a = agent.Agent(root, "gemma4:12b", ui=ui)

    before = set(prtext.OWN_BODY_FILES)
    out = a.ws.run_command(_gh_cmd())
    assert "https://github.com/org/repo/pull/99" in out
    assert seen_cmds
    body_file = seen_cmds[0].split("--body-file ")[1].split()[0]
    assert not os.path.exists(body_file)
    assert set(prtext.OWN_BODY_FILES) == before


def test_a_check_of_an_undone_edit_does_not_count_for_the_next_edit(tmp_path, monkeypatch):
    root = _repo(tmp_path)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("gh", "#!/bin/sh\necho merged\n"), ("pytest", "#!/bin/sh\necho '1 passed'\n")):
        (bin_dir / name).write_text(body)
        (bin_dir / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    ui = agent.JsonUI(out=io.StringIO(), allow=["gh"])
    ui.approve_command = lambda c: True
    ui.approve_edit = lambda *a, **k: True
    ui.check_diagnostics = lambda *a, **k: None
    ws = agent.Agent(root, "gemma4:12b", ui=ui).ws
    ws.use_worktree = False
    ws.ensure_branch = lambda: (True, "")
    merge = "gh pr merge 42 --auto --squash"

    ws.write_file("n.txt", "one\n")
    assert "1 passed" in ws.run_command("pytest -q")
    ws.write_file("n.txt", "two\n")
    ws.undo_last()
    assert "merged" in ws.run_command(merge), "back to the tested code: its pass still counts"

    ws.undo_last()
    ws.write_file("n.txt", "three\n")   # same number of edits as when the tests passed, other code
    assert "no test run has passed since your last edit" in ws.run_command(merge)
    assert not any("pytest" in name for name in ws.final_checks())

    ws.prepush_failed_at = len(ws.undo)
    ws.undo_last()
    ws.write_file("n.txt", "four\n")
    assert "no test run has passed since your last edit" in ws.run_command(merge)


@pytest.fixture
def gate(tmp_path, monkeypatch):
    """gate(command, *what the tests print, code) runs it after an edit and says if a merge may follow: a real shell, a stand-in for each tool."""
    root, bin_dir = _repo(tmp_path), tmp_path / "bin"
    (root / "scripts").mkdir()
    bin_dir.mkdir()
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    ui = agent.JsonUI(out=io.StringIO(), allow=["gh"])
    ui.approve_command = lambda c: True
    ui.approve_edit = lambda *a, **k: True
    ui.check_diagnostics = lambda *a, **k: None
    ws = agent.Agent(root, "gemma4:12b", ui=ui).ws
    ws.use_worktree = False
    ws.ensure_branch = lambda: (True, "")

    def tool(name, said="", code=0):
        p = root / name if "/" in name else bin_dir / name
        p.write_text(f"#!/bin/sh\ncat <<'END'\n{said}\nEND\nexit {code}\n")
        p.chmod(0o755)

    def run(command, said, code=0, edit=True):
        for name in ("pytest", "npm", "scripts/prepush.sh"):
            tool(name, said, code)
        if edit:
            ws.write_file("n.txt", f"{len(ws.undo)}\n")
        ws.run_command(command)
        return "merged" in ws.run_command("gh pr merge 42 --auto --squash")

    tool("gh", "merged")
    tool("ruff", "All checks passed!")
    run.ws, run.tool = ws, tool
    return run


BAD, GOOD = "FAILED tests/test_a.py::test_b - assert 1 == 2\n3 failed, 42 passed in 7.68s", "....\n45 passed in 7.68s"


@pytest.mark.parametrize("command", ["pytest -q | tail -5", "pytest -q 2>&1 | head -1", "pytest -q || true", "pytest -q; echo done", "pytest -q | grep -o '[0-9]* passed'",
                                     "pytest -q > out.txt; tail -c 9 out.txt", "pytest -q & sleep 0.2", "ruff check . && pytest -q | tail -1", "ruff check src tests",
                                     "npm test | tail -1", "scripts/prepush.sh | tail -1", "pytest -q a | head -1; echo '1 passed in 0.1s'; pytest -q b | head -1"])
def test_failed_tests_that_a_command_hides_dont_let_a_merge_through(gate, command):
    # Issue 1593: `pytest | tail` with failed tests ended with 0, and `gh pr merge` went ahead.
    assert not gate(command, BAD, 1)
    assert not any(ok and "test" in label and "ruff" not in label for label, (ok, _) in gate.ws.final_checks().items())
    assert "Run the test command alone" in gate.ws.run_command("gh pr merge 42")


@pytest.mark.parametrize("command", ["pytest -q", "pytest -q | tail -1", "pytest -q; echo done", "ruff check . && pytest -q", "pytest -q a | tail -1; pytest -q b | tail -1"])
def test_passed_tests_let_a_merge_through_behind_a_pipe_too(gate, command):
    assert gate(command, GOOD)


@pytest.mark.parametrize("command", ["npm test", "cd . ; npm test", "cd .\nnpm test", "npm test -- --grep 'a|b'", "npm test \\\n  -- a", "npm test && echo 'fix: x; y'", "npm test > out.txt 2>&1"])
def test_the_exit_code_decides_alone_when_nothing_can_hide_it(gate, command):
    assert gate(command, "sh: 1: husky: not found\nFound 3 errors.")   # words of its own, no line that mentat knows
    assert not gate(command, GOOD, 1)


def test_tests_that_may_never_have_run_are_no_pass(gate):
    assert not gate("true || pytest -q", GOOD)


def test_escaped_double_quotes_dont_hide_a_semicolon_after_tests(gate):
    cmd = 'echo "a\\"" && pytest; echo "b"'
    assert prtext.hides_exit(cmd) is True
    assert prtext.hides_exit('echo "a\\\\" && pytest; echo "b"') is True
    assert prtext.hides_exit('pytest && echo "a\\"; b"') is False
    assert prtext.hides_exit('echo \\" && pytest; echo "b"') is True
    assert prtext.hides_exit("echo \\\\' && pytest; echo 'b'") is False, "a quote opens after an escaped backslash"
    assert not gate(cmd, BAD, 1)


def test_a_run_whose_end_is_cut_off_is_no_pass(gate):
    assert gate("pytest -q tests/test_a.py", GOOD)
    assert not gate("pytest -q | head -1", BAD, 1, edit=False), "a narrow pass doesn't make up for it"
    assert gate("pytest -q", GOOD, edit=False)


def test_prepush_behind_a_pipe(gate):
    for said in ("45 passed in 7.68s\nprepush: FAIL: uicheck", "45 passed in 7.68s"):   # its error line may go to 2>/dev/null
        assert not gate("scripts/prepush.sh 2>&1 | tail -5", said, 1)
    assert not gate("scripts/prepush.sh 2>&1 | tail -5", "prepush: FAIL: uicheck", 1)
    assert gate.ws.prepush_failed_at == len(gate.ws.undo)
    assert not gate("pytest -q", GOOD, edit=False), "a narrow pass doesn't make up for it"
    assert gate("scripts/prepush.sh 2>&1 | tail -5", "45 passed in 7.68s\nprepush: ok", edit=False)


def test_no_pull_request_for_a_commit_that_is_not_pushed(tmp_path):
    """#311: push and PR were refused as one command, then the worker sent only the PR part."""
    origin, root = tmp_path / "origin.git", tmp_path / "r"
    root.mkdir()
    _repo(root)
    git = lambda *a: subprocess.run(["git", *a], cwd=root, check=True, capture_output=True)
    git("init", "-q", "--bare", str(origin))
    git("remote", "add", "origin", str(origin))
    a = agent.Agent(root, "gemma4:12b", ui=agent.JsonUI(out=io.StringIO()))
    seen = []
    a.ws.ui.approve_command = lambda c: seen.append(c) and False
    pr = f"gh pr create --title 'Dots rail: round dots' --body {PR127!r}"
    assert "2 commits are not pushed yet" in a.ws.run_command(pr) and not seen
    r = a.ws.run_command(f"git push -u origin HEAD && gh pr create --title t --body {PR126!r}")
    assert "PR NOT OPENED" in r and "`git push` did not run either" in r and not seen
    r = a.ws.run_command(pr.replace("--body '", "--body 'After the git push failed: ", 1))
    assert "not pushed yet" in r and not seen   # the words in the text are no push
    git("push", "-qu", "origin", "HEAD")
    a.ws.run_command(pr)
    assert len(seen) == 1


def test_a_push_from_a_shallow_clone_counts(tmp_path):
    """Such a clone keeps no trace of a pushed branch, so git alone would call it unpushed forever."""
    up, root = tmp_path / "up", tmp_path / "r"
    up.mkdir()
    _repo(up)
    subprocess.run(["git", "switch", "-q", "main"], cwd=up, check=True)
    subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{up}", str(root)], check=True)
    for c in (["config", "user.name", "t"], ["config", "user.email", "t@t"], ["switch", "-qc", "mentat/x"],
              ["commit", "-q", "--allow-empty", "-m", "x"]):
        subprocess.run(["git", *c], cwd=root, check=True)
    a = agent.Agent(root, "gemma4:12b", ui=agent.JsonUI(out=io.StringIO()))
    a.ws.ui.approve_command = lambda c: "gh pr" not in c
    pr = f"gh pr create --title 'Dots rail: round dots' --body {PR127!r}"
    assert "1 commit is not pushed yet" in a.ws.run_command(pr)
    assert a.ws.run_command("git push -u origin HEAD").startswith("exit code 0")
    assert "not pushed" not in a.ws.run_command(pr)


def test_no_push_refusal_outside_a_repository(tmp_path):
    a = agent.Agent(tmp_path, "gemma4:12b", ui=agent.JsonUI(out=io.StringIO()))
    a.ws.ui.approve_command = lambda c: False
    assert "not pushed" not in a.ws.run_command(f"gh pr create --title 'Dots rail: round dots' --body {PR127!r}")


def test_a_branch_name_is_not_a_test_result():
    out = "exit code 0\n4 passed in 0.1s\n[mentat/fix-test-failure eef43f6] Fix 2 failed waits\n 1 file changed"
    assert prtext.check_result(out) == (True, "4 passed in 0.1s")
    assert prtext.check_result("exit code 0\ncreate mode 100644 docs/FAILURES.md failure") == (True, "OK")


PIPED = "uv run --group dev pytest -q 2>&1 | tail -5"
RED = ["FAILED (failures=7, errors=4)", "FAILED (skipped=1, unexpected successes=1)", "3 failed, 42 passed in 7.68s", "== 1 failed, 627 passed, 11 skipped in 86.06s (0:01:26) ==",
       "2 passed, 1 warning, 2 errors in 0.31s", "FAILED tests/test_a.py::test_b - assert 1 == 2", "tests/test_a.py:762: AssertionError",
       "ERROR: file or directory not found: tests/nope.py",
       "--- FAIL: TestSum (0.00s)", "FAIL\tshop/cart\t0.01s", "test result: FAILED. 3 passed; 1 failed; 0 ignored", "Tests:       1 failed, 4 passed, 5 total",
       "# fail 2", "Found 3 errors.", "Found 2 errors in 1 file (checked 4 source files)", "Found 5 errors (3 fixed, 2 remaining).",
       "src/a.ts(3,1): error TS2322: no", "✖ 4 problems (1 error, 3 warnings)", "  File \"a.py\", line 3\nSyntaxError: invalid syntax",
       "Ran 0 tests in 0.000s\n\nOK", "no tests ran in 0.01s"]


@pytest.mark.parametrize("said", RED)
def test_failed_tests_behind_a_pipe_are_not_passed(said):
    # Dec 28, the person's wafer runs: `python -m unittest | tail` ends with tail's 0, and seven failures were kept as passed.
    ok, line = prtext.check_result("exit code 0\n...\n" + said)
    assert not ok and line != "OK", said
    entry = agent.action_entry("run_command", {"command": PIPED}, "exit code 0\n...\n" + said)
    assert (entry["status"], entry["passed"]) == ("ok", False)   # the command itself did run


@pytest.mark.parametrize("said", [
    "5 passed in 0.2s", "Ran 11 tests in 0.031s\n\nOK", "5 passed, 1 xfailed in 0.2s", "0 failed, 3 passed in 1.0s", "Found 3 errors (3 fixed, 0 remaining).",
    "All checks passed!", "ok  \tshop/cart\t0.01s", "# fail 0", "✖ 2 problems (0 errors, 2 warnings)", "sh: 1: husky: not found\nTests:       4 passed, 4 total", "Traceback (most recent call last):\nValueError: logged on purpose\n4 passed in 0.1s",
    "ERROR: no lot (code 5)\nFAILED tests/a.py\nsh: 1: gone: not found\n9 passed in 0.1s", "test_errors (t.T) ... ok\nERROR handling is on\nRan 1 test in 0.001s\n\nOK", "Ran 0 tests in 0.000s\n\nOK\nRan 4 tests in 0.1s\n\nOK"])
def test_passed_tests_behind_a_pipe_stay_passed(said):
    cmd = PIPED if re.search(r"\d passed|Ran", said) else "npm test 2>&1 | tail -5"
    entry = agent.action_entry("run_command", {"command": cmd}, "exit code 0\n" + said)
    assert entry["passed"] is True, entry


def test_a_cut_off_or_refused_test_run_is_neither_passed_nor_failed(tmp_path):
    for cmd, out in [("pytest -q | head -3", "exit code 0\n......"), ("python -m unittest 2>&1 | grep FAILED", "FAILED (exit code 1)\n"),
                     ("sed -i s/a/b/ t.py && pytest -q", "error: [fix-arg] NOT RUN: this rewrites t.py in place"),
                     ("python3 -m pytest -q | tail -3", "exit code 0\n/usr/bin/python3: No module named pytest"),
                     ("pytest -q", "FAILED (exit code 127)\nbash: line 1: pytest: command not found")]:
        entry = agent.action_entry("run_command", {"command": cmd}, out)
        assert entry["passed"] is None, cmd
        got = facts.gather(tmp_path, [entry])
        assert not got["checks"] and len(got["not_run"]) == 1
        assert facts.unbacked("All tests pass.", got)
    # what the tests print doesn't count then either
    assert agent.action_entry("run_command", {"command": "pytest -q -s && git add ."}, "exit code 0\nFound 3 errors.\n5 passed")["passed"] is True
    # nothing in between that could hide the result: the exit code is the tests' own
    assert agent.action_entry("run_command", {"command": "pytest -qq"}, "exit code 0\n")["passed"] is True
    assert agent.action_entry("run_command", {"command": "pytest -q"}, "FAILED (exit code 2)\n")["passed"] is False


def test_a_red_run_behind_a_pipe_removes_the_claim_and_backs_the_commit(tmp_path):
    entry = agent.action_entry("run_command", {"command": "pytest -q | tail -3; git commit -qm x"}, "exit code 0\n2 failed, 1 passed in 0.1s")
    got = facts.gather(tmp_path, [entry])
    assert facts.unbacked("All tests pass.", got) == "a check failed (see Checks)"
    assert got["git"]["commits"] == 1
    assert any("FAILED (2 failed, 1 passed" in b for b in facts.bullets(got))


def test_reading_a_long_empty_output_is_quick():
    t0 = time.monotonic()
    assert prtext.check_result("exit code 0\n" + "\n" * 8000 + "2 failed in 0.1s") == (False, "2 failed in 0.1s")
    assert time.monotonic() - t0 < 1   # took 1.4 s when blank lines were tried one by one


def _run(cmd, out):
    return agent.action_entry("run_command", {"command": cmd}, out)


ONE_RED = "FAILED (exit code 1)\n1 failed, 3 passed in 0.1s"


@pytest.mark.parametrize("first, second, said, backed", [
    ("pytest -q tests/test_a.py", "pytest -x tests/test_a.py", "4 passed in 0.1s", True),
    ("pytest -q tests/test_a.py", "uv run pytest", "9 passed in 0.1s", True),
    ("cd a && pytest -q", "cd a && pytest", "4 passed in 0.1s", True),
    ("pytest -q", "pytest -q", "4 passed in 0.1s", True),
    ("pytest -q", "pytest -q", "1 passed in 0.1s", False),
    ("pytest -q", "pytest -q", "1 passed, 3 deselected in 0.1s", False),
    ("cd a && pytest -q", "cd b && pytest -q", "4 passed in 0.1s", False),
    ("pytest -q", "pytest", "1 passed in 0.1s", False),                    # fewer than before
    ("pytest -q", "pytest --sw", "1 passed, 3 deselected in 0.1s", False),
    ("pytest -q", "pytest --fixtures", "tmp_path", False),
    ("pytest -q", "python -m unittest", "Ran 9 tests in 0.1s\n\nOK", False),
    ("pytest -q", "pytest -k lots", "4 passed in 0.1s", False),
    ("pytest -q tests/test_a.py", "pytest tests/test_b.py", "4 passed in 0.1s", False),
    ("cd a && pytest -q", "cd b && pytest", "4 passed in 0.1s", False),
    ("cd a && pytest -q", "cd a && cd b && pytest", "4 passed in 0.1s", False),
    ("pytest -q", "(cd sub && pytest)", "4 passed in 0.1s", False),
    ("pytest -q", "uv run --directory sub pytest", "4 passed in 0.1s", False),
    ("ruff check .", "pytest", "4 passed in 0.1s", False)])
def test_a_later_pass_stands_for_a_failure_of_the_same_tests_only(tmp_path, first, second, said, backed):
    red, green = _run(first, ONE_RED), _run(second, "exit code 0\n" + said)
    got = facts.gather(tmp_path, [red, green])
    assert (facts.unbacked("All tests pass.", got) == "") is backed, got["checks"]
    assert facts.unbacked("All tests pass.", facts.gather(tmp_path, [green, red]))


def test_a_missing_test_tool_is_no_red_check(tmp_path):
    gone = _run("python3 -m pytest -q", "FAILED (exit code 1)\n/usr/bin/python3: No module named pytest")
    assert facts.unbacked("All tests pass.", facts.gather(tmp_path, [gone]))
    assert facts.unbacked("All tests pass.", facts.gather(tmp_path, [gone, _run("python3 -m unittest", "exit code 0\nRan 4 tests in 0.1s\n\nOK")])) == ""
    # the tests themselves printed it: they did run, and failed
    assert _run("pytest -q", "FAILED (exit code 1)\nsh: 1: gs: not found\n2 failed in 0.12s")["passed"] is False
    assert _run("pytest -q | head -20", "exit code 0\nsh: 1: gs: not found\ntests/test_a.py:12: AssertionError")["passed"] is False


def test_a_planned_file_that_a_command_wrote_is_not_untouched(tmp_path):
    p = plan.Plan(["report.md", "old.py"], [], ["write"])
    a = agent.Agent(tmp_path, "m", ui=agent.JsonUI(out=io.StringIO()))
    proj = tmp_path
    def left(since=60, names=p):
        return plan.untouched(names, [], lambda f: guards.written(a.ws, f, time.time() - since))
    (proj / "report.md").write_text("91.2")
    (proj / "old.py").write_text("x = 1")
    os.utime(proj / "old.py", (1, 1))
    assert plan.untouched(p, []) == ["report.md", "old.py"] and left() == ["old.py"]
    sub = tmp_path / "one"   # a project in a folder of projects, as a new worktree: every file is new, none is changed
    sub.mkdir()
    (sub / "b.py").write_text("x = 1")
    def git(*args, **env):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=sub, check=True, capture_output=True, env={**os.environ, **env})
    git("init"), git("add", "."), git("commit", "-m", "x", GIT_COMMITTER_DATE="2020-01-01T00:00:00Z")
    one = plan.Plan(["one/b.py"], [], ["write"])
    assert left(names=one) == ["one/b.py"]
    (sub / "b.py").write_text("x = 2")
    assert left(names=one) == []
    git("commit", "-am", "y")
    assert left(names=one) == []
