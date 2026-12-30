"""Tab for `mentat` in the person's own bash, zsh and fish: its commands, their options and the values these take.

The lists come from the parser and are written into the shell's own file, so that Tab never waits for Python. Setup and every
update write them anew. bash and fish read their file by themselves, zsh needs a line in ~/.zshrc, which only setup adds.

A list is found by the words before the cursor: "engine" what follows it, "sietch sites" what follows both, "engine -" its options,
"setup --tier" the values of that option. The chat has no word of its own: "chat -".
"""
from __future__ import annotations

import argparse
import os
import shlex
import shutil
from pathlib import Path

from . import settings, starter

MARK = "# Made by mentat, which writes it anew with every update"
FILES, FOLDERS = "<files>", "<folders>"
_FOLDER, _FILE = ("dir", "read_dir", "hands_off"), ("file", "source")
BASH_READS = Path("/usr/share/bash-completion/bash_completion")  # without that package bash never looks for our file
_ONLY = {"sietch sites": ("list", "add", "remove"), "sietch trust": ("on", "off")}  # the parser has one list for both


def table(parser: argparse.ArgumentParser) -> dict[str, list[tuple[str, str]]]:
    """{the words before the cursor: [(a word that fits, what it does)]}"""
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    chat = next(name for name, p in sub.choices.items() if p is parser.chat)
    out = {"": [(c.dest, c.help) for c in sub._choices_actions if c.help != argparse.SUPPRESS]}
    for name, p in sub.choices.items():
        name = "chat" if name == chat else name
        options = out[f"{name} -"] = []
        if name != "chat":
            out[name] = []
        for a in p._actions:
            if a.help == argparse.SUPPRESS:
                continue
            values = [(str(c), "") for c in a.choices or ()] or [(FOLDERS, "")] * (a.dest in _FOLDER) or [(FILES, "")] * (a.dest in _FILE)
            if a.option_strings:
                options += [(o, a.help or "") for o in a.option_strings if o.startswith("--")]
                if a.nargs is None:  # it takes a value
                    out |= {f"{name} {o}": values for o in a.option_strings}
            elif name != "chat":
                out[name] = out[name] or values  # the first one's; the others are below
    out["chat -"].append(("--version", "show which mentat this is"))
    out |= {words: [(v, "") for v in values] for words, values in _ONLY.items()}
    out["config"] = [(s.key, s.about) for s in settings.TABLE.values()]
    out["config -"] += [("--reset", "back to its default"), ("--remove", f"with {settings.ALLOW}: take one away")]
    for s in settings.TABLE.values():
        out[f"config {s.key}"] = [(v, "") for v in s.choices or (("on", "off") if isinstance(s.default, bool) else ())]
    return out


def _posix(lists: dict, line) -> str:
    """The lists as a function of bash and zsh, which fails for words that it doesn't know."""
    return "__mentat_next() {\n    case $1 in\n" + "".join(
        f"        {shlex.quote(words)}) " + (f"printf '%s\\n' {' '.join(shlex.quote(line(*x)) for x in fits)} ;;\n" if fits else ";;\n")
        for words, fits in lists.items()) + "        *) return 1 ;;\n    esac\n}\n"


# Which list: the loop goes over the words before the cursor, where the value of an option is no word of its own.
_WHICH = """\
    for ((i = FIRST; i < LAST; i++)); do
        w=${WORDS[i]}
        if [[ -n $opt ]]; then
            opt=
        elif [[ $w == -* ]]; then
            at=${at:-chat}
            if __mentat_next "${at%% *} $w" >/dev/null; then opt=$w; fi
        else
            at=${at:+$at }$w
        fi
    done
    if [[ -n $opt ]]; then
        key="${at%% *} $opt"
    elif [[ $cur == -* ]]; then
        at=${at:-chat} key="${at%% *} -"
    else
        key=$at
        if ! __mentat_next "${at%% *}" >/dev/null; then files=1; fi  # a task for the chat, in the person's own words
    fi
"""


def _which(first: str, last: str, words: str) -> str:
    return _WHICH.replace("FIRST", first).replace("LAST", last).replace("WORDS", words)


def bash(lists: dict) -> str:
    return f"""{MARK}
{_posix(lists, lambda word, _: word)}
_mentat() {{
    local cur=${{COMP_WORDS[COMP_CWORD]}} at= opt= key= files= w i
    COMPREPLY=()
{_which("1", "COMP_CWORD", "COMP_WORDS")}
    while IFS= read -r w; do
        case $w in
            '{FILES}') files=1 ;;
            '{FOLDERS}') compopt -o filenames; mapfile -t COMPREPLY < <(compgen -d -- "$cur"); return ;;
            "$cur"*) printf -v w %q "$w"; COMPREPLY+=("$w") ;;
        esac
    done < <(__mentat_next "$key")
    if [[ -n $files || -z $at && ${{#COMPREPLY[@]}} == 0 ]]; then
        compopt -o filenames
        mapfile -t COMPREPLY < <(compgen -f -- "$cur")
    fi
}}
complete -F _mentat mentat
"""


