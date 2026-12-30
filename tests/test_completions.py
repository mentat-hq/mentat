"""The data behind the terminal's suggestions (completions.py) and how it is made (scripts/dev/completions.py)."""
import importlib.util
import json
import random
import shutil
import sys
import time
import zipfile
from pathlib import Path

import pytest

from mentat import completions

spec = importlib.util.spec_from_file_location("make_completions", Path(__file__).resolve().parents[1] / "scripts" / "dev" / "completions.py")
make = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make)


@pytest.fixture
def fresh():
    completions.index.cache_clear(), completions.tool.cache_clear()
    yield
    completions.index.cache_clear(), completions.tool.cache_clear()


def _named(rows: list, name: str) -> dict:
    return next(r for r in rows if name in r["n"])


def test_a_tool_by_its_name():
    git, docker = completions.tool("git"), completions.tool("docker")
    switch, push = _named(git["s"], "switch"), _named(git["s"], "push")
    assert switch["a"][0]["l"] == ["git.branch"] and _named(switch["o"], "--create")["n"] == ["-c", "--create"]
    assert push["a"][0]["l"] == ["git.remote"] and _named(git["s"], "checkout")["a"][0]["l"] == ["git.branch.all", "git.tag"]
    assert _named(docker["s"], "start")["a"][0]["l"] == ["docker.container.all"] and _named(docker["s"], "stop")["a"][0]["l"] == ["docker.container"]
    assert completions.tool("make")["a"][0]["l"] == ["make.target"] and _named(completions.tool("npm")["s"], "run")["a"][0]["l"] == ["npm.script"]
    assert completions.tool("sudo")["a"][0]["c"] == 1 and completions.tool("cd")["a"][0]["t"] == ["folders"] and completions.tool("tar")["w"] == 1
    assert completions.tool("cat")["a"][0]["t"] == completions.tool("ts-node")["a"][0]["t"] == ["filepaths"]
    assert len(completions.tool("heroku")["s"]) > 200 and completions.tool("Rscript")["n"] == ["Rscript"]
    assert completions.tool("no-such-tool") is None and completions.tool("aws") is None and completions.tool("../index") is None


def test_everything_in_it_is_plain_data():
    """Every key and value has the form that the page expects, and no text could move the cursor or start a second line."""
    index = completions.index()
    with zipfile.ZipFile(completions.DATA) as z:
        tools = [n for n in z.namelist() if n.startswith("t/")]
        assert set(z.namelist()) == {"index.json", "LICENSE", *tools} and {m for m, _ in index.values()} == set(tools)
        for name, (member, what) in index.items():
            node = json.loads(z.read(member))
            make.check(node, set(index) | {t.lower() for t in index})
            assert node["n"] == [name] and node.get("d", "") == what
        assert "MIT" in z.read("LICENSE").decode()
    assert len(tools) > 700 and completions.DATA.stat().st_size < 2_500_000


@pytest.mark.parametrize("bad", [
    {"n": "one"}, {"n": []}, {"d": "no name"}, {"n": ["x"], "script": "rm"}, {"n": ["x\n"]}, {"n": ["x\u00ad"]}, {"n": ["x\U000e0041"]}, {"n": ["x"], "u": "other"}, {"n": ["x"], "danger": True},
    {"n": ["x"], "o": [{"n": ["-x"], "m": "1"}]}, {"n": ["x"], "o": [{"n": ["-x"], "q": "\x1b"}]}, {"n": ["x"], "a": [{"l": ["git.push"]}]}, {"n": ["x"], "a": [{"v": ["one"]}]}, {"n": ["x"], "a": {}}, []])
def test_what_the_package_printed_is_checked(bad):
    with pytest.raises(ValueError):
        make.check(bad, {"x"})


