#!/usr/bin/env python3
"""Adds the part of Azure's CLI that software projects use (GROUPS) to src/mentat/completions.zip. The whole of az has about
8,000 commands, and its help takes a second each, so this asks az's own command table once, in a sandbox (bwrap) without network.

    python3 scripts/dev/completions_az.py VENV EXTENSIONS

VENV holds azure-cli (`uv pip install --prerelease=allow azure-cli`), EXTENSIONS its extension azure-devops (repos, pipelines,
boards, devops) in a folder of that name (`uv pip install --no-deps --target EXTENSIONS/azure-devops ...`). Both are MIT.
NOTICE names their versions: change it with the list."""
from __future__ import annotations

import contextlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

GROUPS = "account group repos pipelines boards storage webapp functionapp acr keyvault vm devops login logout".split()


def inside() -> None:
    """In the sandbox, by az's own Python: a line for each group and command."""
    from azure.cli.core import get_default_cli
    from azure.cli.core.file_util import create_invoker_and_load_cmds_and_args, get_all_help
    with contextlib.redirect_stdout(sys.stderr):
        cli = get_default_cli()
        create_invoker_and_load_cmds_and_args(cli)
        table, files = cli.invocation.commands_loader.command_table, get_all_help(cli)
    for f in files:
        if not f.command or f.command.split()[0] not in GROUPS or getattr(f.deprecate_info, "hide", False):
            continue
        said = {tuple(p.name_source): p.short_summary for p in getattr(f, "parameters", [])}
        arguments = []
        for name, arg in table[f.command].arguments.items() if f.command in table else ():
            s = arg.type.settings
            names = [n if isinstance(n, str) else n.target for n in s.get("options_list") or [] if not getattr(n, "hide", False)]
            if str(s.get("help")) != "==SUPPRESS==" and not getattr(s.get("deprecate_info"), "hide", False):
                about = next((t for k, t in said.items() if set(k) & set(names)), "") or s.get("help") or ""
                arguments.append({"name": s.get("metavar") or name, "names": names, "about": str(about), "flag": s.get("action") in ("store_true", "store_false", "store_const") or s.get("nargs") == 0,
                                  "values": [str(c) for c in s.get("choices") or []], "opt": s.get("nargs") in ("?", "*"), "many": s.get("nargs") in ("*", "+")})
        print(json.dumps({"path": f.command.split(), "about": f.short_summary or "", "arguments": arguments}))


def argument(x: dict) -> dict:
    name = "".join(c for c in str(x["name"]).lower() if c.isalnum() or c in "_-")
    return {"n": name or "value"} | ({"v": [[v] for v in x["values"]]} if x["values"] else {}) | ({"opt": 1} if x["opt"] else {}) | ({"many": 1} if x["many"] else {})


def tree(lines: list[dict], short) -> dict:
    """In the form of src/mentat/completions.py."""
    everywhere = [("--output -o", "How the answer is printed", "json jsonc none table tsv yaml yamlc"), ("--query", "Picks from the answer (JMESPath)", ""), ("--subscription", "Name or ID of the subscription", ""),
                  ("--help -h", "", None), ("--verbose", "", None), ("--debug", "", None), ("--only-show-errors", "", None)]
    root = {"n": ["az"], "d": "Azure's command line", "o": [{"n": n.split(), "p": 1} | ({"d": d} if d else {}) | ({"a": [{"n": "value"} | ({"v": [[v] for v in vs.split()]} if vs else {})]} if vs is not None else {}) for n, d, vs in everywhere]}
    known = {n for o in root["o"] for n in o["n"]}
    nodes: dict[tuple, dict] = {(): root}
    for x in sorted(lines, key=lambda x: (GROUPS.index(x["path"][0]), len(x["path"]), x["path"])):
        *above, name = x["path"]
        node = {"n": [name], "d": short(x["about"])}
        for a in x["arguments"]:
            names = [n for n in a["names"] if n.startswith("-") and n not in known]
            if names:
                o = {"n": sorted(names, key=len, reverse=True), "d": short(a["about"])} | ({} if a["flag"] else {"a": [argument(a)]})
                node.setdefault("o", []).append({k: v for k, v in o.items() if v})
            elif not a["names"]:
                node.setdefault("a", []).append(argument(a))
        nodes[tuple(x["path"])] = node = {k: v for k, v in node.items() if v}
        nodes[tuple(above)].setdefault("s", []).append(node)
    return root


def main() -> None:
    import completions as fig
    from completions_help import SYSTEM, short
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    venv, extensions = (Path(p).resolve(strict=True) for p in sys.argv[1:])
    if any(Path.home().is_relative_to(p) for p in (venv, extensions)):
        sys.exit("that would show your whole home folder to az")
    run = subprocess.run(["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv", *SYSTEM, "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--dir", "/tmp/az",
                          "--ro-bind", str(venv), str(venv), "--ro-bind", str(extensions), "/box/extensions", "--ro-bind", __file__, "/box/ask.py", "--setenv", "HOME", "/tmp", "--setenv", "AZURE_CONFIG_DIR", "/tmp/az",
                          "--setenv", "AZURE_EXTENSION_DIR", "/box/extensions", "--setenv", "AZURE_CORE_COLLECT_TELEMETRY", "0", str(venv / "bin/python"), "-W", "ignore", "/box/ask.py", "--inside"],
                         capture_output=True, stdin=subprocess.DEVNULL, text=True, timeout=300, check=False)
    lines = [json.loads(line) for line in run.stdout.splitlines()]
    if missing := set(GROUPS) - {x["path"][0] for x in lines}:
        sys.exit(f"az told nothing about {sorted(missing)}: {run.stderr[-2000:]}")
    with zipfile.ZipFile(fig.OUT) as z:
        index = json.loads(z.read("index.json"))
        lists, license_text = {name: json.loads(z.read(member)) for name, (member, _) in index["tools"].items()}, z.read("LICENSE").decode()
    lists["az"] = tree(lines, short)
    fig.check(lists["az"], set(lists))
    fig.write(lists, license_text, source=index["from"])
    print(f"az: {len(lines)} groups and commands. {fig.OUT}: {fig.OUT.stat().st_size:,} bytes")


if __name__ == "__main__":
    inside() if "--inside" in sys.argv else main()
