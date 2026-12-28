"""Self-hosting benchmark tasks: real-sized mentat jobs on mentat's own repo.

Format and rules: docs/self-hosting-benchmark.md. In `check`, {checks} is bench/selfhost/checks of the
runner's repo. Every task also gets the regression check (full pytest minus test_vsix_in_sync, node --check).
`reference` is a known-good fix as (path, old, new) replacements, used by `run.py --selftest` to prove
that the check fails on the setup state and passes once fixed.
"""

from self_fix import FRESH, SELF_FIX

BASE = "157cbb6a777c1fd461914f9330aae40f03a8faf2"  # main, Dec 17 2026 (0.1.195)

RAIL = "vscode-extension/media/rail.css"

_DOTS_MAIN = """.rail-dots .turn-dot {
  width: 5px; height: 5px; padding: 0; border-radius: 50%;
  background-color: var(--vscode-foreground); opacity: 0.24;
}
.rail-dots .turn-dot:hover { opacity: 0.65; background-color: var(--vscode-foreground); }
.rail-dots .turn-dot.active, .rail-dots .turn-dot.active:hover {
  width: 6px; height: 6px; padding: 0; border-radius: 50%;
  background-color: var(--vscode-foreground); opacity: 0.92;
  box-shadow: 0 0 4px color-mix(in srgb, var(--vscode-foreground) 45%, transparent);
}"""

_DOTS_AMBER = """.rail-dots .turn-dot {
  width: 6px; height: 6px; padding: 0; border-radius: 50%;
  background-color: var(--m-sand); opacity: 0.45;
}
.rail-dots .turn-dot:hover { opacity: 0.75; background-color: var(--m-sand); }
.rail-dots .turn-dot.active, .rail-dots .turn-dot.active:hover {
  padding: 0; border-radius: 50%;
  background-color: var(--m-spice); opacity: 1;
  box-shadow: 0 0 4px color-mix(in srgb, var(--m-spice) 55%, transparent);
}"""

# What the dots looked like mid-way through the real fix on Dec 17: amber, but oblong.
_DOTS_OBLONG = """.rail-dots .turn-dot {
  width: 10px; height: 7px; padding: 0; border-radius: 3px;
  background-color: var(--m-sand); opacity: 0.45;
}
.rail-dots .turn-dot:hover { opacity: 0.65; background-color: var(--m-sand); }
.rail-dots .turn-dot.active, .rail-dots .turn-dot.active:hover {
  width: 7px; height: 7px; padding: 0; border-radius: 50%;
  background-color: var(--m-spice); opacity: 1;
  filter: drop-shadow(0 0 3px color-mix(in srgb, var(--m-spice) 65%, transparent));
}"""

_DOTS_SAME_BOX = """.rail-dots .turn-dot.active, .rail-dots .turn-dot.active:hover {
  padding: 0; border-radius: 50%; transform: scale(1.2);
  background-color: var(--vscode-foreground); opacity: 0.92;
  box-shadow: 0 0 4px color-mix(in srgb, var(--vscode-foreground) 45%, transparent);
}"""

_HIDDEN_REVIEWER = '''from mentat import reviewer


def test_family_is_the_name_before_the_tag():
    assert reviewer.family("gemma4:12b") == "gemma"
    assert reviewer.family("qwen3.5:9b") == "qwen"
    assert reviewer.family("hf.co/org/gemma4:12b") == "gemma"


def test_never_same_family():
    assert reviewer.pick("gemma4:12b", ["gemma4:12b", "gemma3:4b", "qwen3.5:9b"]) == "qwen3.5:9b"
    assert reviewer.pick("gemma4:12b", ["gemma4:12b", "gemma3:4b"]) is None


def test_star_and_dash_bullets():
    assert reviewer.parse("PROBLEMS:\\n* missing test\\n* wrong name") == (False, ["missing test", "wrong name"])
    assert reviewer.parse("PROBLEMS:\\n- a\\n* b") == (False, ["a", "b"])
    assert reviewer.parse("PASS") == (True, [])
'''

_HIDDEN_PLAN = '''from mentat import plan


def test_numbered_steps():
    assert plan._split("1. read\\n2) edit\\n3) test") == ["read", "edit", "test"]
    assert plan._split(["1) one", "2. two"]) == ["one", "two"]


def test_bullets_still_work():
    assert plan._split("- a\\n* b\\n\\u2022 c") == ["a", "b", "c"]
'''

