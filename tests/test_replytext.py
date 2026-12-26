"""No walls of text in the chat: every reply mentat shows goes through replytext.tidy, and these samples
(real worker results from mentat's own logs) must come out short and scannable."""
from mentat import orchestrator as om, replytext

# The reply in the person's screenshot (Dec 17): a run-on list joined with semicolons, file paths, a
# doubled period and an empty "Failed edits: ." field.
SCREENSHOT = ("NOT finished. Steps not done: 2. Update vscode-extension/media/panel.js to handle Shai-Hulud mode "
              "selection and update UI.; 3. Update vscode-extension/extension.js to handle Shai-Hulud mode and store "
              "it in workspaceState.; 4. Update src/mentat/agent.py to ensure only the base command is stored in "
              "remember_options to prevent re-prompts.; 5. Update src/mentat/access.py to bypass all safety checks "
              "if Shai-Hulud mode is active.. Failed edits: .\n\nStep 1: Stopped after 200 steps. Say 'continue' "
              "to keep going.")

LONG_FIRST = ("The merge of the `docs/add-roadmap` branch into `main` was performed locally. Since the `main` branch "
              "is protected and cannot be pushed directly to the remote repository, a Pull Request (PR #133) was "
              "created to merge the changes from `docs/add-roadmap` into `main`. This fulfills the requirement to "
              "\"push the changes to origin\" via the standard workflow for this repository, which keeps main protected.\n\nFinally, the "
              "`docs/add-roadmap` branch was deleted locally.\n\nSummary of actions:\n1. Merged `docs/add-roadmap` "
              "into `main` locally.\n2. Created Pull Request #133.\n3. Deleted the `docs/add-roadmap` branch locally.")

GOOD = ("I fixed `add` in `calc.py` so it returns the sum, and checked it with `python3 -m py_compile calc.py`.\n\n"
        "Summary of changes:\n- Modified `calc.py`: changed `return a - b` to `return a + b`.")

SAMPLES = [SCREENSHOT, LONG_FIRST, GOOD]


def test_the_checker_sees_the_walls():
    probs = " | ".join(replytext.wall_problems(SCREENSHOT))
    for want in ("semicolons", "empty field", "doubled period", "first paragraph"):
        assert want in probs, probs
    assert replytext.wall_problems(LONG_FIRST)
    assert replytext.wall_problems(GOOD) == []


def test_tidy_leaves_no_wall_and_keeps_the_content():
    for s in SAMPLES:
        out = replytext.tidy(s)
        assert replytext.wall_problems(out) == [], (out, replytext.wall_problems(out))
        for word in ("panel.js", "access.py", "PR #133", "py_compile"):
            assert (word in s) == (word in out), word


def test_tidy_turns_a_semicolon_list_into_bullets_and_drops_empty_fields():
    out = replytext.tidy(SCREENSHOT)
    assert "Failed edits" not in out and ".." not in out and ";" not in out
    assert out.count("\n- ") == 4


def test_code_is_never_cut():
    code = "`int(round(... * 100))`"
    assert replytext.sentences(f"It used {code}. Now it's exact.") == [f"It used {code}.", "Now it's exact."]
    assert replytext.sentences("A lone ` mark. Next one.") == ["A lone ` mark.", "Next one."]
    loop = "`for (i = 0; i < n; i++) x; y`"
    assert replytext.tidy(f"Fixed the loop {loop} in a.js.") == f"Fixed the loop {loop} in a.js."
    for pad in range(300, 420):  # one long sentence, cut near its code
        for after in (" ", ", ", ". then "):
            out = replytext.tidy("word " * (pad // 5) + "y" * (pad % 5) + f" {code}{after}" + "word " * 30)
            assert code in out, out
    diff = "Compare with `git diff main..HEAD`."
    assert replytext.tidy(diff) == diff and replytext.wall_problems(diff) == []


def test_a_list_heading_is_not_an_empty_field():
    assert "Summary of changes:" in replytext.tidy(GOOD)


def test_unfinished_step_run_reads_short():
    steps = ["Create vscode-extension/media/sandworm.svg",
             "Update vscode-extension/media/panel.js to handle Shai-Hulud mode selection and update UI.",
             "Update vscode-extension/extension.js to handle Shai-Hulud mode and store it in workspaceState.",
             "Update src/mentat/agent.py to ensure only the base command is stored in remember_options.",
             "Update src/mentat/access.py to bypass all safety checks if Shai-Hulud mode is active."]
    head = om.Orchestrator.unfinished_head(5, 0, steps, ["src/mentat/cli.py"], om._stop_reason("Stopped after 200 steps."))
    lines = head.splitlines()
    assert lines[0] == "**Not finished:** 0 of 5 steps done (it hit the 200-step limit)."
    assert lines[2] == "- Edit failed in `cli.py`" and lines[-1] == "- and 2 more" and len(lines) == 7
    assert all(len(ln) <= 80 for ln in lines) and "vscode-extension/" not in head
    assert replytext.wall_problems(head + "\n\nStep 1: Stopped after 200 steps.") == []


def test_a_bad_tool_call_with_no_path_is_not_a_failed_edit():
    from mentat import agent
    acts = [{"kind": "edit", "what": "", "status": "failed"}, {"kind": "edit", "what": "a.py", "status": "ok"}]
    assert agent.unfinished_edits(acts) == []


def test_stopped_steps_count_as_not_done():
    assert om._stopped("Stopped after 200 steps. Say 'continue' to keep going.")
    assert om._stopped("Stopped: `search` kept giving the same result.")
    assert not om._stopped("Done: step 2 is complete.")


def test_tooltips_stay_short():
    """Hover text is a hint, not a manual: the mode buttons' tooltips fit on one line."""
    import re
    from pathlib import Path
    html = (Path(__file__).resolve().parents[1] / "vscode-extension/media/panel.html").read_text()
    long = [t for t in re.findall(r'title="([^"]*)"', html) if len(t) > 90]
    assert not long, long
    from mentat import agent
    assert all(len(p["short"]) <= 70 for p in agent.AUTO_PRESETS.values())


def test_a_long_table_stays_in_one_piece():
    table = "| Tool | Yield |\n|---|---|\n" + "\n".join(f"| ETCH{i:02} | {90 + i / 10:.1f}% of all its lots |" for i in range(30))
    assert replytext.tidy(table) == table and replytext.tidy(f"Per tool:\n\n{table}") == f"Per tool:\n\n{table}"


def test_sentences_with_semicolons_are_no_list():
    text = "All 58 were compared; sensor_31 is next. All rows were used; none was empty. One column was skipped; it holds text."
    assert replytext.tidy(text) == text
