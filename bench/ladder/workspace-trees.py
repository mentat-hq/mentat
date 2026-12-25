"""With a worktree per project, does `mentat --dir etl --dir frontend` make a change over both projects as well as it did in the checkouts?

    as in workspace-folders.py, with 'inputs[run]=ws-trees' and 'inputs[plan]=bench/ladder/workspace-trees.py'

It repeats workspace-links.py (6 of 6 right on Dec 25 2026, 46 to 124 s each, edits on a branch in the checkouts) with its asks and checks.
New: a run also counts as wrong when a file or the branch of a checkout changed, as each project's worktree has to take the work.

Rule, written before the first run: the two asks that need both projects, 3 tries each, 12 minutes at most, then the page's ask, 3 tries.
Keep with 4 of 6 right, at least 1 of each ask, and 2 of 3 for the page. A miss of the page's ask is asked once with frontend alone too, and is
the model's when that misses as well. Else the pull request is not merged until the cause is fixed. One changed checkout stops it at once.
Not tested: undo (tests/test_conductor_projects.py), a second message in the chat, VS Code, more than two projects.
"""
import runpy

CODE = runpy.run_path("bench/ladder/workspace-code.py")
C, G = CODE["run"].__globals__, CODE["G"]
MODEL = "qwen3.8:27b-q3"
ARMS = {"trees": {}, "alone": {}}
HOURS = 1.5
real = CODE["lay_out"]
base_strayed = CODE["strayed"]


def lay_out(arm, top):
    root, repos = real("ws" if arm == "trees" else arm, top)
    if arm == "trees":
        (root / "AGENTS.md").unlink()
        G["MORE"]["trees"] = ["--dir", str(repos[1])]
        return repos[0], repos
    return root, repos


def touched(repos):
    """Checkouts that the work changed: it belongs in the worktrees."""
    return [f"checkout {r.name}: {x.strip()}" for r in repos
            for x in C["sh"]("git status --porcelain -uall; git diff --name-only start; git branch --show-current | grep -vx main || true", r).splitlines()
            if ".mentat" not in x]


def strayed(root, repos, task):
    bad, rest = base_strayed(root, repos, task)
    return bad + touched(repos), rest


def step(rows):
    if bad := [x for r in rows for x in r.get("strayed") or [] if x.startswith("checkout")]:
        return f"Not merged yet: a checkout changed. {bad}"
    out = CODE["step"]([{**r, "arm": "ws" if r["arm"] == "trees" else r["arm"]} for r in rows])
    if isinstance(out, tuple):
        if out[0] == "pick":   # the both-projects asks failed: that is the end here
            return "Not merged yet: the two asks failed. " + str([(r["task"], r["seed"], r["pass"], r.get("why")) for r in rows])
        return ("trees" if out[0] == "ws" else out[0], *out[1:])
    return out.replace("Build the workspace (pick not run)", "Keep: a worktree per project").replace("ws ", "trees ")


def check():
    CODE["check"]()


def run(arm, task, seed, env, folder):
    C["lay_out"], C["strayed"] = lay_out, strayed
    return CODE["run"](arm, task, seed, env, folder)
