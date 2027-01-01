"""What mentat tells a model that reads a JMP script (src/mentat/jsl-python.md), and the rule of its test (bench/ladder/jsl-sheet.py)."""
import runpy
from pathlib import Path

from mentat.agent import JsonUI
from mentat.workspace import JSL, MAX_TOOL_OUTPUT, Workspace, fit_result


def test_a_jmp_script_comes_with_the_differences_to_python(tmp_path):
    (tmp_path / "limits.JSL").write_text('dt = Open( "film.csv" );\n' + "x = 1;\n" * 900)
    (tmp_path / "limits.py").write_text("x = 1\n")
    ws = Workspace(tmp_path, JsonUI(auto_edit=True))
    got = ws.read_file("limits.JSL")
    assert 'method="weibull"' in got and "1904" in got and "never say that the result matches JMP" in got and '    1 dt = Open( "film.csv" );' in got
    assert "never say" in fit_result("read_file", got) and len(JSL.read_text()) < MAX_TOOL_OUTPUT / 3  # most of the room is the script's
    assert "weibull" not in ws.read_file("limits.JSL", 301) + ws.read_file("limits.py")


def test_the_rule_of_the_test():
    step = runpy.run_path(str(Path(__file__).parent.parent / "bench/ladder/jsl-sheet.py"))["step"]

    def end(right):
        rows = []
        while isinstance(k := step(rows), tuple):
            rows.append({**dict(zip(("arm", "task", "seed"), k, strict=True)), "pass": right(*k), "why": "", "claims": []})
        return len(rows), k.split(":")[0][:5]
    assert end(lambda arm, task, seed: arm == "sheet") == (12, "Right") and end(lambda *k: True) == (12, "No") and end(lambda arm, task, seed: task == "runs") == (5, "No, l")
