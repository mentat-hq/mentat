"""Options that make a harmless looking command start another program: `tar --to-command=CMD`, `go test -exec CMD`.

A rule for `tar` or `go test` was not a yes to those, so they ask again. An interpreter isn't here: a script that it is given
can do the same as `python3 -c`, and both stay in the sandbox."""
from __future__ import annotations

import re

from .cmdrules import started

# By program: its long options, and its short ones as letters. In a group of letters, the ones after the colon take the rest as their value.
_OPTIONS = {
    "tar": ("to-command checkpoint-action use-compress-program info-script new-volume-script rsh-command rmt-command", "IF:fCTXbgKNVHL"),
    "sort": ("compress-program", ":okStT"),
    "zip": ("unzip-command", ""),
    "man": ("pager html preprocessor", "PH:CRLmMSserEp"),
    "rsync": ("rsh rsync-path", "e:fBTM"),
    "scp": ("", "SFo:cDiJlPX"),
    "sftp": ("", "SFoD:BbcilJPRsX"),
    "wget": ("execute use-askpass", "e:oaiBtOTwQPUlADIXR"),
    "make": ("eval", "E:CfIjloW"),
    "nano": ("speller", "s:"),
    "vim": ("cmd", "cS:uiTwW"),
    "npm": ("script-shell node-options", ""),
    "pnpm": ("script-shell node-options shell-mode", ""),
    "cargo": ("config", ""),
    "node": ("eval print", "ep:rC"),
    "pylint": ("init-hook", ""),
    "tox": ("override", "x:ec"),
    "gcc": ("wrapper plugin specs", ""),
    "rustc": ("codegen", "C:"),
    "go": ("exec toolexec vettool", ""),
}
_OPTIONS |= {"gmake": _OPTIONS["make"], "g++": _OPTIONS["gcc"], "cc": _OPTIONS["gcc"]}
# These options belong to one word of git, and `-u` means something else in most.
_GIT = {"fetch": "upload-pack", "pull": "upload-pack exec", "clone": "upload-pack config", "ls-remote": "upload-pack exec", "push": "receive-pack exec",
        "rebase": "exec", "difftool": "extcmd", "grep": "open-files-in-pager", "archive": "exec"}
_GIT_SHORT = {"clone": "uc:bjo", "rebase": "x:sXC", "difftool": "x:t", "grep": "O:efmABC"}
_ONE_DASH = frozenset("go gcc g++ cc".split())  # their long options take one dash too
_ENDS = frozenset("cargo npm pnpm node".split())  # what follows -- goes to another program
# What nearly everyone gives to such an option: it starts nothing that the person didn't name.
_KNOWN = {"tar": re.compile(r"(?:gzip|pigz|p?bzip2|lbzip2|xz|pixz|zstd(?:mt)?|lz4|lzma|lzip|lzop|brotli)(?: +-[\w=-]+)*"), "man": re.compile("cat|less|more"),
          "wget": re.compile(r"robots=\w+"), "rsync": re.compile(r"(?:/usr/bin/)?ssh((?:\s+(?:-[46CqTvx]+|-p\s*\d+|-[il]\s*[\w./~@-]+|-o\s*[^\s'\"]+))*)\s*")}

_SED_FLAGS, _SED_LINE = re.compile(r"[gpiIMm0-9]*"), re.compile(r"(?:\\.|[^\\\n])*", re.S)
_BRACKET = re.compile(r"\[\^?\]?(?:\[([:.=]).*?\1\]|[^\]])*?\]", re.S)
_SED_ALONE = frozenset("dDgGhHnNpPxzF={}lqQ")


def _sed_reads(script: str, brackets: bool) -> str:
    """"" when every command of the sed script is known and starts nothing, "runs" for `e` or the flag `e` of s///, "?" for what
    can't be read. `brackets`: a / in [^/] doesn't end the pattern, as in GNU's sed."""
    i, n = 0, len(script)

    def text(end: str, pattern: bool) -> bool:  # from after one delimiter to after the next
        nonlocal i
        while i < n:
            ch = script[i]
            if ch == "\\":
                i += 2
            elif ch == end:
                i += 1
                return True
            elif ch == "[" and pattern and brackets:
                if not (m := _BRACKET.match(script, i)):
                    return False
                i = m.end()
            else:
                i += 1
        return False

    while True:
        while i < n and (script[i].isspace() or script[i] in ";,!$+~" or script[i].isdigit()):  # also an address
            i += 1
        if i >= n:
            return ""
        ch, i = script[i], i + 1
        if ch in "/\\":  # an address: /x/ or \,x,
            if ch == "\\":
                ch, i = script[i:i + 1], i + 1
            if not ch or not text(ch, True):
                return "?"
            while script[i:i + 1] in ("I", "M"):
                i += 1
        elif ch in "sy":
            end, i = script[i:i + 1], i + 1
            if not end or end in "\\\n" or not text(end, ch == "s") or not text(end, False):
                return "?"
            i = _SED_FLAGS.match(script, i).end() if ch == "s" else i
            if script[i:i + 1] == "w":
                i = (script.find("\n", i) + 1) or n
                continue
            if script[i:i + 1] == "e":
                return "runs"
            if i < n and script[i] not in ";}#\n \t":
                return "?"
        elif ch in "rRwW#":  # a file's name or a comment
            i = (script.find("\n", i) + 1) or n
        elif ch in "aic":  # text, also over a line's end after a backslash
            i = _SED_LINE.match(script, i).end()
            if script[i:] == "\\":  # `$a\` adds a last new line
                return ""
        elif ch in "btT:":
            while i < n and script[i] in " \t":
                i += 1
            while i < n and script[i] not in ";} \t\n":
                i += 1
        elif ch == "e":
            return "runs"
        elif ch not in _SED_ALONE:
            return "?"


