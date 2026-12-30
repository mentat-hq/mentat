#!/usr/bin/env python3
"""Makes src/mentat/completions.zip: what the terminal suggests while a command is typed, from @withfig/autocomplete (MIT).

The package was last changed in May 2025, so this ran once and its result is ours now. It only has to run again when the
form in completions.mjs changes: `python3 scripts/dev/completions.py`. The package is code: node
runs it in a sandbox (bwrap) without network that holds node and the package and nothing of yours, and only names, texts and
flags that pass check() are kept."""
from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

VERSION = "2.692.3"
URL = f"https://registry.npmjs.org/@withfig/autocomplete/-/autocomplete-{VERSION}.tgz"
SHA256 = "b07159ef0811bc8cec28e3a3016e6ba9568d774b75b8333dc6a5f2acf7d2c3af"
HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "src" / "mentat" / "completions.zip"
FORM = 1   # raise it with completions.FORM when the keys change
MOST_LOST = 0.1


KEYS = {"node": set("n d s o a u w danger".split()), "option": set("n d a r p m q x danger".split()), "argument": set("n d v t l opt many c danger".split())}
UNSAFE = re.compile("[\x00-\x1f\x7f-\x9f\xad\u061c\u180e\u200b-\u200f\u2028-\u202e\u2060-\u206f\ud800-\udfff\ufeff\ufff9-\ufffb\U000e0000-\U000e007f]")
LIVE = {"?", "make.target", "npm.script", *(f"git.{k}" for k in "branch branch.all branch.remote remote tag stash worktree commit changed staged".split()),
        *(f"docker.{k}" for k in "container container.all container.paused image volume network context service node plugin stack secret".split())}


def _text(x) -> bool:
    return isinstance(x, str) and 0 < len(x) <= 200 and not UNSAFE.search(x)


def _texts(x) -> bool:
    return isinstance(x, list) and len(x) > 0 and all(map(_text, x))


def check(x: dict, tools: set[str], kind: str = "node") -> None:
    """Raises ValueError unless x has the form that src/mentat/completions.py describes, whatever the package's code printed."""
    good = {"n": _text if kind == "argument" else _texts, "d": _text, "x": _texts, "q": _text, "u": lambda v: v in tools,
            "m": lambda v: type(v) is int and v > 0, "t": lambda v: _texts(v) and set(v) <= {"filepaths", "folders"}, "l": lambda v: _texts(v) and set(v) <= LIVE,
            "v": lambda v: isinstance(v, list) and all(_texts(p) and len(p) <= 2 for p in v)}
    if not isinstance(x, dict) or not set(x) <= KEYS[kind] or (kind != "argument" and "n" not in x):
        raise ValueError(f"not a {kind}: {str(x)[:200]!r}")
    for key, value in x.items():
        if key in "soa":
            if not isinstance(value, list) or not value:
                raise ValueError(f"{key}: {str(value)[:200]!r}")
            for part in value:
                check(part, tools, {"s": "node", "o": "option", "a": "argument"}[key])
        elif not good.get(key, lambda v: type(v) is int and v == 1)(value):
            raise ValueError(f"{key}: {str(value)[:200]!r}")


def tools(package: Path) -> dict[str, dict]:
    node = Path(shutil.which("node") or sys.exit("node is missing")).resolve()
    system = [part for p in ("/usr", "/lib", "/lib64", "/bin") if Path(p).exists() for part in ("--ro-bind", p, p)]
    script = HERE / "completions.mjs"
    run = subprocess.run(["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv", *system, "--proc", "/proc", "--dev", "/dev",
                          "--ro-bind", str(node), "/box/node", "--ro-bind", str(script), "/box/completions.mjs", "--ro-bind", str(package), "/box/package",
                          "/box/node", "/box/completions.mjs", "/box/package"], capture_output=True, stdin=subprocess.DEVNULL, text=True, timeout=300, check=False)
    if run.returncode:
        sys.exit(f"node failed: {run.stderr[-2000:]}")
    rows = [json.loads(line) for line in run.stdout.splitlines()]
    names = [r["tool"] for r in rows]
    lost = [f"{r['tool']}: {r['error']}" for r in rows if "error" in r]
    print(f"{len(rows) - len(lost)} of {len(rows)} tools", *lost, sep="\n  ")
    if not rows or len(set(names)) != len(names) or len(lost) > MOST_LOST * len(rows):
        sys.exit("too many tools can't be converted")
    got = {r["tool"]: r["node"] for r in rows if "node" in r}
    for tool, node_ in got.items():
        check(node_, set(got))
        if [n.lower() for n in node_["n"]] != [tool.lower()]:
            sys.exit(f"{tool} calls itself {node_['n']}")
    return got


def write(got: dict[str, dict], license_text: str, out: Path = OUT, source: str = f"@withfig/autocomplete {VERSION}") -> None:
    """One member per tool, so that a tool is read without the others. The same input gives the same bytes."""
    members = {tool: f"t/{n:03}.json" for n, tool in enumerate(sorted(got))}   # the package's names never become paths
    index = {got[t]["n"][0]: [members[t], got[t].get("d", "")] for t in sorted(got)}
    files = {"index.json": {"version": FORM, "from": source, "tools": index}, **{members[t]: got[t] for t in sorted(got)}}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in {**{n: json.dumps(d, ensure_ascii=False, separators=(",", ":")) for n, d in files.items()}, "LICENSE": license_text}.items():
            info = zipfile.ZipInfo(name)
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(info, data)


def main() -> None:
    data = urllib.request.urlopen(URL, timeout=60).read()
    if hashlib.sha256(data).hexdigest() != SHA256:
        sys.exit(f"{URL} is not the file that was looked at")
    with tempfile.TemporaryDirectory() as tmp, tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(tmp, filter="data")
        package = Path(tmp).resolve() / "package"
        write(tools(package), (package / "LICENSE").read_text())
    print(f"{OUT}: {OUT.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