_HIDDEN_PLAN_CHECKBOX = '''from mentat import plan


def test_checkboxes_are_stripped():
    assert plan._split("- [ ] read file\\n- [x] edit it\\n- [X] run tests") == ["read file", "edit it", "run tests"]
    assert plan._split(["[ ] one", "[x] two"]) == ["one", "two"]


def test_plain_items_unchanged():
    assert plan._split("1. read\\n- edit\\nnone") == ["read", "edit"]
    assert plan._split("use [x] as a variable name") == ["use [x] as a variable name"]
'''

_HIDDEN_ENV = '''from pathlib import Path

from mentat.access import is_env_file


def test_env_variants_are_secret():
    for n in (".env", ".envrc", ".env.local", ".env.production", ".env.development.local"):
        assert is_env_file(Path(n)), n


def test_templates_and_others_are_not():
    for n in (".env.example", ".env.sample", ".env.template", "env.py", "README.md", ".environment"):
        assert not is_env_file(Path(n)), n
'''

_HIDDEN_MD = '''from mentat import outline


def test_md_headings_skip_code_fences():
    text = "# Title\\n\\n```bash\\n# not a heading\\necho hi\\n```\\n\\n## Real\\ntext\\n"
    syms, _ = outline.symbols("README.md", text)
    names = [s.name for s in syms]
    assert names == ["Title", "Real"], names
'''

_HIDDEN_CHECKS = '''from pathlib import Path

from mentat import checks


def test_shell_scripts_get_bash_n(tmp_path: Path):
    (tmp_path / "deploy.sh").write_text("echo hi\\n")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "my run.sh").write_text("echo hi\\n")
    got = checks.detect(tmp_path, ["deploy.sh", "sub/my run.sh", "gone.sh"])
    assert ("bash -n deploy.sh", "bash -n deploy.sh") in got
    assert ("bash -n my run.sh", "bash -n 'sub/my run.sh'") in got
    assert not any("gone.sh" in c for _, c in got)


def test_no_shell_no_bash(tmp_path: Path):
    (tmp_path / "a.txt").write_text("x")
    assert checks.detect(tmp_path, ["a.txt"]) == []
'''

_HIDDEN_SSH = '''from mentat import ssh


def test_dashed_and_dotted_hosts():
    assert ssh.extract_ssh_user_host("ssh pi@my-nas uptime") == ("pi", "my-nas")
    assert ssh.extract_ssh_user_host("ssh -p 22 ann@build-01.lan ls") == ("ann", "build-01.lan")
    assert ssh.extract_ssh_user_host("echo a@b") is None
'''