def zsh(lists: dict) -> str:
    def line(word: str, about: str) -> str:
        return word.replace(":", "\\:") + (f":{about}" if about else "")
    return f"""{MARK}
{_posix(lists, line)}
_mentat() {{
    local cur=${{words[CURRENT]}} at= opt= key= files= w i
    local -a fits
{_which("2", "CURRENT", "words")}
    fits=("${{(@f)$(__mentat_next "$key")}}")
    case ${{fits[1]}} in
        '{FOLDERS}') _files -/ ;;
        '{FILES}') _files ;;
        '') if [[ -n $files ]]; then _files; fi ;;
        *) _describe mentat fits || {{ [[ -z $at ]] && _files }} ;;
    esac
}}
if (( $+functions[compdef] )); then compdef _mentat mentat; fi
"""


def fish(lists: dict) -> str:
    def quote(text: str) -> str:
        return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"
    cases = "".join(f"        case {quote(words)}\n" + (f"            printf '%s\\n' {' '.join(quote(w + (chr(9) + d if d else '')) for w, d in fits)}\n" if fits else "")
                    for words, fits in lists.items())
    return f"""{MARK}
function __mentat_next
    switch "$argv[1]"
{cases}        case '*'
            return 1
    end
end

function __mentat_tab
    set -l at
    set -l opt
    set -l files
    set -l key
    set -l cur (commandline -ct)
    set -l before (commandline -opc)
    for w in $before[2..-1]
        if test -n "$opt"
            set opt
        else if string match -q -- '-*' $w
            test -n "$at"; or set at chat
            __mentat_next "$at[1] $w" >/dev/null; and set opt $w
        else
            set -a at $w
        end
    end
    if test -n "$opt"
        set key "$at[1] $opt"
    else if string match -q -- '-*' $cur
        test -n "$at"; or set at chat
        set key "$at[1] -"
    else
        set key "$at"
        __mentat_next "$at[1]" >/dev/null; or set files 1
    end
    set -l fits (__mentat_next $key)
    if test -z "$key"; and not string match -q -- "$cur*" $fits
        set files 1
    end
    if test "$fits[1]" = '{FOLDERS}'
        __fish_complete_directories $cur ''
    else if test -n "$files" -o "$fits[1]" = '{FILES}'
        __fish_complete_path $cur
    else if test -n "$fits"
        printf '%s\\n' $fits
    end
end
complete -c mentat -f -a '(__mentat_tab)'
"""


def _files() -> dict[str, Path]:
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    own = os.environ.get("BASH_COMPLETION_USER_DIR")
    return {"bash": (Path(own) if own else starter._data() / "bash-completion") / "completions" / "mentat",
            "zsh": starter._data() / "mentat" / "tab.zsh",
            "fish": config / "fish" / "completions" / "mentat.fish"}


def _zshrc() -> Path:
    return Path(os.environ.get("ZDOTDIR") or Path.home()) / ".zshrc"


def _line() -> str:
    file = shlex.quote(str(_files()["zsh"]))
    return f"[ -r {file} ] && . {file}  # Tab for mentat"


def _ours(file: Path) -> bool:
    try:
        return file.read_text(encoding="utf-8").startswith(MARK)
    except (OSError, ValueError):
        return False


def install(parser: argparse.ArgumentParser, setup: bool) -> str:
    """Write the lists for the shells that are here. `setup`: also the line for zsh, since the person asked for a setup. Returns
    what to tell them, "" when there is nothing. An own file of theirs with that name stays."""
    if starter._sudo():
        return ""
    lists, on = table(parser), []
    for shell, make in {"bash": bash, "zsh": zsh, "fish": fish}.items():
        file = _files()[shell]
        if not shutil.which(shell) or file.exists() and not _ours(file):
            continue
        file.parent.mkdir(parents=True, exist_ok=True)
        starter._swap(file, make(lists).encode())
        if _in_zshrc(setup) if shell == "zsh" else shell != "bash" or BASH_READS.exists():
            on.append(shell)
    shell = Path(os.environ.get("SHELL") or "").name
    return f"In a new terminal, Tab completes mentat's commands ({shell})" if shell in on else ""


def _in_zshrc(add: bool) -> bool:
    file, line = _zshrc(), _line().encode("utf-8", "surrogateescape")
    raw = file.read_bytes() if file.exists() else b""
    if any(x.removesuffix(b"\r") == line for x in raw.split(b"\n")):
        return True
    if not add or not file.exists():  # theirs may be elsewhere: ~/.zshenv can say so, which only zsh reads
        return False
    with file.open("ab") as f:  # at the end, after their own compinit
        f.write((b"" if not raw or raw.endswith(b"\n") else b"\n") + line + b"\n")
    return True


def remove() -> list[str]:
    """Take the files and the line away. Returns what went."""
    gone = [str(file) for file in _files().values() if _ours(file)]
    for file in gone:
        Path(file).unlink()
    file, line = _zshrc(), _line().encode("utf-8", "surrogateescape")
    if file.exists():
        with file.open("rb") as f:
            lines = f.readlines()
        kept = [x for x in lines if x.removesuffix(b"\n").removesuffix(b"\r") != line]
        if len(kept) != len(lines):
            file.write_bytes(b"".join(kept))  # in place: it may be a link to their dotfiles
            gone.append(f"mentat's line in {file}")
    return gone
