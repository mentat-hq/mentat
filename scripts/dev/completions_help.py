#!/usr/bin/env python3
"""Adds what tools of today say about themselves to src/mentat/completions.zip, whose lists from Fig end in May 2025.

    python3 scripts/dev/completions_help.py --from DIR [--from DIR ...] TOOL ...

Each TOOL is asked for its `--help`, and that of each subcommand, in a sandbox (bwrap) without network that holds /usr and the
DIRs (each itself, DIR/bin and DIR/.bin are on its PATH) and nothing of yours. What the list has already stays as it is, new
options and subcommands are added. Every option is then tried on the tool, with one behind it that no tool knows, so nothing is
done: one that the tool refuses is left out, also when it came from Fig. A tool that doesn't refuse a made-up option can't be
asked that way, and says so here.

A tool that Fig knows is only read again when at least 95% of Fig's options for it were found that way, and none made up.
Measured on December 30, 2026: uv 96%, gh 98%, cargo 97%, kubectl 97%, ruff 97% and ollama 100%. KEEPS_FIG has those that stayed
under it. NOTICE names every tool with its version and license: change it with the lists."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import completions as fig

SYSTEM = [part for p in ("/usr", "/lib", "/lib64", "/bin") if Path(p).exists() for part in ("--ro-bind", p, p)]
FLAG = r"-{1,2}[A-Za-z0-9?#](?:[\w.-]*\w)?"
OPTION = re.compile(rf"(\s+)({FLAG}(?:(?:, ?| \| ?|/| ){FLAG})*)(.*)")
COMMAND = re.compile(r"(\s+)([A-Za-z0-9][\w.-]*)((?:(?:, |\|)[\w-]+)*)[:*]?(?= |$)(.*)")
NAME = re.compile(r"[\w.:@%+,-]{1,60}", re.ASCII)
COLOR = re.compile(r"\x1b\[[0-9;]*m")
NOT_THERE = r"unrecognized subcommand|no such command|unknown command|unknown subcommand"
REFUSED = r"(?:unexpected argument|unknown (?:shorthand )?(?:flag|option|argument)|unrecognized (?:option|argument)|invalid (?:option|argument)|no such option)s?\b"
NAMES_ONLY = {"claude", "journalctl", "nvidia-smi"}   # the words of their help are under a license that doesn't fit ours
KEEPS_FIG = {"docker", "bun", "deno", "pnpm"}   # docker 94%, deno 69%, bun 54%; pnpm asks the network and doesn't answer
ABOUT = {"aider": "Edits code with a language model in the terminal", "nvidia-smi": "Shows NVIDIA graphics cards: load, memory, programs", "vitest": "Runs JavaScript and TypeScript tests", "pyright": "Checks types in Python", "llama-server": "Serves a language model over HTTP (llama.cpp)", "hf": "Models and data of the Hugging Face Hub",
         "claude": "Claude Code, a coding agent for the terminal", "opencode": "An AI coding agent for the terminal", "yt-dlp": "Downloads video and audio from websites", "journalctl": "Shows the log of the system and its services",
         "duckdb": "Asks a DuckDB database or data files questions in SQL"}   # their help doesn't say it in a sentence
# Commands of git that Fig's list lacks, without cherry, which stood in the way of cherry-pick. git's own texts are under the GPL, so these are ours, and their options have names only
GIT = {"am": "Apply patches from a mailbox, one commit each", "backfill": "Fetch the file contents that a partial clone left out", "bundle": "Move commits in one file",
       "cat-file": "Show an object by its name", "check-ignore": "Say which rule ignores a file", "count-objects": "Count loose objects and their size",
       "describe": "Name a commit after the nearest tag", "difftool": "Show changes in a diff program", "for-each-ref": "List branches and tags in your own format", "format-patch": "Write commits as patch files",
       "fsck": "Check the repository for damage", "gc": "Clean up and pack the repository", "help": "Show the manual of a command", "history": "Rewrite single commits of the branch", "ls-files": "List the files that git keeps", "ls-tree": "List the files of a commit",
       "maintenance": "Keep the repository fast in the background", "merge-base": "Find where two branches split", "notes": "Attach notes to commits", "range-diff": "Compare two versions of a branch",
       "replay": "Repeat commits elsewhere without touching your files", "rerere": "Reuse how a conflict was solved", "rev-list": "List commits, for scripts", "rev-parse": "Turn a name into a commit or a path",
       "shortlog": "Sum up commits by author", "show-ref": "List all refs", "sparse-checkout": "Keep only some folders on disk", "symbolic-ref": "Read or change what HEAD points to",
       "update-index": "Change what is staged, for scripts", "verify-commit": "Check the signature of a commit"}
REV_PARSE = "--show-toplevel --abbrev-ref --short --verify --git-dir --git-common-dir --is-inside-work-tree --show-prefix --symbolic-full-name --quiet".split()   # it lists none itself
LOOK_UP = {"worktree remove": "git.worktree", "worktree lock": "git.worktree", "worktree unlock": "git.worktree", "worktree move": "git.worktree", "diff": "git.changed"}
AT_ONCE = threading.Semaphore(3 * (os.cpu_count() or 2))
NOT_KNOWN = "is not a git command"
BOGUS = "--zz-no-such"
DEEPEST = 4


class Tool:
    def __init__(self, name: str, folders: list[Path]):
        self.name = name
        binds = [part for n, folder in enumerate(folders) for part in ("--ro-bind", str(folder), f"/box/{n}")]
        path = ":".join(f"/box/{n}{sub}" for n in range(len(folders)) for sub in ("", "/bin", "/.bin"))
        self.box = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv", *SYSTEM, "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
                    *binds, "--dir", "/home/me", "--chdir", "/home/me", "--setenv", "HOME", "/home/me", "--setenv", "PATH", f"{path}:/usr/bin:/bin",
                    "--setenv", "COLUMNS", "200", "--setenv", "NO_COLOR", "1", "--setenv", "PAGER", "cat"]
        self.box += ["sh", "-c", 'git init -q . 2>/dev/null; exec git "$@"', name] if name == "git" else [name]   # most of git asks for a repository first

    def ask(self, *words: str) -> str:
        try:
            with AT_ONCE:
                run = subprocess.run([*self.box, *words], capture_output=True, stdin=subprocess.DEVNULL, text=True, errors="replace", timeout=30, check=False)
        except subprocess.TimeoutExpired:
            print(f"  no answer: {self.name} {' '.join(words)}")
            return ""
        return COLOR.sub("", max(run.stdout, run.stderr, key=len))

    def help(self, path: tuple[str, ...]) -> str:
        text = self.ask(*path, "-h" if self.name == "cargo" else "--help")   # cargo's --help is a manual page
        if re.search(r"^-{3,} .+ -{3,}$", text, re.MULTILINE):   # llama.cpp: such headings, one named after its examples, and nothing is indented
            text = re.sub(r"^(?=[- ])", "  ", re.sub(r"^-{3,} .+ -{3,}$", "Options:", text, flags=re.MULTILINE), flags=re.MULTILINE)
        if self.name == "nvidia-smi":
            text = re.sub(r"(--query-(?:gpu|compute-apps)) ", r"\1=", text)   # it leaves out that these take fields
            text = re.sub(r"^( +-\w+) {2,}(?=--)", r"\1, ", re.sub(r"^ {10}(?=--)", "    ", text, flags=re.MULTILINE), flags=re.MULTILINE)   # its commas come and go
        text = re.sub(r"^ +(?:-\S+, {2,})+(?=-)", lambda m: re.sub(r", +", ", ", m[0]), text, flags=re.MULTILINE)
        return text

    def refuses(self, path: tuple[str, ...], name: str, value: bool = False) -> bool:
        if value and name.startswith("--") and not self.refuses(path, name + "=x"):
            return False   # else once more without a value: `cargo clippy --explain=x` is refused, `--explain x` isn't
        said = self.ask(*path, name, BOGUS)
        name = name.partition("=")[0]
        if re.search(NOT_THERE, said, re.IGNORECASE):
            return True
        return any((m := re.search(REFUSED, line, re.IGNORECASE)) and _named(line[m.end():], name) for line in said.splitlines())


def _named(rest: str, name: str) -> bool:
    """Whether a refusal is about this option: the first one behind the words, as the next can be a hint."""
    if m := re.match(r": (\w[\w-]*(?:, [\w-]+)*)$", rest):   # yargs: `Unknown arguments: made-up, madeUp`
        return name.lstrip("-") in m[1].split(", ")
    if m := re.match(r"[^\w]*'(\w)'", rest):   # `invalid option -- 'x'`, `unknown shorthand flag: 'x' in -x`
        return name == f"-{m[1]}"
    return bool(m := re.search(rf"(?<![\w-]){FLAG}", rest)) and m[0] == name


def sections(text: str):
    """(heading, lines) for each part of a help text."""
    head, rows = "", []
    for line in text.expandtabs(8).splitlines():
        if re.fullmatch(r"[A-Z][^.]*:|(?:positional |optional )?(?:arguments|options|commands|flags):|[A-Z][A-Z &/-]+| +Options:|Examples|Learn more", line.rstrip()):
            yield head, rows
            head, rows = line.strip().rstrip(":").lower(), []
        else:
            rows.append(line.rstrip())
    yield head, rows


def parse(text: str, path: tuple[str, ...] = ()) -> tuple[list[dict], list[dict], list[str]]:
    """The options, the subcommands and the other names of the command that this help text is about."""
    options, commands, aliases = [], [], []
    for head, rows in sections(text):
        inside = [len(r) - len(r.lstrip()) for r in rows if r[:1] == " " and r.strip()]
        if not head or not inside or re.search(r"example|usage|description|learn more|environment", head):
            continue
        if "command" in head and "option" not in head and "flag" not in head:
            commands += _commands(rows, min(inside), " ".join(path))
        elif head.startswith("alias"):
            aliases += [a.split()[-1] for r in rows for a in r.split(",") if a.strip()]
        else:
            options += _options(rows, min(inside))
    return options, commands, aliases


def _commands(rows: list[str], indent: int, path: str) -> list[dict]:
    found = []
    for row in rows:
        whole = row.replace(f"{path} ", "", 1) if row.strip().startswith(f"{path} ") else row   # yargs writes `opencode run ...`
        if (m := COMMAND.fullmatch(whole)) and len(m[1]) == indent and m[2] != "help":
            also = re.search(r"\[alias(?:es)?: ([^\]]*)\]", m[4])
            names = [m[2], *re.split(r", |\|", m[3])[1:], *(also[1].split(", ") if also else [])]
            found.append({"n": names, "d": re.split(r"\s{2,}", m[4], maxsplit=1)[-1] if "  " in m[4] else m[4]})
        elif found and row.strip() and len(row) - len(row.lstrip()) > indent:
            found[-1]["d"] += " " + row.strip()
    return found


def _options(rows: list[str], indent: int) -> list[dict]:
    rows = [re.sub(rf"^(\s+{FLAG}) [^\s,]+, (?=-)", r"\1, ", r) for r in rows]   # argparse's `-o OUT, --output OUT`
    matches = [OPTION.fullmatch(r) for r in rows]
    first = min((len(m[1]) for m in matches if m), default=0)
    if first > indent + 4:   # only words of a description
        return []
    found, open_ = [], False
    for row, m in zip(rows, matches):
        if m and len(m[1]) <= first + 4:   # deeper ones are named in a description
            value, _, what = m[3].partition("  ")
            found.append({"n": re.findall(rf"(?<![\w-]){FLAG}", m[2]), "v": value.strip(), "d": what.strip(), "all": m[3]})
            open_ = True
        elif found:
            found[-1]["all"] += "\n" + row.strip()
            open_ = open_ and bool(row.strip() or not found[-1]["d"])   # its first paragraph
            if open_:
                found[-1]["d"] = f"{found[-1]['d']} {row.strip()}".strip()
    return found


def short(text: str) -> str:
    text = text.replace("[default: []]", "")
    text = fig.UNSAFE.sub("", re.sub(r"\s+", " ", re.sub(r"\s*[\[(](?:default|env|aliase?s?|possible values|choices|boolean|string|number|array|count|required)\b[^\])]*[\])]", "", text)).strip())
    first = re.split(r"(?<=[a-z)`'\"]{2}\.) (?=[A-Z`])", text)[0]
    return first if len(first) <= 200 else first[:199] + "…"


def option(x: dict) -> dict:
    """In the form of src/mentat/completions.py."""
    value, all_ = x["v"], x["all"]
    also = re.findall(rf"(?<![\w-]){FLAG}", " ".join(re.findall(r"\[alias(?:es)?: ([^\]]*)\]", all_)))
    out = {"n": list(dict.fromkeys([*x["n"], *also])), "d": short(x["d"])}
    listed = re.search(r"(?:possible values|choices): ([^\])]*)", all_) or re.search(r"\{([^{}\s]+[|,][^{}\s]+)\}", all_.split("\n")[0])
    values = [v.strip(' "\'') for v in re.split(r"[,|]", re.sub(r"\s+", " ", listed[1]))] if listed else re.findall(r"^- ([\w.-]+):", all_.partition("ossible values:")[2], re.MULTILINE)
    if not values and (one := re.fullmatch(r"\[([\w.-]+(?:\|[\w.-]+)+)\]", value)):   # typer: `--flavor [small|large]`
        values, value = one[1].split("|"), "value"
    takes = values or re.search(r"\[(?:string|number|array)\]", all_) or (value and not re.fullmatch(r"=(?:true|false):|:|\.\.\.", value))
    if takes:
        name = re.match(r"[\[=<]*([A-Za-z](?:[\w@/|.-]*\w)?)", value)   # not a default, as in kubectl's =false: and =''
        arg = {"n": name[1] if name and not value.endswith(":") else "value"} | ({"v": [[v] for v in dict.fromkeys(values)]} if values and all(NAME.fullmatch(v) for v in values) else {})
        out["a"] = [arg | ({"opt": 1} if value.startswith("[") else {})]
        if value.startswith("[=") or value == "=" and all(n[:2] == "--" for n in out["n"]):
            out["q"] = "="
    if "..." in value or "[array]" in all_ or "repeat" in out["d"]:
        out["m"] = 1
    return {k: v for k, v in out.items() if v}


def walk(tool: Tool, about: str = "", path: tuple[str, ...] = (), above: tuple[str, ...] = ()) -> dict | None:
    text = tool.help(path)
    if not text or text in above or re.search(NOT_THERE, text.strip().partition("\n")[0], re.IGNORECASE):   # a word that is no subcommand gets the help of the one above
        return None
    options, commands, aliases = parse(text, (tool.name, *path))
    if tool.name == "cargo" and not path:
        commands = [{"n": [m[1]], "d": m[2]} for m in re.finditer(r"^    (\S+) +(.*)", tool.ask("--list"), re.MULTILINE) if not re.match("alias:|REMOVED|DEPRECATED", m[2])]
    options = list({tuple(x["n"]): x for x in reversed(options)}.values())[::-1]   # nvidia-smi names some once for each group
    if len(path) >= DEEPEST:
        commands = []
    commands = list({c["n"][0]: c for c in commands}.values())
    below = lambda c: walk(tool, c["d"], (*path, c["n"][0]), (*above, text))
    if path:
        kids = map(below, commands)
    else:
        with ThreadPoolExecutor(8) as pool:
            kids = list(pool.map(below, commands))
    node = {"n": [path[-1] if path else tool.name], "d": short(about), "also": aliases, "o": [option(x) for x in options], "s": []}
    for command, kid in zip(commands, kids):
        if kid:
            kid["n"] = list(dict.fromkeys(n for n in [*command["n"], *kid.pop("also")] if NAME.fullmatch(n)))
            node["s"].append(kid)
    return {k: v for k, v in node.items() if v or k == "also"}


def git(tool: Tool, before: dict) -> dict:
    """before, with the commands of GIT as git describes them to the shells' own completion. What Fig has stays: only 81% of its
    options are found that way, as `git log`, `git config` and `git submodule` keep theirs to themselves."""
    def command(path: tuple[str, ...]) -> dict:
        words = tool.ask(*path, "--git-completion-helper").split()
        if not all(re.fullmatch(r"[a-z][a-z-]*|--(?:[\w-]*\w=?)?", w) for w in words):   # a usage text or an error
            words = []
        words = REV_PARSE if path == ("rev-parse",) else words[:words.index("--")] if "--" in words else words   # behind it: --no-... of those before
        letters = {m[2]: m[1] for m in re.finditer(r"^ +(-\w), --(?:\[no-\])?([\w-]+)", tool.ask(*path, "-h"), re.MULTILINE)}
        options = [{"n": [*([letters[n]] if (n := w.strip("-=")) in letters else []), w.rstrip("=")]} | ({"a": [{"n": "value"}], "q": "="} if w.endswith("=") else {})
                   for w in dict.fromkeys(words) if w[:2] == "--"]
        node = {"n": [path[-1]], "d": GIT.get(path[0], "") if len(path) == 1 else "", "o": options, "s": [command((*path, w)) for w in words if w[0] != "-"] if len(path) == 1 else []}
        return {k: v for k, v in node.items() if v}

    def looks(node: dict, path: str = "") -> None:
        if (kind := LOOK_UP.get(path)) and kind not in (kinds := node["a"][0].setdefault("l", [])):
            kinds.insert(0, kind)
        for sub in node.get("s", []):
            looks(sub, f"{path} {sub['n'][0]}".strip())

    if unknown := [n for n in GIT if NOT_KNOWN in tool.ask(n, "-h")]:
        sys.exit(f"this git lacks {unknown}")
    with ThreadPoolExecutor(8) as pool:
        whole = before | {"s": [s for s in before["s"] if s["n"][0] not in GIT] + list(pool.map(lambda n: command((n,)), GIT))}
    looks(whole)
    return whole


def everywhere(node: dict) -> set[str]:
    """Marks the options that all subcommands have too (p) and takes them away there."""
    for sub in node.get("s", []):
        everywhere(sub)
    subs = node.get("s", [])
    for o in node.get("o", []) if subs else []:
        key = lambda x: (x["n"], bool(x.get("a")))
        if "--help" not in o["n"] and all(any(key(o) == key(x) for x in s.get("o", [])) for s in subs):
            o["p"] = 1
            for s in subs:
                s["o"] = [x for x in s["o"] if key(x) != key(o)]
                if not s["o"]:
                    del s["o"]


def merge(old: dict, new: dict, above: frozenset[str] = frozenset()) -> dict:
    """old, with what only new has. above: the options that already count here."""
    out = dict(old)
    have = above | {n for o in old.get("o", []) for n in o["n"]}
    options = [dict(o) for o in old.get("o", [])]
    for o in new.get("o", []):
        fresh = [n for n in o["n"] if n not in have]
        same = next((x for x in options if set(x["n"]) & set(o["n"])), None)
        if same:
            same["n"] = same["n"] + fresh
            if "a" not in same and "a" in o:   # takes a value by now
                same |= {k: o[k] for k in "aq" if k in o}
            if o.get("p"):
                same["p"] = 1
        elif len(fresh) == len(o["n"]):
            options.append(o)
    passed = above | {n for o in options if o.get("p") for n in o["n"]}
    subs = list(old.get("s", []))
    for s in new.get("s", []):
        at = next((i for i, x in enumerate(subs) if set(x["n"]) & set(s["n"])), None)
        if at is None:
            subs.append(s)
        else:
            subs[at] = merge(subs[at], s, passed)
    return out | ({"o": options} if options else {}) | ({"s": subs} if subs else {})


def tried(tool: Tool, node: dict, before: dict | None) -> tuple[dict, list[str]]:
    """node without what the tool refuses, and that. A list that we had gets nothing new where the tool can't be asked."""
    asks = list(spellings(node))
    had = {a[:2] for a in spellings(before)} if before else None
    paths = list(dict.fromkeys(p for p, _, _ in asks))
    with ThreadPoolExecutor(16) as pool:
        judges = dict(zip(paths, pool.map(lambda p: tool.refuses(p, "--qq-made-up"), paths)))
        gone = {a[:2] for a, no in zip(asks, pool.map(lambda a: judges[a[0]] and tool.refuses(*a), asks)) if no}
    if had is not None:
        gone |= {a[:2] for a in asks if not judges[a[0]] and a[:2] not in had}
    blind = [" ".join(p) or "itself" for p in paths if not judges[p]]
    if blind:
        print(f"  {tool.name}: {len(blind)} of {len(paths)} commands take a made-up option, not tried: {', '.join(blind[:8])}")

    def keep(n: dict, path: tuple[str, ...]) -> dict:
        options = [o | {"n": names} for o in n.get("o", []) if (names := [x for x in o["n"] if (path, x) not in gone])]
        subs = [keep(s, (*path, *s["n"][0].split())) for s in n.get("s", [])]
        return {k: v for k, v in (n | {"o": options, "s": subs}).items() if v}

    return keep(node, ()), sorted(" ".join((*p, n)) for p, n in gone)