TASKS = [
    # ------------------------------------------------------------------ UI: the real dots fixes of Dec 17
    {
        "id": "dots-amber", "kind": "ui", "scope": [RAIL],
        "prompt": "The dots turn rail is grey. Make it match the other rail styles: inactive dots in mentat's sand "
                  "color and the active dot in the amber spice color (the --m-sand and --m-spice variables). "
                  "Don't change the other rail styles.",
        "check": ["python3 {checks}/rail_css.py amber"],
        "reference": [(RAIL, _DOTS_MAIN, _DOTS_AMBER)],
    },
    {
        "id": "dots-circles", "kind": "ui", "scope": [RAIL],
        "setup": [(RAIL, _DOTS_MAIN, _DOTS_OBLONG)],
        "prompt": "In the dots rail style the inactive dots look oblong, like little pills, instead of round. Make "
                  "every dot (inactive and active) a perfect circle, and keep the amber colors.",
        "check": ["python3 {checks}/rail_css.py circles"],
        "reference": [(RAIL, "width: 10px; height: 7px; padding: 0; border-radius: 3px;",
                       "width: 7px; height: 7px; padding: 0; border-radius: 50%;")],
    },
    {
        "id": "dots-no-shift", "kind": "ui", "scope": [RAIL],
        "prompt": "In the dots rail style, the highlighted (active) dot shifts a little to the left compared to the "
                  "other dots, because it's a different size. Keep its centre exactly in line with the others. If "
                  "it should still look bigger, do that without changing its box size.",
        "check": ["python3 {checks}/rail_css.py no-shift"],
        "reference": [(RAIL, ".rail-dots .turn-dot.active, " + _DOTS_MAIN.split(".rail-dots .turn-dot.active, ")[1],
                       _DOTS_SAME_BOX)],
    },
    {
        "id": "sandworm-width", "kind": "ui", "scope": ["vscode-extension/media/rail.js"],
        "setup": [("vscode-extension/media/rail.js", '(3 + t * 5).toFixed(1)', '(3 + t * 1).toFixed(1)')],
        "prompt": "In the sandworm rail style the segments should grow from 3px wide (oldest turn) to 8px wide "
                  "(newest turn), but they barely grow at all. Fix it.",
        "check": ["node {checks}/rail_worm.mjs"],
        "reference": [("vscode-extension/media/rail.js", '(3 + t * 1).toFixed(1)', '(3 + t * 5).toFixed(1)')],
    },
    # ------------------------------------------------------------------ labels and setting text
    {
        "id": "retry-tooltip", "kind": "label", "scope": ["vscode-extension/media/panel.html"],
        "prompt": "The tooltip on the stall bar's Retry step button is a wall of text. Change it to exactly "
                  "\"Retry request\".",
        "check": ["grep -q 'id=\"stallRetry\" title=\"Retry request\"' vscode-extension/media/panel.html",
                  "! grep -rq 'Cancel this model request and send it again' vscode-extension/media vscode-extension/extension.js"],
        "reference": [("vscode-extension/media/panel.html", 'title="Cancel this model request and send it again"',
                       'title="Retry request"')],
    },
    {
        "id": "reviewer-desc", "kind": "label", "scope": ["vscode-extension/package.json"],
        "prompt": "Setting descriptions must be 2 words max. The mentat.reviewer setting breaks that rule. Shorten "
                  "its description to 2 words or fewer; keep it as markdownDescription.",
        "check": ["python3 -c \"import json,sys; p=json.load(open('vscode-extension/package.json'));"
                  "props={k:v for c in ([p['contributes']['configuration']] if isinstance(p['contributes']['configuration'],dict) else p['contributes']['configuration']) for k,v in c['properties'].items()};"
                  "d=props['mentat.reviewer'].get('markdownDescription','');"
                  "print(repr(d)); sys.exit(0 if d and len(d.split())<=2 and 'description' not in props['mentat.reviewer'] else 1)\""],
        "reference": [("vscode-extension/package.json", '"Second model reviews. `auto`, `off`, or a name."',
                       '"Second reviewer."')],
    },
    # ------------------------------------------------------------------ Python bugs (planted back in)
    {
        "id": "reviewer-family", "kind": "bug", "scope": ["src/mentat/reviewer.py"],
        "setup": [("src/mentat/reviewer.py", 'base = model.split("/")[-1].split(":")[0].lower()',
                   'base = model.split("/")[-1].split(":")[-1].lower()')],
        "prompt": "The cross-family reviewer is broken: for gemma4:12b it sometimes picks another gemma model, or "
                  "nothing at all, even when qwen3.5:9b is installed. It must always pick a model from a different "
                  "family. Find and fix the bug.",
        "hidden": {"tests/test_bench_reviewer_family.py": _HIDDEN_REVIEWER.split("\n\n\ndef test_star")[0] + "\n"},
        "check": ["uv run --group dev pytest -q tests/test_bench_reviewer_family.py"],
        "reference": [("src/mentat/reviewer.py", 'base = model.split("/")[-1].split(":")[-1].lower()',
                       'base = model.split("/")[-1].split(":")[0].lower()')],
    },
    {
        "id": "reviewer-star-bullets", "kind": "bug", "scope": ["src/mentat/reviewer.py"],
        "setup": [("src/mentat/reviewer.py", 'if ln.strip().startswith(("-", "*"))]', 'if ln.strip().startswith("-")]')],
        "prompt": "When the reviewer model lists problems as `* item` bullets, mentat drops them and the worker gets "
                  "an empty problem list. Only `- item` bullets work. Make both work.",
        "hidden": {"tests/test_bench_reviewer_parse.py": "from mentat import reviewer\n\n\ndef test_star"
                   + _HIDDEN_REVIEWER.split("\n\n\ndef test_star")[1]},
        "check": ["uv run --group dev pytest -q tests/test_bench_reviewer_parse.py"],
        "reference": [("src/mentat/reviewer.py", 'if ln.strip().startswith("-")]', 'if ln.strip().startswith(("-", "*"))]')],
    },
    {
        "id": "plan-numbered", "kind": "bug", "scope": ["src/mentat/plan.py"],
        "setup": [("src/mentat/plan.py", r'(?:[-*•]|\d+[.)])\s*', r'(?:[-*•]|\d+\.)\s*')],
        "prompt": "When the model submits a plan with steps numbered like `1) read` and `2) edit`, the `1)` prefix "
                  "stays in the step text. `1.` works. Fix submit_plan's parsing so both styles are stripped.",
        "hidden": {"tests/test_bench_plan_numbered.py": _HIDDEN_PLAN},
        "check": ["uv run --group dev pytest -q tests/test_bench_plan_numbered.py"],
        "reference": [("src/mentat/plan.py", r'(?:[-*•]|\d+\.)\s*', r'(?:[-*•]|\d+[.)])\s*')],
    },
    {
        "id": "env-local", "kind": "bug", "scope": ["src/mentat/access.py"],
        "setup": [("src/mentat/access.py", 'return n.startswith(".env.") and not n.endswith(_ENV_SAFE_SUFFIXES)',
                   'return n in (".env.local",) and not n.endswith(_ENV_SAFE_SUFFIXES)')],
        "prompt": "Security bug: .env.production and .env.development.local aren't treated as secret env files, so "
                  "their values aren't masked. Every .env.* file should be secret except templates like "
                  ".env.example, .env.sample and .env.template.",
        "hidden": {"tests/test_bench_env.py": _HIDDEN_ENV},
        "check": ["uv run --group dev pytest -q tests/test_bench_env.py"],
        "reference": [("src/mentat/access.py", 'return n in (".env.local",) and not n.endswith(_ENV_SAFE_SUFFIXES)',
                       'return n.startswith(".env.") and not n.endswith(_ENV_SAFE_SUFFIXES)')],
    },
    {
        "id": "md-fence", "kind": "bug", "scope": ["src/mentat/outline.py"],
        "setup": [("src/mentat/outline.py", '        if ln.startswith("```"):\n            fence = not fence\n',
                   '        if ln.startswith("```") and not fence:\n            fence = False\n')],
        "prompt": "outline() on a markdown file lists `# comment` lines inside ``` code blocks as headings, e.g. a "
                  "bash snippet's comments show up in the outline. Fix it so code fences are skipped.",
        "hidden": {"tests/test_bench_md.py": _HIDDEN_MD},
        "check": ["uv run --group dev pytest -q tests/test_bench_md.py"],
        "reference": [("src/mentat/outline.py", '        if ln.startswith("```") and not fence:\n            fence = False\n',
                       '        if ln.startswith("```"):\n            fence = not fence\n')],
    },
    {
        "id": "ssh-dash-host", "kind": "bug", "scope": ["src/mentat/ssh.py"],
        "setup": [("src/mentat/ssh.py", r'@([A-Za-z0-9._-]+)")', r'@([A-Za-z0-9.]+)")')],
        "prompt": "Remembered SSH users break for host names with a dash: after `ssh pi@my-nas uptime`, mentat "
                  "remembers the host as `my`. Fix the parsing so dashed host names work.",
        "hidden": {"tests/test_bench_ssh.py": _HIDDEN_SSH},
        "check": ["uv run --group dev pytest -q tests/test_bench_ssh.py"],
        "reference": [("src/mentat/ssh.py", r'@([A-Za-z0-9.]+)")', r'@([A-Za-z0-9._-]+)")')],
    },
    # ------------------------------------------------------------------ small features
    {
        "id": "plan-checkbox", "kind": "feature", "scope": ["src/mentat/plan.py"],
        "prompt": "Models often write plan steps as markdown checkboxes: `- [ ] read file`, `- [x] edit it`. "
                  "Make plan parsing (_split in plan.py) strip the checkbox too, so the step is just `read file`. "
                  "_split also gets a list of items, and a step may have no dash (`[ ] read file`, `[x] edit it`): "
                  "strip the checkbox there too. Don't touch brackets in the middle of a step.",
        "hidden": {"tests/test_bench_plan_checkbox.py": _HIDDEN_PLAN_CHECKBOX},
        "check": ["uv run --group dev pytest -q tests/test_bench_plan_checkbox.py"],
        "reference": [("src/mentat/plan.py", 'it = re.sub(r"^\\s*(?:[-*•]|\\d+[.)])\\s*", "", it).strip().strip("`\'\\"")',
                       'it = re.sub(r"^\\s*(?:[-*•]|\\d+[.)])\\s*", "", it).strip()\n'
                       '        it = re.sub(r"^\\[[ xX]\\]\\s*", "", it).strip().strip("`\'\\"")')],
    },
    {
        "id": "checks-bash", "kind": "feature", "scope": ["src/mentat/checks.py"],
        "prompt": "Automatic checks after edits cover Python and JS but not shell scripts. When changed files include "
                  "existing .sh files, add a syntax check for each: label `bash -n <file name>` and command "
                  "`bash -n <path relative to root, shell-quoted>`, the same way node --check is done for JS.",
        "hidden": {"tests/test_bench_checks_bash.py": _HIDDEN_CHECKS},
        "check": ["uv run --group dev pytest -q tests/test_bench_checks_bash.py"],
        "reference": [("src/mentat/checks.py", "    checks: list[tuple[str, str]] = []\n",
                       "    checks: list[tuple[str, str]] = []\n"
                       "    for f in [c for c in existing if c.endswith('.sh')][:10]:\n"
                       "        checks.append((f\"bash -n {Path(f).name}\", f\"bash -n {shlex.quote(f)}\"))\n")],
    },
    # ------------------------------------------------------------------ write a test (mutation-checked)
    {
        "id": "test-env-file", "kind": "test", "scope": ["tests/test_access.py"],
        "prompt": "access.is_env_file has no direct tests. Add tests to tests/test_access.py that pin its behaviour: "
                  ".env, .envrc, .env.local and .env.production are secret; .env.example, .env.sample and normal "
                  "files like env.py are not. Don't change access.py.",
        "check": ["uv run --group dev pytest -q tests/test_access.py",
                  "python3 {checks}/mutant.py src/mentat/access.py 'return n.startswith(\".env.\") and not n.endswith(_ENV_SAFE_SUFFIXES)' "
                  "'return n.startswith(\".env.\")' -- uv run --group dev pytest -q tests/test_access.py",
                  "python3 {checks}/mutant.py src/mentat/access.py 'if n == \".envrc\" or n == \".env\":' "
                  "'if n == \".env\":' -- uv run --group dev pytest -q tests/test_access.py",
                  "git diff --quiet {setup_rev} -- src/mentat/access.py"],
        "reference": [("tests/test_access.py", "from pathlib import Path\n",
                       "from pathlib import Path\n\nfrom mentat.access import is_env_file as _ief\n\n\n"
                       "def test_is_env_file_bench_ref():\n"
                       "    assert all(_ief(Path(n)) for n in ('.env', '.envrc', '.env.local', '.env.production'))\n"
                       "    assert not any(_ief(Path(n)) for n in ('.env.example', '.env.sample', 'env.py'))\n")],
    },
]


