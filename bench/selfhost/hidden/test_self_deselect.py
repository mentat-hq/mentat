"""Hidden test for `self-deselect`: leaving out test_old must not hide what the change broke in test_older."""
import subprocess

import pytest
from test_checks import _agent, _edit


def fix_add(root, older):
    """The final message after mentat fixed add(), with one test that was broken before and one named almost like it."""
    (root / "mod.py").write_text("def add(a, b):\n    return a - b\n")
    (root / "tests").mkdir()
    (root / "tests/test_other.py").write_text(
        f"from mod import add\n\n\ndef test_old():\n    assert False, 'broken before the task'\n\n\n{older}")
    (root / "tests/test_fine.py").write_text("def test_fine():\n    pass\n")
    (root / "conftest.py").write_text("import sys, os\nsys.path.insert(0, os.path.dirname(__file__))\n")
    (root / ".gitignore").write_text("__pycache__/\n.mentat/\n")
    for c in (["init", "-q"], ["config", "user.email", "t@local"], ["config", "user.name", "t"], ["add", "-A"], ["commit", "-qm", "base"]):
        subprocess.run(["git", *c], cwd=root, check=True)
    a = _agent(root)
    replies = iter([_edit("mod.py", "return a - b", "return a + b")] + [{"role": "assistant", "content": "Fixed add."}] * 6)
    a.chat = lambda: next(replies)
    out = a.run("add() subtracts; make it add")
    return out, any("ran the project's checks" in str(m["content"]) for m in a.messages if m.get("role") == "user")


@pytest.mark.parametrize("name", ["test_older", "test_old_too"])
def test_a_new_failure_next_to_the_old_one_is_seen(tmp_path, name):
    out, sent_back = fix_add(tmp_path, f"def {name}():\n    assert add(3, 3) == 0\n")
    assert sent_back and not out.startswith("Note:")


def test_only_the_old_failure_is_still_left_out(tmp_path):
    out, sent_back = fix_add(tmp_path, "def test_older():\n    assert add(3, 0) == 3\n")
    assert not sent_back and out.startswith("Note: the full test suite passes apart from 1 test(s)") and "::test_old." in out