def spellings(node: dict, path: tuple[str, ...] = ()):
    """(subcommands, option as it is written, whether it takes a value) for each."""
    for o in node.get("o", []):
        yield from ((path, name, bool(o.get("a"))) for name in o["n"])
    for s in node.get("s", []):
        yield from spellings(s, (*path, *s["n"][0].split()))


def wordless(node: dict) -> dict:
    return {k: [wordless(x) for x in v] if k in ("s", "o") else v for k, v in node.items() if k != "d"}


def count(node: dict) -> int:
    return sum(1 for _ in spellings(node))


def learn(tool: Tool, before: dict | None) -> tuple[dict, str]:
    if tool.name == "git" and before:
        node = git(tool, before)
        return node, f"git: {count(before)} -> {count(node)} options, {len(node['s'])} commands"
    new = walk(tool)
    if not new or not count(new):
        sys.exit(f"{tool.name} says nothing about itself: {tool.help(())[:200]!r}")
    new.pop("also")
    everywhere(new)
    first = (short(p) for p in re.split(r"\n\s*\n|\n(?=\w+:)", tool.help(())) if re.match(r"[A-Z][^:\n]* ", p) and not p.lower().startswith("usage"))
    new["d"] = ABOUT.get(tool.name) or next(first, tool.name)
    if any(re.fullmatch(r"-\w[\w-]+", n) for o in new.get("o", []) for n in o["n"]):
        new["w"] = 1
    if tool.name in NAMES_ONLY:
        new = wordless(new) | {"d": ABOUT[tool.name]}
    node, gone = tried(tool, merge(before, new) if before else new, before)
    return node, f"{tool.name}: {count(before) if before else 0} -> {count(node)} options, {len(gone)} refused {gone[:6]}"


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--from", dest="folders", action="append", default=[], type=lambda p: Path(p).resolve(strict=True))
    ask.add_argument("tools", nargs="+")
    args = ask.parse_args()
    if any(Path.home().is_relative_to(f) for f in args.folders):
        sys.exit("--from would show your whole home folder to the tools")
    if kept := KEEPS_FIG & set(args.tools):
        sys.exit(f"keeps its list from Fig: {', '.join(kept)}")
    with zipfile.ZipFile(fig.OUT) as z:
        lists = {name: json.loads(z.read(member)) for name, (member, _) in json.loads(z.read("index.json"))["tools"].items()}
        license_text = z.read("LICENSE").decode()
    with ThreadPoolExecutor(len(args.tools)) as pool:
        for name, (node, said) in zip(args.tools, pool.map(lambda n: learn(Tool(n, args.folders), lists.get(n)), args.tools)):
            print(said, flush=True)
            fig.check(node, set(lists) | set(args.tools))
            lists[name] = node
    fig.write(lists, license_text, source=f"@withfig/autocomplete {fig.VERSION}, and the --help of newer tools (NOTICE)")
    print(f"{fig.OUT}: {fig.OUT.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