# ------------------------------------------------------------------ extra tasks (not in the 15-task suite)
# Run them with --only or --smoke. They use their own base commit.

_HIDDEN_ALWAYS = 'from pathlib import Path\n\nfrom mentat import access as access_mod\nfrom mentat import agent\n\n\ndef _ui(tmp_path: Path) -> agent.TerminalUI:\n    ui = agent.TerminalUI(allow=agent.default_allow(), color=False)\n    ui.access = access_mod.Access(tmp_path / "proj", home=tmp_path / "home")\n    (tmp_path / "proj").mkdir(exist_ok=True)\n    return ui\n\n\ndef test_always_on_a_pipe_covers_the_next_pipe(tmp_path: Path):\n    ui = _ui(tmp_path)\n    opts = agent.remember_options(ui, \'ps aux | grep -E "eval|tasks"\')\n    agent.remember(ui, "project", opts["project"])\n    fresh = _ui(tmp_path)\n    assert agent.remembered(fresh, "ps aux | grep bench | grep -v grep")\n    assert agent.remembered(fresh, "ps -ef")\n    assert not agent.remembered(fresh, "ps aux | xargs kill")\n    assert not agent.remembered(fresh, "ps aux > procs.txt")\n\n\ndef test_always_on_an_and_chain(tmp_path: Path):\n    ui = _ui(tmp_path)\n    opts = agent.remember_options(ui, "git fetch origin && git checkout -b topic origin/main")\n    agent.remember(ui, "project", opts["project"])\n    assert agent.remembered(ui, "git fetch origin main && git checkout -b other origin/main")\n    assert not agent.remembered(ui, "git fetch && git push origin main")\n\n\ndef test_allowlisted_chain_needs_no_rule(tmp_path: Path):\n    ui = _ui(tmp_path)\n    assert agent.remembered(ui, "git status && git log --oneline -5")\n    assert not agent.remembered(ui, "git status && git push")\n\n\ndef test_chain_that_writes_a_file_stays_exact(tmp_path: Path):\n    ui = _ui(tmp_path)\n    cmd = "git log -p x | grep y > out.txt"\n    agent.remember(ui, "project", agent.remember_options(ui, cmd)["project"])\n    assert agent.remembered(ui, cmd)\n    assert not agent.remembered(ui, "git log -p z | grep y > other.txt")\n'