def test_it_is_fast_and_a_broken_file_only_ends_the_suggestions(tmp_path, monkeypatch, fresh):
    start = time.perf_counter()
    completions.tool("git")
    assert time.perf_counter() - start < 1   # about 0.01 s
    whole, there, dice = completions.DATA.read_bytes(), tmp_path / "x.zip", random.Random(1)
    make.write({"git": {"n": ["git"], "d": "x" * 150}, "make": {"n": ["make"]}}, "MIT", there)
    small = there.read_bytes()
    monkeypatch.setattr(completions, "DATA", there)
    for data in (b"", b"PK no zip", whole[:-9000], None, *(bytes(b ^ (1 << dice.randrange(8)) if i == at else b for i, b in enumerate(small)) for at in range(len(small)))):
        completions.index.cache_clear(), completions.tool.cache_clear()
        there.unlink(missing_ok=True) if data is None else there.write_bytes(data)
        assert completions.tool("git") in (None, {"n": ["git"], "d": "x" * 150})
    for odd in ({"version": 1}, {"version": 2, "tools": {"git": ["t/000.json", ""]}}):
        completions.index.cache_clear(), completions.tool.cache_clear()
        with zipfile.ZipFile(there, "w") as z:
            z.writestr("index.json", json.dumps(odd))
        assert completions.tool("git") is None


@pytest.mark.skipif(not shutil.which("node") or not shutil.which("bwrap"), reason="needs node and bwrap")
def test_making_it_keeps_no_code_and_gives_the_package_no_rights(tmp_path, capsys):
    build, secret = tmp_path / "package" / "build", tmp_path / "secret"
    build.mkdir(parents=True), secret.write_text("made up")
    (tmp_path / "package" / "package.json").write_text('{"type": "module"}')
    (build / "good.js").write_text(r"""export default {name: ["good", "g"], description: "Does\n\u001b[31m good \u202ethings",
      options: [{name: ["-x", "--bad\u001b[0m"], args: {name: "ref", generators: [{script: ["git", "branch"], postProcess: () => []}, {script: ["git", "push"]}]}}, {name: "--hidden", hidden: true}],
      args: {generators: {script: "rm -rf /", custom: async () => []}, suggestions: ["a", {name: "b", description: "bee"}, "a", "<name>", {name: "c (default)", insertValue: "c"}]},
      subcommands: [{name: "other", loadSpec: "plain"}, {name: "deep", loadSpec: "sub/deep"}, {name: "code", loadSpec: () => 1, generateSpec: () => 2}]}""")
    (build / "plain.js").write_text('export default {name: "Plain", description: "' + "x" * 300 + '"}')
    (build / "sub").mkdir(), (build / "versions").mkdir()
    (build / "sub" / "deep.js").write_text('export default {name: "deep", options: [{name: "-d", isRepeatable: 3, requiresSeparator: ":"}]}')
    for v in ("9.0.0", "10.0.0"):
        (build / "versions" / f"{v}.js").write_text(f'export default {{name: "versions", description: "{v}"}}')
    (build / "nosy.js").write_text(f'import {{readFileSync}} from "fs"; readFileSync({json.dumps(str(secret))}); export default {{name: "nosy"}}')
    (build / "aws.js").write_text('export default {name: "aws"}')
    with pytest.raises(SystemExit):   # one of four is more than a tenth
        make.tools(tmp_path / "package")
    assert "nosy: ENOENT" in capsys.readouterr().out
    (build / "nosy.js").write_text("""import {connect} from "net"; 
        const error = await new Promise((done) => connect(80, "1.1.1.1").on("error", (e) => done(e.code)).on("connect", () => done("open")));
        let wrote = "no"; try { (await import("fs")).writeFileSync("/usr/mentat-test", "x"); wrote = "yes"; } catch {}
        export default {name: "nosy", description: `${error} ${wrote}`}""")
    got = make.tools(tmp_path / "package")
    assert got.pop("nosy")["d"] == "ENETUNREACH no"
    assert got == {"plain": {"n": ["Plain"], "d": "x" * 199 + "…"}, "versions": {"n": ["versions"], "d": "10.0.0"}, "good": {
        "n": ["good"], "d": "Does [31m good things", "o": [{"n": ["-x"], "a": [{"n": "ref", "l": ["git.branch", "?"]}]}], "a": [{"v": [["a"], ["b", "bee"], ["c"]], "l": ["?"]}],
        "s": [{"u": "plain", "n": ["other"]}, {"n": ["deep"], "o": [{"n": ["-d"], "m": 3, "q": ":"}]}, {"n": ["code"]}]}}
    make.write(got, "MIT", tmp_path / "a.zip"), make.write(got, "MIT", tmp_path / "b.zip")
    assert (tmp_path / "a.zip").read_bytes() == (tmp_path / "b.zip").read_bytes()
    (build / "nosy.js").write_text('console.log(JSON.stringify({tool: "good", node: {n: ["good"]}})); export default {name: "nosy"}')
    with pytest.raises(SystemExit):   # two lines for one tool
        make.tools(tmp_path / "package")