def _sed_runs(w: list[str]) -> bool:
    """Does a script in this sed command start a program, or can't it be read?"""
    scripts, files, given, i = [], [], False, 1
    while i < len(w):
        x, after = w[i], w[i + 1] if i + 1 < len(w) else ""
        i += 1
        if x == "--":
            files += w[i:]
            break
        if x.startswith("--"):
            name, eq, value = x[2:].partition("=")
            if name and "expression".startswith(name) or name and "file".startswith(name):
                given, i = True, i if eq else i + 1
                scripts += [value if eq else after] if name[0] == "e" else []
            elif "line-length".startswith(name) and not eq and name != "l":
                i += 1
        elif x.startswith("-") and len(x) > 1:
            for at, ch in enumerate(x[1:], 2):
                if ch in "efl":
                    scripts += [x[at:] or after] if ch == "e" else []
                    given, i = given or ch != "l", i if x[at:] else i + 1
                if ch in "efli":
                    break
        else:
            files.append(x)
    script = "\n".join(scripts if given else files[:1])
    return bool(_sed_reads(script, True)) or _sed_reads(script, False) == "runs"


def _given(w: list[str], longs: list[str], shorts: str, one_dash: bool) -> list[tuple[str, str]]:
    """The named options in these words, each with its value. A long one may be cut short (`--to-com`)."""
    out = []
    takes, _, others = shorts.partition(":")
    for i, x in enumerate(w[1:], 1):
        after = w[i + 1] if i + 1 < len(w) else ""
        name, eq, value = x.partition("=")
        if x.startswith("--") or one_dash and x.startswith("-"):
            cut = name.lstrip("-")
            if cut and cut != "checkpoint" and any(o.startswith(cut) if not one_dash else o == cut or cut.startswith("fplugin") for o in longs):
                out.append((cut, value if eq else after))
        elif x.startswith("-") or w[0] == "tar" and i == 1:
            for at, ch in enumerate(letters := x.lstrip("-")):
                if ch in takes:
                    out.append((ch, letters[at + 1:] or after if x.startswith("-") else "?"))  # old `tar xfI a.tar CMD`
                if ch in takes + others and x.startswith("-"):
                    break
    return out


def starts_program(words: list[str]) -> bool:
    """Does an option of this command name another program to start?"""
    w = started(words)
    if not w:
        return False
    w = [w[0].rsplit("/", 1)[-1], *w[1:]]
    prog = w[0]
    if prog in _ENDS and "--" in w:
        w = w[:w.index("--")]
    if prog == "git" and len(w) > 1:
        return bool(_given(w[1:], _GIT.get(w[1], "").split(), _GIT_SHORT.get(w[1], ""), False))
    if prog == "sed":
        return _sed_runs(w)
    if prog == "node" and not {"--test", "--check"} & {*w}:
        return False  # an interpreter: see above
    if prog == "node" and any("data:" in x for x in w) or prog in ("make", "gmake") and any(
            re.match(r"(?:SHELL|MAKEFLAGS|\.SHELLFLAGS)\s*[:+?!]*=|[^=]*=.*(?:\$\(|`|\$\{\w+[^\w}])", x) for x in w[1:]):
        return True
    if prog == "zip" and any(re.fullmatch(r"-\w*TT.*", x) for x in w):
        return True
    if prog in ("vim", "less") and any(x.startswith("+") and not re.fullmatch(r"\+(?:\d*|/[^|!]*|G|F)", x) for x in w[1:]):
        return True
    if prog not in _OPTIONS:
        return False
    longs, shorts = _OPTIONS[prog]
    return any(not _is_known(prog, name, value.strip()) for name, value in _given(w, longs.split(), shorts, prog in _ONE_DASH))


def _is_known(prog: str, name: str, value: str) -> bool:
    from .access import _SSH_PLAIN  # imports this module
    if name == "o":  # scp, sftp
        return bool(_SSH_PLAIN.fullmatch(value))
    if prog == "tar" and name not in ("I", "use-compress-program") or prog not in _KNOWN:
        return False
    m = _KNOWN[prog].fullmatch(value)
    return bool(m) and (prog != "rsync" or all(_SSH_PLAIN.fullmatch(x) for x in re.findall(r"\s-o\s*(\S+)", m[1])))