EXTRA_TASKS = [
    {
        # Replay of the Dec 17 evening dogfood task (issues 159-161): mentat flailed for 22 min on it. The real
        # fix is PR 162 (357b162); base is its parent. Proven: hidden test fails on base, passes on 357b162.
        "id": "always-allow", "kind": "bug", "scope": ["src/mentat/agent.py"],
        "base": "eaee84a57175e638c02929ac560d44418b5754d5",
        "prompt": "When I click Always on a command approval card, mentat still asks again the next time for "
                  "commands like `ps aux | grep x` or `git status && git log --oneline -5`. Make Always work for "
                  "piped and && commands: remembering one should cover later runs of the same commands with "
                  "different arguments (after Always on `ps aux | grep x`, `ps -ef` and `ps aux | grep y` run "
                  "without asking), and a chain whose parts are all already allowed shouldn't ask at all. Keep "
                  "it safe: a chain with a part that isn't covered (`| xargs kill`, `&& git push`) must still ask, "
                  "and a chain that writes a file with `>` is only remembered as its exact text.",
        "hidden": {"tests/test_bench_always.py": _HIDDEN_ALWAYS},
        "check": ["uv run --group dev pytest -q tests/test_bench_always.py"],
        "reference_commit": "357b162ef27caa5b1115fa7c2d88e67d0c13ea65",
    },
]

