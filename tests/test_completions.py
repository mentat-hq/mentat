"""The data behind the terminal's suggestions (completions.py) and how it is made (scripts/dev/completions.py)."""
import importlib.util
import json
import random
import shutil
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
