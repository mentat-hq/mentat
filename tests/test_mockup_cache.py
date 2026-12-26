"""fidelity.mjs --cache: a kept mockup is used only while it passes the gate and its approval is unchanged."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
# Stands in for real VS Code: paints every state in the colour the extension folder names, and logs what it drew.
DRIVER = """
import fs from "node:fs"; import path from "node:path"; import { execFileSync } from "node:child_process";
const a = process.argv.slice(2), opt = (n) => a[a.indexOf(n) + 1], out = opt("--out");
fs.mkdirSync(out, { recursive: true });
const look = JSON.parse(fs.readFileSync(path.join(opt("--ext"), "look.json"), "utf8"));
for (const f of a.filter((x) => x.endsWith(".json"))) for (const t of opt("--theme").split(",")) {
  const n = path.basename(f, ".json"), st = `${n}-${t}-shot`;
  fs.appendFileSync(process.env.DRAWN, st + "\\n");
  execFileSync("python3", [new URL("png.py", import.meta.url).pathname, path.join(out, st + ".panel.png"), look[n]]);
  fs.writeFileSync(path.join(out, st + ".regions.json"), JSON.stringify({ w: 40, h: 40, theme: {}, regions: [{ name: "#" + look[n].slice(1), x: 0, y: 0, w: 40, h: 40,
    fg: [255, 255, 255], bg: [0, 0, 0], own: false, border: [0, 0, 0, 0], bw: 0, size: 12, weight: 400, text: "", clip: false }] }));
}
"""
PNG = """
import struct, sys, zlib
chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
rows = (b"\\0" + bytes.fromhex(sys.argv[2][1:]) * 40) * 40
with open(sys.argv[1], "wb") as f:
    f.write(b"\\x89PNG\\r\\n\\x1a\\n" + chunk(b"IHDR", struct.pack(">2I5B", 40, 40, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
"""


def git(repo, *args):
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null"]
    return subprocess.run(["git", *who, *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


class Repo:
    def __init__(self, tmp: Path):
        self.dir, self.cache, self.log, self.real = tmp / "repo", tmp / "cache", tmp / "drawn", tmp / "real"
        self.tmp = tmp
        for d in ("scripts/mockups", "scripts/uicheck/recipes", "scripts/uicheck/real", "vscode-extension/media"):
            (self.dir / d).mkdir(parents=True)
        for f in ("fidelity.mjs", "views.mjs", "fidelity.py", "regions.mjs", "sidebyside.mjs"):
            shutil.copy(ROOT / "scripts/mockups" / f, self.dir / "scripts/mockups" / f)
        for f in ("pngdiff.py", "png.mjs"):
            shutil.copy(ROOT / "scripts/uicheck" / f, self.dir / "scripts/uicheck" / f)
        (self.dir / "scripts/mockups/catalog.json").write_text('{"exempt": {}}')
        (self.dir / "scripts/vscode-real-check.mjs").write_text(DRIVER)
        (self.dir / "scripts/png.py").write_text(PNG)
        for f in ("scripts/uicheck/fake_ollama.py", "scripts/ssh-test-hosts.sh"):
            (self.dir / f).write_text("")
        for n in ("a", "b"):
            (self.dir / f"scripts/uicheck/recipes/{n}.json").write_text(json.dumps({"name": n, "steps": [{"shot": "shot"}]}))
        git(self.tmp, "init", "-qb", "main", str(self.dir))
        self.look(a="#101010", b="#202020")
        self.approve({})

    def look(self, **colours):
        (self.dir / "vscode-extension/look.json").write_text(json.dumps(colours))
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-qm", "look")
        self.sha = git(self.dir, "rev-parse", "HEAD")

    def touch(self):
        """Same look, but no longer the approved commit's code: its mockups must be drawn."""
        with (self.dir / "vscode-extension/look.json").open("a") as f:
            f.write("\n")

    def approve(self, states):
        self.default = getattr(self, "default", self.sha)
        data = {"default": self.default, "states": {k: {"sha": v} for k, v in states.items()}}
        (self.dir / "scripts/mockups/approved.json").write_text(json.dumps(data))

    def run(self, vscode="1.2.3", image="1", spoil=None):
        """One CI run: draw the real pictures, then the mockups, then score. Returns the mockups drawn and the score's exit code."""
        env = {"PATH": os.environ["PATH"], "HOME": str(self.tmp), "DRAWN": str(self.log), "TMPDIR": str(self.tmp), "ImageVersion": image}

        def run(*a):
            return subprocess.run(["node", *map(str, a)], cwd=self.dir, env=env, check=False, capture_output=True, text=True)

        shutil.rmtree(self.real, ignore_errors=True)
        recipes = sorted((self.dir / "scripts/uicheck/recipes").glob("*.json"))
        assert run("scripts/vscode-real-check.mjs", *recipes, "--theme", "dark", "--ext", self.dir / "vscode-extension", "--out", self.real).returncode == 0
        (self.real / "report.json").write_text(json.dumps([{"recipe": n, "theme": "dark"} for n in ("a", "b")]))
        self.log.write_text("")
        fid = ("scripts/mockups/fidelity.mjs", "--real", self.real, "--cache", self.cache, "--vscode", vscode)
        got = run(*fid, "--out", self.tmp / "fid", "--draw-only")
        assert got.returncode == 0, got.stderr
        drawn = self.log.read_text().split()
        if spoil:
            (self.tmp / "fid/mockups" / spoil).unlink()
        return drawn, run(*fid, "--out", self.tmp / "score", "--mockups", self.tmp / "fid/mockups").returncode


@pytest.fixture
def repo(tmp_path):
    r = Repo(tmp_path)
    r.touch()
    return r


def test_second_run_draws_nothing(repo):
    assert repo.run() == (["a-dark-shot", "b-dark-shot"], 0)
    assert repo.run() == ([], 0)


def test_only_a_newly_approved_state_is_drawn(repo):
    repo.run()
    repo.look(a="#e0e0e0", b="#202020")
    repo.approve({"a/shot": repo.sha})
    repo.touch()
    assert repo.run() == (["a-dark-shot"], 0)


def test_a_changed_recipe_or_vs_code_is_drawn_again(repo):
    repo.run()
    (repo.dir / "scripts/uicheck/recipes/b.json").write_text(json.dumps({"name": "b", "steps": [{"wait": 1}, {"shot": "shot"}]}))
    assert repo.run() == (["b-dark-shot"], 0)
    assert repo.run("1.2.4") == (["a-dark-shot", "b-dark-shot"], 0)
    assert repo.run("unknown") == (["a-dark-shot", "b-dark-shot"], 0)


def test_an_outdated_picture_is_drawn_again(repo):
    repo.run()
    for f in repo.cache.glob("a-dark-shot.*.regions.json"):
        f.write_text(f.read_text().replace("#101010", "#gone"))
    assert repo.run() == (["a-dark-shot"], 0)


def test_a_failing_run_keeps_nothing_new(repo):
    repo.run()
    before = {f.name: f.read_bytes() for f in repo.cache.iterdir()}
    (repo.dir / "vscode-extension/look.json").write_text(json.dumps({"a": "#e0e0e0", "b": "#202020"}))  # not approved
    drawn, code = repo.run()
    assert (drawn, code) == (["a-dark-shot"], 1)
    assert {f.name: f.read_bytes() for f in repo.cache.iterdir()} == before


def test_another_runner_image_or_drawing_code_is_drawn_again(repo):
    both = ["a-dark-shot", "b-dark-shot"]
    repo.run()
    assert repo.run(image="2") == (both, 0)
    (repo.dir / "scripts/uicheck/fake_ollama.py").write_text("changed")
    assert repo.run(image="2") == (both, 0)


def test_a_real_render_is_never_kept_as_a_mockup(repo):
    (repo.dir / "vscode-extension/look.json").write_text(git(repo.dir, "show", "HEAD:vscode-extension/look.json"))
    assert repo.run() == ([], 0)  # the approved commit's own panel: the real render is the mockup
    repo.touch()
    assert repo.run() == (["a-dark-shot", "b-dark-shot"], 0)


def test_a_cache_that_cannot_be_kept_leaves_the_pass_alone(repo):
    repo.run()
    drawn, code = repo.run("1.2.4", spoil="a-dark-shot.png")
    assert (drawn, code) == (["a-dark-shot", "b-dark-shot"], 0)
    assert not repo.cache.exists()


def test_the_workflow_restores_and_saves_the_same_cache():
    text = (ROOT / ".github/workflows/real-vscode.yml").read_text()
    restore, save = (text.split(f"actions/cache/{k}@v4")[1].split("- name:")[0].split("- uses:")[0] for k in ("restore", "save"))
    for step in (restore, save):
        assert "continue-on-error: true" in step and "path: ~/.cache/mentat-mockups\n" in step
        assert "key: mockups-v2-${{ needs.changes.outputs.vscode }}-${{ github.run_id }}-${{ github.run_attempt }}" in step
    assert "restore-keys: mockups-v2-${{ needs.changes.outputs.vscode }}-\n" in restore
    assert "steps.fidelity.outcome == 'success' && github.event_name != 'merge_group'" in save