# ------------------------------------------------------------------ tasks made from merged PRs (from_prs.py)
# Only entries whose prompt a person or agent has reviewed ("reviewed": true) run. Use --prs or --only prNNN.
_PR_FILE = __import__("pathlib").Path(__file__).with_name("pr_tasks.json")
PR_TASKS = [t for t in __import__("json").loads(_PR_FILE.read_text()) if t.get("reviewed")] if _PR_FILE.is_file() else []
for _t in PR_TASKS:  # the PR's test files as merged, read from git when needed
    _t["hidden"] = {p: (lambda p=p, c=_t["reference_commit"]: __import__("subprocess").run(
        ["git", "show", f"{c}:{p}"], cwd=_PR_FILE.parent, capture_output=True, text=True, check=True).stdout)
        for p in _t["hidden_tests"]}

ALL_TASKS = TASKS + EXTRA_TASKS + PR_TASKS + SELF_FIX + FRESH  # the self-fix check: by id only

# Quick old-vs-new set for harness changes: the tasks mentat failed in the Dec 17 runs plus the replay.
SMOKE = ["reviewer-family", "env-local", "checks-bash", "always-allow"]

# 10 non-heldout "hinge" tasks (15%-75% pass rate) for DOE screening without ceiling saturation.
HINGE = [
    "dots-no-shift", "md-fence", "reviewer-family", "checks-bash", "plan-checkbox",
    "always-allow", "pr146", "pr150", "pr109", "pr49",
]

