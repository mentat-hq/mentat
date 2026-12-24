"""ui/src/shared/place.ts: where a page stands in VS Code's window, learned from the mouse."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parents[1] / "ui"
pytestmark = pytest.mark.skipif(not shutil.which("node") or not (UI / "node_modules").exists(), reason="needs node and ui/node_modules")

# A tab 1562 x 909 that starts at 353, 68 in a window of 1920 x 1010. at(x, y): the mouse there in the page, at this zoom.
CODE = """
const { Place, corner } = await import("data:text/javascript;base64," + Buffer.from((await import("esbuild")).transformSync(
  (await import("node:fs")).readFileSync("src/shared/place.ts", "utf8"), { loader: "ts" }).code).toString("base64"));
const page = { width: 1562, height: 909 }, box = { width: 700, height: 560 }, place = new Place();
let zoom = 1, left = 353;
const outer = () => ({ width: 1920 * zoom, height: 1010 * zoom });
const at = (x, y) => place.moved({ atX: (left + x) * zoom, atY: (68 + y) * zoom, cX: x, cY: y });
const box_ = (p = page) => corner(place.middle(outer(), p), box, p) ?? null;
"""


def run(body):
    done = subprocess.run(["node", "--input-type=module", "-e", CODE + "console.log(JSON.stringify(await (async () => {" + body + "})()));"],
                          cwd=UI, capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


MIDDLE = {"x": 257, "y": 157}  # 1920/2 - 353 - 350, 1010/2 - 68 - 280


@pytest.mark.parametrize("zoom", [1, 1.2, 1.44, 0.8333, 1.5])
def test_two_places_of_the_mouse_give_the_windows_middle_at_any_zoom(zoom):
    assert run(f"zoom = {zoom}; at(100, 100); at(500, 300); return box_();") == MIDDLE


def test_nothing_is_guessed_before_the_mouse_moved_far_enough():
    assert run("const a = box_(); at(100, 100); const b = box_(); at(110, 100); return [a, b, box_()];") == [None, None, None]


def test_after_a_resize_the_place_is_unknown_until_the_mouse_is_back_and_one_event_is_enough():
    assert run("at(0, 0); at(900, 0); place.resized(); const a = box_(); at(5, 5); return [a, box_()];") == [None, MIDDLE]


def test_another_zoom_starts_over():
    assert run("at(0, 0); at(900, 0); place.rescaled(); zoom = 1.2; at(5, 5); const a = box_(); at(405, 5); return [a, box_()];") == [None, MIDDLE]


def test_beside_a_file_or_with_a_place_that_cannot_be_the_box_stays_in_the_tab():
    assert run("at(0, 0); at(700, 0); return box_({ width: 937, height: 909 });") is None
    assert run("left = 473; at(0, 0); at(700, 0); return box_({ width: 894, height: 909 });") is None  # there would be room
    assert run("left = 900; at(0, 0); at(700, 0); return box_();") is None
