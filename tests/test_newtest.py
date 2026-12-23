"""#650 NEW_TEST: a done diff that adds a public name but no test gets one note asking for a test."""
from __future__ import annotations

import time
from pathlib import Path

from mentat import newtest
from test_checks import _agent, _edit

ADD_DEF = "--- a/src/m.py\n+++ b/src/m.py\n@@ -1,1 +1,4 @@\n x = 1\n+\n+def scope_guard(path):\n+    return path\n"
ADD_METHOD = "--- a/src/m.py\n+++ b/src/m.py\n@@ -1 +1,3 @@\n class W:\n+    def scope_guard(self):\n+        pass\n"
ADD_TEST = "--- a/tests/test_m.py\n+++ b/tests/test_m.py\n@@ -1 +1,3 @@\n x\n+def test_scope_guard():\n+    assert 1\n"


def test_public_def_without_test_is_due():
    names, tested, code = newtest.facts(ADD_DEF)
    assert names == ["scope_guard"] and not tested and code
    assert "`scope_guard`" in newtest.note(names) and "This note comes once" in newtest.note(names)


def test_method_counts():
    assert newtest.facts(ADD_METHOD)[0] == ["scope_guard"]


def test_private_or_moved_name_is_not_new():
    private = ADD_DEF.replace("scope_guard", "_scope_guard")
    moved = ADD_DEF + "--- a/src/old.py\n+++ b/src/old.py\n@@ -1,2 +1 @@\n-def scope_guard(path):\n-    return path\n"
    assert newtest.facts(private)[0] == [] and newtest.facts(moved)[0] == []


def test_added_test_satisfies():
    names, tested, _ = newtest.facts(ADD_DEF + ADD_TEST)
    assert names == ["scope_guard"] and tested


def test_docs_or_test_only_diff_changes_no_code():
    docs = "--- a/README.md\n+++ b/README.md\n@@ -1 +1,2 @@\n x\n+def foo(): see docs\n"
    assert newtest.facts(docs) == ([], False, False)
    assert newtest.facts(ADD_TEST)[2] is False


def _run(tmp_path: Path, monkeypatch, value: str, deadline: str = "") -> tuple:
    if value:
        monkeypatch.setenv("MENTAT_NEW_TEST", value)
    else:
        monkeypatch.delenv("MENTAT_NEW_TEST", raising=False)
    if deadline:
        monkeypatch.setenv("MENTAT_DEADLINE", deadline)
    else:
        monkeypatch.delenv("MENTAT_DEADLINE", raising=False)
    (tmp_path / "m.py").write_text("X = 1\n")
    a = _agent(tmp_path)
    a.reviewer = "off"
    replies = iter([_edit("m.py", "X = 1", "X = 1\n\n\ndef scope_guard(path):\n    return path"),
                    {"role": "assistant", "content": "Done."}, {"role": "assistant", "content": "Done again."}])
    a.chat = lambda: next(replies)
    out = a.run("add scope_guard")
    notes = [str(m["content"]) for m in a.messages if m.get("role") == "user"]
    recs = [r for r in a.timeline if r.get("tool") == "new_test"]
    return out, notes, recs


def test_on_sends_the_note_once_then_logs_after(tmp_path, monkeypatch):
    out, notes, recs = _run(tmp_path, monkeypatch, "1")
    assert sum("Your change adds `scope_guard` but no test" in n for n in notes) == 1
    assert out == "Done again."
    assert [r["status"] for r in recs] == ["tripped", "after"] and recs[1]["test_added_after"] is False


def test_shadow_logs_and_never_notes(tmp_path, monkeypatch):
    out, notes, recs = _run(tmp_path, monkeypatch, "shadow")
    assert out == "Done." and not any("but no test" in n for n in notes)
    assert [r["status"] for r in recs] == ["tripped"]


def test_off_is_silent(tmp_path, monkeypatch):
    out, notes, recs = _run(tmp_path, monkeypatch, "")
    assert out == "Done." and recs == []


def test_near_the_deadline_skips(tmp_path, monkeypatch):
    out, notes, recs = _run(tmp_path, monkeypatch, "1", deadline=str(int(time.time() - 1)))
    assert out == "Done." and [r["status"] for r in recs] == ["skipped_deadline"]


