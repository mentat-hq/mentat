"""PR text written by the harness (prtext): fixed template, harness facts, walls refused."""

import io
import subprocess
from pathlib import Path

from mentat import agent, prtext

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
    run = lambda *a: subprocess.run(a, cwd=tmp_path, check=True, capture_output=True)  # noqa: E731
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
    new, body, err = prtext.rewrite_gh_create(cmd, root, {}, lenient=True)
    assert not err and "- `panel.css` (+2 −0)" in body and "Not tested" in body
    _, _, err = prtext.rewrite_gh_create('gh pr create --title t --body "$(cat <<EOF\nx\nEOF\n)"', root, {})
    assert "plain quoted" in err


def test_workspace_records_checks_and_rewrites_pr(tmp_path):
    root = _repo(tmp_path)
    ui = agent.JsonUI(out=io.StringIO(), allow=["git", "python3"])
    a = agent.Agent(root, "gemma4:12b", ui=ui, enable_mcp=False)
    seen = []
    ui.approve_command = lambda c: seen.append(c) or False  # don't really call gh
    a.ws.checks_seen.clear()
    a.ws.checks_seen.update({"python3 -m pytest -q": (True, "3 passed in 0.1s")})
    r = a.ws.run_command(f"gh pr create --title 'Fix dots turn rail style' --body {PR126!r}")
    assert r.startswith("error: [fix-arg] PR NOT OPENED") and not seen
    a.ws.run_command(f"gh pr create --title 'Dots rail: round dots' --body {PR127!r}")
    assert "--body-file" in seen[0]
    body = Path(seen[0].split("--body-file ")[1].split()[0]).read_text()
    assert "3 passed in 0.1s" in body and "Generated with mentat · gemma4:12b · offline" in body


def test_run_command_records_check_results(tmp_path):
    ui = agent.JsonUI(out=io.StringIO(), allow=["echo", "false"])
    a = agent.Agent(tmp_path, "gemma4:12b", ui=ui, enable_mcp=False)
    ui.approve_command = lambda c: True
    a.ws.run_command("echo '2 passed in 0.1s' # pytest")
    assert list(a.ws.checks_seen.values()) == [(True, "2 passed in 0.1s")]
    a.ws.run_command("echo '1 failed, 1 passed' && false # pytest")
    assert (False, "1 failed, 1 passed") in a.ws.checks_seen.values()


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
