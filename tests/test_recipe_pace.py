"""The real VS Code check gives VS Code its inputs at a person's pace (scripts/uicheck/pace.mjs)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def waits(steps, recipe=None):
    """Each step is (time it comes, step). How long does each wait, when it is done at once after its wait?"""
    js = f"""import {{ pacer }} from {json.dumps((ROOT / "scripts/uicheck/pace.mjs").as_uri())};
const p = pacer({json.dumps(recipe or {})}), out = [];
for (const [at, step] of {json.dumps(steps)}) {{ const w = p.wait(step, at); out.push(w); p.done(step, at + w); }}
console.log(JSON.stringify(out));"""
    return json.loads(subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, check=True, timeout=30).stdout)


KEY, CLICK, NOW = {"key": "Escape"}, {"workbench": ".tab"}, 1_800_000_000_000


def test_the_first_input_never_waits_and_a_quick_second_one_does():
    assert waits([[NOW, CLICK], [NOW + 100, KEY], [NOW + 900, CLICK], [NOW + 1000, {"insert": "a"}]]) == [0, 300, 0, 300]
    for step in ({"command": "View: Split Editor Down"}, {"reloadWindow": True}):
        assert waits([[NOW, step], [NOW + 100, step]]) == [0, 300]


def test_only_inputs_to_vs_code_wait():
    others = [{"wait": "1"}, {"sleep": 5}, {"mouse": "#a"}, {"click": "#a"}, {"workbenchAssert": "true"}, {"send": "hi"}]
    assert waits([[NOW, KEY], *[[NOW + 10, s] for s in others], [NOW + 100, KEY]]) == [0, *[0] * len(others), 300]


def test_a_click_made_by_a_checks_script_counts():
    assert waits([[NOW, {"workbenchAssert": "document.querySelector('.x').click()"}], [NOW + 100, CLICK]]) == [0, 300]


def test_a_check_of_fast_typing_can_say_so():
    assert waits([[NOW, KEY], [NOW + 10, {"key": "h", "pace": False}], [NOW + 110, KEY]]) == [0, 0, 300]
    assert waits([[NOW, KEY], [NOW + 10, KEY]], {"pace": False}) == [0, 0]


def test_the_runner_paces_and_the_picture_cache_knows_it():
    real = (ROOT / "scripts/vscode-real-check.mjs").read_text(encoding="utf-8")
    assert "await sleep(pace.wait(step));" in real and "pace.done(step);" in real
    assert '"scripts/uicheck/pace.mjs"' in (ROOT / "scripts/mockups/fidelity.mjs").read_text(encoding="utf-8")
