"""gh's words as gh reads them: its two command words, and every option with its value. An option takes the next word as its value, whatever that looks like,
unless it is one of the few that take none. Also for typed.py, which runs alone: nothing of mentat's is imported here."""

# Options that take no value. One letter means different things to different commands
_ALONE = set("help version web editor draft fill fill-first fill-verbose no-maintainer-edit dry-run yes edit-last delete-last create-if-none remove-milestone undo approve request-changes delete-branch merge "
             "squash rebase auto admin disable-auto prerelease generate-notes latest verify-tag fail-on-no-commits notes-from-tag cleanup-tag clobber public include paginate slurp silent verbose comments "
             "name-only patch watch required fail-fast log log-failed exit-status compact all show-token active secure force".split())
_LETTERS = {"issue create": "ew", "issue comment": "ew", "issue view": "cw", "issue list": "w", "pr create": "defw", "pr comment": "ew", "pr review": "acr", "pr close": "d", "pr merge": "dmrs",
            "pr view": "cw", "pr list": "dw", "pr status": "cw", "pr checks": "w", "pr diff": "w", "release create": "dp", "release view": "w", "repo view": "w", "run list": "a", "run view": "vw",
            "label list": "w", "label create": "f", "gist create": "pw", "gist view": "rw", "auth status": "at", "api": "i"}
_ONE_WORD = {"api", "browse", "status", "version", "help", "completion"}  # commands with no second word


def read(words: list[str]) -> tuple[list[str], list[tuple[str, str, int, int]]]:
    """`words` come after `gh`. First the command's words with all others that are no option, then the options: name, value, the place of its word, and how many words it is."""
    command, at, left = [], [], 0
    while left < len(words) and len(command) < 2 and words[left] != "--":  # until gh knows its command, an option takes the next word unless it is --help or has a =
        w = words[left]
        if not w:  # gh passes over it here
            pass
        elif not w.startswith("-"):
            command.append("create" if command and w == "new" else w)
            at.append(left)
            if command[0] in _ONE_WORD:
                break
        elif "=" not in w and (len(w) == 2 or w.startswith("--")) and w not in ("--help", "--version"):
            left += 1
        left += 1
    name = " ".join(command)
    letters, alone = _LETTERS.get(name, "") + "h", _ALONE | ({"comment"} if name == "pr review" else set())
    names, options, i = [*command], [], 0
    while i < len(words):
        w, start, i = words[i], i, i + 1
        if start in at:
            continue
        if w == "--":
            names += [x for n, x in enumerate(words[i:], i) if n not in at]
            break
        if not w.startswith("-") or w == "-":
            names.append(w)
            continue
        if w.startswith("--"):
            option, is_, value = w.partition("=")
            found = [(option, value, bool(is_) or option[2:] in alone)]
        else:
            found, rest = [], w[1:]
            while rest:
                letter, rest = rest[0], rest[1:]
                if rest.startswith("=") or rest and letter not in letters:
                    found.append((f"-{letter}", rest.removeprefix("="), True))
                    break
                found.append((f"-{letter}", "", letter in letters))
        for option, value, whole in found:
            if not whole:  # the last one: its value is the next word
                value = next((words[n] for n in range(i, len(words)) if n not in at), "")
                i = next((n for n in range(i, len(words)) if n not in at), len(words)) + 1
            options.append((option, value, start, i - start))
    return names, options


def values(options: list[tuple[str, str, int, int]], *names: str) -> list[str]:
    return [value for name, value, *_ in options if name in names]


def on(options: list[tuple[str, str, int, int]], *names: str) -> bool:
    """Whether one of these options, which take no value, is set: --draft=false isn't."""
    return any(value.lower() not in ("false", "f", "0") for value in values(options, *names))
