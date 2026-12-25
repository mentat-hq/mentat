"""Does the real thing, `mentat --dir etl --dir frontend`, make a change over both projects as well as the hand-made folder did?

    as in workspace-folders.py, with 'inputs[run]=ws-links' and 'inputs[plan]=bench/ladder/workspace-links.py'

It follows workspace-code.py (6 of 6 right on Dec 25 2026 in a hand-made folder with joined rules) with its asks, checks and projects. Now each
project has its own AGENTS.md and mentat makes the folder of links itself.

Rule, written before the first run: the two asks that need both projects, 3 tries each, 12 minutes at most, then the page's ask, 3 tries.
Keep with 4 of 6 right, at least 1 of each ask, and 2 of 3 for the page. A miss of the page's ask is asked once with frontend alone too, and is
the model's when that misses as well. Else `--dir` twice is not merged until the cause is fixed. It stops as soon as that is settled.
Not tested: a worktree per project (edits go to a branch in the checkout), undo, VS Code, more than two projects.
"""
import runpy

CODE = runpy.run_path("bench/ladder/workspace-code.py")
C, G = CODE["run"].__globals__, CODE["G"]
MODEL = "qwen3.8:27b-q3"
ARMS = {"links": {}, "alone": {}}
HOURS = 1.5   # 6 to 9 runs of 1 to 2 minutes each, so that a cap of $0.50 pays for the card
real = CODE["lay_out"]


def lay_out(arm, top):
    root, repos = real("ws" if arm == "links" else arm, top)
    if arm == "links":
        (root / "AGENTS.md").unlink()
        G["MORE"]["links"] = ["--dir", str(repos[1])]
        return repos[0], repos
    return root, repos


def step(rows):
    out = CODE["step"]([{**r, "arm": "ws" if r["arm"] == "links" else r["arm"]} for r in rows])
    if isinstance(out, tuple):
        if out[0] == "pick":   # the both-projects asks failed: that is the end here
            return "Not merged yet: the two asks failed. " + str([(r["task"], r["seed"], r["pass"], r.get("why")) for r in rows])
        return ("links" if out[0] == "ws" else out[0], *out[1:])
    return out.replace("Build the workspace (pick not run)", "Keep: --dir twice").replace("ws ", "links ")


def check():
    CODE["check"]()


def run(arm, task, seed, env, folder):
    C["lay_out"] = lay_out
    return CODE["run"](arm, task, seed, env, folder)