def test_error_fails_open(tmp_path, monkeypatch):
    import mentat.tripwires as tw
    monkeypatch.setattr(tw, "_task_diff", lambda agent: (_ for _ in ()).throw(RuntimeError("boom")))
    out, notes, recs = _run(tmp_path, monkeypatch, "1")
    assert out == "Done." and recs and recs[0]["status"] == "error"


def test_nested_property_and_comment_cases():
    nested = "+++ b/src/m.py\n+def _helper():\n+        def inner():\n+            pass\n"
    prop = "+++ b/src/m.py\n+class W:\n+    @property\n+    def size(self):\n+        return 1\n"
    assert newtest.facts(nested)[0] == [] and newtest.facts(prop)[0] == ["W"]
    comment = ADD_DEF + "+++ b/tests/test_m.py\n+# assert nothing yet\n"
    assert newtest.facts(comment)[1] is False


def test_re_signed_name_does_not_hide_a_new_one_elsewhere():
    resign = "+++ b/src/m.py\n-def run(a):\n+def run(a, b):\n+++ b/src/n.py\n+def run(x):\n"
    assert newtest.facts(resign)[0] == ["run"]


def test_a_test_written_by_a_command_counts(tmp_path: Path):
    import subprocess
    for c in (["init", "-q"], ["config", "user.email", "t@l"], ["config", "user.name", "t"]):
        subprocess.run(["git", *c], cwd=tmp_path, check=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_new.py").write_text("def test_scope_guard():\n    assert True\n")
    names, tested, _ = newtest.facts(ADD_DEF + "\n" + newtest.shell_test_diff(tmp_path))
    assert names == ["scope_guard"] and tested


def test_after_record_sees_the_added_test(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_NEW_TEST", "1")
    monkeypatch.delenv("MENTAT_DEADLINE", raising=False)
    (tmp_path / "m.py").write_text("X = 1\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_m.py").write_text("import m\n")
    a = _agent(tmp_path)
    a.reviewer = "off"
    a.auto_checks = False
    replies = iter([_edit("m.py", "X = 1", "X = 1\n\n\ndef scope_guard(path):\n    return path"),
                    {"role": "assistant", "content": "Done."},
                    _edit("tests/test_m.py", "import m", "import m\n\n\ndef test_scope_guard():\n    assert m.scope_guard('a') == 'a'"),
                    {"role": "assistant", "content": "Added the test."}])
    a.chat = lambda: next(replies)
    assert a.run("add scope_guard") == "Added the test."
    recs = [r for r in a.timeline if r.get("tool") == "new_test"]
    assert [r["status"] for r in recs] == ["tripped", "after"] and recs[1]["test_added_after"] is True


def test_plan_mode_and_middle_step_skip(tmp_path, monkeypatch):
    monkeypatch.setenv("MENTAT_NEW_TEST", "1")
    a = _agent(tmp_path)
    a.plan = True
    assert newtest.at_done(a, "t", lambda k: None, 0.0) == ""
    a.plan = False
    a.step, a.work_plan = 1, type("P", (), {"steps": [1, 2, 3]})()
    assert newtest.at_done(a, "t", lambda k: None, 0.0) == ""
    assert not [r for r in a.timeline if r.get("tool") == "new_test"]


def test_tripwire_note_first_then_new_test_next_done(tmp_path, monkeypatch):
    import mentat.tripwires as tw
    sent = iter(["(tripwire note)"])
    monkeypatch.setattr(tw, "at_done", lambda agent, task, trip: next(sent, ""))
    monkeypatch.setenv("MENTAT_NEW_TEST", "1")
    monkeypatch.delenv("MENTAT_DEADLINE", raising=False)
    (tmp_path / "m.py").write_text("X = 1\n")
    a = _agent(tmp_path)
    a.reviewer = "off"
    replies = iter([_edit("m.py", "X = 1", "X = 1\n\n\ndef scope_guard(path):\n    return path")]
                   + [{"role": "assistant", "content": "Done."}] * 4)
    a.chat = lambda: next(replies)
    a.run("add scope_guard")
    notes = [str(m["content"]) for m in a.messages if m.get("role") == "user"]
    i, j = notes.index("(tripwire note)"), next(k for k, n in enumerate(notes) if "but no test" in n)
    assert i < j