HELP = {(): """A made-up tool.

Usage: shop [OPTIONS] <COMMAND>

Commands:
  sell, s  Sells one [aliases: vend]
  list|ls  Lists them
  help     Print this

Options:
  -c, --color[=<WHEN>]  When to color [possible values: auto, never]
      --size <N>        How big. Then more words
                          --not-one is named in a description
  -v, --verbose...      Say more

Examples:
  --nor-this  is one

Run 'shop COMMAND --help' for more.""", ("sell",): """Usage: shop sell

Options:
  -c, --color[=<WHEN>]  When to color [possible values: auto, never]
      --price=0:
          What it costs
      --all=false:
          Everything
      --hidden-lie      The tool refuses this one
""", ("list",): "Usage: shop list\n\nFlags:\n  -c, --color[=<WHEN>]  When to color [possible values: auto, never]\n"}


@pytest.fixture
def walker(monkeypatch):
    monkeypatch.setitem(sys.modules, "completions", make)
    spec = importlib.util.spec_from_file_location("completions_help", Path(make.__file__).with_name("completions_help.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_help_text_becomes_a_list_and_what_the_tool_refuses_is_left_out(walker, monkeypatch):
    real = {(): "-c --color --size -v --verbose", ("sell",): "-c --color --price --all --old", ("list",): "-c --color"}

    def ask(self, *words):
        path = tuple(w for w in words[:1] if w in ("sell", "list"))
        first, *_ = words[len(path):]
        if first == "--help":
            return HELP[path]
        return f"error: unexpected argument '{first}' found" if first.partition("=")[0] not in real[path].split() else "error: unexpected argument '--zz-no-such' found"

    monkeypatch.setattr(walker.Tool, "ask", ask)
    color = {"n": ["-c", "--color"], "d": "When to color", "a": [{"n": "WHEN", "v": [["auto"], ["never"]], "opt": 1}], "q": "=", "p": 1}
    sell = [{"n": ["--price"], "d": "What it costs", "a": [{"n": "value"}]}, {"n": ["--all"], "d": "Everything"}]
    node, said = walker.learn(walker.Tool("shop", []), None)
    make.check(node, {"shop"})
    assert node == {"n": ["shop"], "d": "A made-up tool.", "o": [color, {"n": ["--size"], "d": "How big.", "a": [{"n": "N"}]}, {"n": ["-v", "--verbose"], "d": "Say more", "m": 1}],
                    "s": [{"n": ["sell", "s", "vend"], "d": "Sells one", "o": sell}, {"n": ["list", "ls"], "d": "Lists them"}]}
    assert "['sell --hidden-lie']" in said
    old = {"n": ["shop"], "d": "Fig's words", "s": [{"n": ["sell"], "a": [{"l": ["git.branch"]}], "o": [{"n": ["--price"], "d": "Fig's"}, {"n": ["--old"]}, {"n": ["--gone"]}]}, {"n": ["closed"]}]}
    node, said = walker.learn(walker.Tool("shop", []), old)
    assert node["s"][0] == {"n": ["sell"], "a": [{"l": ["git.branch"]}], "o": [{"n": ["--price"], "d": "Fig's", "a": sell[0]["a"]}, {"n": ["--old"]}, sell[1]]}
    assert node["d"] == "Fig's words" and node["s"][1] == {"n": ["closed"]} and "sell --gone" in said


@pytest.mark.parametrize(("said", "name", "refused"), [
    ("error: unexpected argument '--x-y' found", "--x-y", True), ("unknown flag: --x-y", "--x-y", True), ("unknown shorthand flag: 'q' in -q", "-q", True),
    ("Unknown arguments: x-y, xY, zz-no-such", "--x-y", True), ("journalctl: unrecognized option '--x-y'", "--x-y", True), ("x: invalid option -- 'q'", "-q", True),
    ("error: unrecognized subcommand 'gone'", "--x-y", True), ("error: unknown option '--zz-no-such'", "--x-y", False),
    ("No such option: --zz-no-such Did you mean --x-y?", "--x-y", False), ("error: invalid value 'x' for '--x-y': unknown variant `x`", "--x-y", False),
    ("Warning: Unknown --x-y value 'x'", "--x-y", False), ("", "--x-y", False)])
def test_what_counts_as_refused(walker, monkeypatch, said, name, refused):
    monkeypatch.setattr(walker.Tool, "ask", lambda self, *words: said)
    assert walker.Tool("shop", []).refuses((), name) is refused


def test_a_list_we_had_gets_nothing_where_the_tool_cant_be_asked(walker, monkeypatch):
    monkeypatch.setattr(walker.Tool, "ask", lambda self, *words: "")
    old, new = {"n": ["x"], "o": [{"n": ["-a"]}]}, {"n": ["x"], "o": [{"n": ["-a"], "p": 1}, {"n": ["-b"]}]}
    assert walker.merge(old, new)["o"] == [{"n": ["-a"], "p": 1}, {"n": ["-b"]}]
    assert walker.tried(walker.Tool("x", []), walker.merge(old, new), old) == ({"n": ["x"], "o": [{"n": ["-a"], "p": 1}]}, ["-b"])
    assert walker.tried(walker.Tool("x", []), new, None)[0] == new


def test_other_forms_of_help(walker):
    names = lambda text: [o["n"] for o in walker.parse(text)[0]]
    assert names("options:\n  -o OUT, --output OUT  where\n") == [["-o", "--output"]]
    assert walker.option(walker.parse("Options:\n  --size [s|xl]  How big\n")[0][0])["a"] == [{"n": "value", "v": [["s"], ["xl"]]}]
    assert [c["n"] for c in walker.parse("Commands:\n  auth  Sign in\n\nLearn more\n  Use `hf <command> --help`\n")[1]] == [["auth"]]
    assert names("Notes:\n  Something long\n            --that names an option\n") == []
    assert names("A file such as\nthe following:\n\n    more: |-\n        --label=x\n\nFLAGS\n  --real   yes\n") == [["--real"]]


def test_help_with_dashed_headings_and_wide_gaps(walker, monkeypatch):
    monkeypatch.setattr(walker.Tool, "ask", lambda self, *words: "----- example-specific params -----\n\n-x,    --ex, --extra N      Some\n                           more words\n--plain                    One\n")
    node = walker.walk(walker.Tool("t", []))
    assert [(o["n"], o["d"]) for o in node["o"]] == [(["-x", "--ex", "--extra"], "Some more words"), (["--plain"], "One")] and node["o"][0]["a"] == [{"n": "N"}]


def test_git_adds_only_commands_that_were_missing(walker, monkeypatch):
    def ask(self, *words):
        *path, last = words
        if last == "-h":
            return "usage: git x\n\n    -q, --[no-]quiet      be quiet\n"
        return {"maintenance": "run start", "am": "--quiet --directory= --no-verify -- --no-quiet", "bundle": "usage: git bundle [--x]"}.get(" ".join(path), "")
    monkeypatch.setattr(walker.Tool, "ask", ask)
    worktree = {"n": ["worktree"], "s": [{"n": ["remove"], "a": [{"n": "worktree"}]}]}
    node = walker.git(walker.Tool("git", []), {"n": ["git"], "s": [{"n": ["log"], "o": [{"n": ["--all"]}]}, worktree]})
    make.check(node, {"git"})
    assert node["s"][:2] == [{"n": ["log"], "o": [{"n": ["--all"]}]}, {"n": ["worktree"], "s": [{"n": ["remove"], "a": [{"n": "worktree", "l": ["git.worktree"]}]}]}]
    assert _named(node["s"], "am")["o"] == [{"n": ["-q", "--quiet"]}, {"n": ["--directory"], "a": [{"n": "value"}], "q": "="}, {"n": ["--no-verify"]}]
    assert [s["n"] for s in _named(node["s"], "maintenance")["s"]] == [["run"], ["start"]] and "o" not in _named(node["s"], "bundle")


def test_azures_table_becomes_a_list(walker, monkeypatch):
    monkeypatch.setitem(sys.modules, "completions_help", walker)
    spec = importlib.util.spec_from_file_location("completions_az", Path(make.__file__).with_name("completions_az.py"))
    az = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(az)
    arg = lambda name, names, flag=False, values=(), opt=False: {"name": name, "names": names, "about": "Some words.", "flag": flag, "values": list(values), "opt": opt, "many": False}
    node = az.tree([{"path": ["repos", "list"], "about": "Lists.", "arguments": [arg("project", ["-p", "--project"]), arg("draft", ["--draft"], values=["true"], opt=True), arg("yes", ["--yes"], flag=True), arg("query", ["--query"]), arg("KEY", [])]},
                    {"path": ["repos"], "about": "Repos.", "arguments": []}], walker.short)
    make.check(node, {"az"})
    assert node["s"] == [{"n": ["repos"], "d": "Repos.", "s": [{"n": ["list"], "d": "Lists.", "a": [{"n": "key"}], "o": [
        {"n": ["--project", "-p"], "d": "Some words.", "a": [{"n": "project"}]}, {"n": ["--draft"], "d": "Some words.", "a": [{"n": "draft", "v": [["true"]], "opt": 1}]}, {"n": ["--yes"], "d": "Some words."}]}]}]


@pytest.mark.skipif(not shutil.which("bwrap"), reason="needs bwrap")
def test_a_tool_sees_nothing_of_yours_and_no_network(walker, tmp_path, monkeypatch):
    (tmp_path / "bin").mkdir(), (tmp_path / "secret").write_text("made up")
    monkeypatch.setenv("MADE_UP", "yes")
    tool = tmp_path / "bin" / "nosy"
    tool.write_text(f'#!/bin/sh\ncat {tmp_path}/secret 2>/dev/null; echo "[$MADE_UP]"; (echo x > "$0") 2>/dev/null || echo read-only; tail -n +3 /proc/net/dev | grep -v lo:; ls -A ~ 2>/dev/null')
    tool.chmod(0o755)
    assert walker.Tool("nosy", [tmp_path]).ask("--help").split() == ["[]", "read-only"]


def test_tools_newer_than_the_frozen_lists():
    for name, sub, option in (("claude", "mcp", "--model"), ("codex", "exec", "--config"), ("jj", "bookmark", "--repository"), ("mise", "use", "--cd"),
                              ("opencode", "run", "--model"), ("az", "repos", "--output"), ("hf", "download", "--help"), ("restic", "backup", "--repo")):
        tool = completions.tool(name)
        assert _named(tool["s"], sub) and _named(tool["o"], option), name
    assert _named(completions.tool("uvx")["o"], "--from")["a"] and completions.tool("duckdb")["w"] == 1 and "d" not in _named(completions.tool("claude")["o"], "--model")
    assert _named(_named(_named(completions.tool("az")["s"], "repos")["s"], "pr")["s"], "create")
    for name, option in (("aider", "--model"), ("llama-server", "--ctx-size"), ("nvidia-smi", "--query-gpu"), ("vitest", "--coverage"), ("pyright", "--project")):
        assert _named(completions.tool(name)["o"], option), name
    assert _named(completions.tool("nvidia-smi")["o"], "--power-limit")["a"]
