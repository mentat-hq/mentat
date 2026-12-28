"""Which commands on another machine only look, so they run there without a card: programs that have no option to write a
file or run something, and others with the options listed here. Everything else asks, also what isn't known."""
from __future__ import annotations

import fnmatch
import posixpath
import re

_HARMLESS = re.compile(r"(?:[12]?>[ \t]*/dev/null|[12]?>&[12])(?=[\s|&;]|$)")   # the only redirects that write no file
_SEPARATE = ("|", "||", "&&", ";")


class Word(str):
    """A word as the program gets it. `glob`: with the wildcards that the shell fills in, for fnmatch, or ""."""
    glob = ""


def split(command: str) -> list[list[Word]] | None:
    """The simple commands of a pipe or && / || / ; chain, or None when the shell does more with the text: writes a file,
    runs a command inside it, fills in a variable or braces, goes on in the background, spans lines."""
    if re.search(r"[\n\r\0]", command):
        return None
    out: list[list[Word]] = [[]]
    op = ""
    said = pattern = None   # the word so far, None between words
    i, end = 0, len(command)
    while i <= end:
        c = command[i:i + 1]
        if c in (" ", "\t", "", "|", "&", ";", "<", ">"):
            if c in ("<", ">") and said is not None and said.isdigit():
                return None   # `3>x`; the harmless ones are found where their word begins
            if said is not None:
                word = Word(said)
                word.glob = pattern if pattern != glob_of(said) and said != "[" else ""
                out[-1].append(word)
                said = pattern = None
            if m := _HARMLESS.match(command, i):
                i = m.end()
                continue
            if m := re.compile(r"[|&;<>]+").match(command, i):
                if (op := m[0]) not in _SEPARATE:
                    return None
                out.append([])
            i = m.end() if m else i + 1
            continue
        if said is None:
            if m := _HARMLESS.match(command, i):
                i = m.end()
                continue
            if c == "#":
                return None
            said = pattern = ""
        quoted = c
        if c == "'":
            if (to := command.find("'", i + 1)) < 0:
                return None
            quoted, i = command[i + 1:to], to
        elif c == '"':
            m = re.compile(r'"((?:[^"\\]|\\.)*)"', re.S).match(command, i)
            if not m or re.search(r"(?<!\\)(?:\\\\)*(?:`|\$[\w({\[@*#?$!-])", m[1]):
                return None
            quoted, i = re.sub(r'\\([$`"\\])', r"\1", m[1]), m.end() - 1
        elif c == "\\":
            i += 1
            quoted = command[i:i + 1]
            if not quoted:
                return None
        elif c in "*?[":
            said, pattern, i = said + c, pattern + c, i + 1
            continue
        elif m := re.compile(r"\$(?:HOME\b|\{HOME\})").match(command, i):
            quoted, i = "~", m.end() - 1
        elif c in "`(){}" or c == "$" and re.match(r"[\w({\[@*#?$!'\"-]", command[i + 1:i + 2]):
            return None
        said, pattern, i = said + quoted, pattern + glob_of(quoted), i + 1
    if len(out) > 1 and not out[-1] and op == ";":
        out.pop()   # `uptime;`
    return out if all(out) else None


def glob_of(text: str) -> str:
    """The pattern that matches this text only."""
    return re.sub(r"([*?[])", r"[\1]", text)


# No option of these writes a file or runs a program that the caller names. (The shell's own printf, test and type too.)
_ANY = frozenset("""
cat head ls ll stat wc grep egrep fgrep zgrep zcat du df free uptime uname whoami id groups ps pgrep pstree netstat lsblk
findmnt which type echo printf cut tr column nl md5sum sha256sum readlink realpath dirname basename lscpu lsusb lspci last
w who getent dig host nslookup true test [ sleep vmstat iostat jq diff cmp nproc ping""".split())

# What others may be given: letters (`n:` takes a value, `I?` only one that is attached), long names (`x=` takes a value,
# `x=?` only an attached one), and `|N`: at most N words that are no option. An option in no row asks, as does a shortened one.
_ROWS = {
    "sort": "bdfghiMnRrsuVcCmzk:t:S: reverse numeric-sort human-numeric-sort general-numeric-sort version-sort month-sort unique stable ignore-case key= field-separator=",
    "uniq": "cdDiuzf:s:w: count repeated unique ignore-case skip-fields= skip-chars= |1",
    "tail": "n:c:qvz0123456789 lines= bytes= quiet verbose",
    "file": "bihLkNr brief mime mime-type mime-encoding dereference",
    "tree": "adfpshugDFvtcrnNCAxiL:P:I: du si dirsfirst prune noreport",
    "blkid": "kilpUo:s:t:L: output= match-tag= match-token=",
    "date": "uRI?d:r: utc universal date= reference= iso-8601=? rfc-3339= rfc-email",
    "dmesg": "TtHkurxLPedl:f: ctime human kernel userspace decode notime reltime color=? nopager level= facility= since= until=",
    "sensors": "ufAj",
    "lsof": "nPltUaRNi?p:u:c:F?",
    "top": "bHci1n:p:u:o:w? |0",
    "ss": "tulnapeoismrxw460HOZf: tcp udp listening numeric processes all summary extended info memory options unix raw resolve ipv4 ipv6 no-header oneline family=",
    "nvidia-smi": "qLxd:i: query list-gpus display= id= format= query-gpu= query-compute-apps= |0",
    "hostname": "fiIsdA |0",
    "mount": "|0",
    "crontab": "lu: |0",
    "journalctl": "kberxaqm0123456789n:u:p:o:S:U:t:g:N:F: no-pager pager-end no-full full no-tail no-hostname all quiet utc catalog reverse dmesg user system merge disk-usage list-boots boot=? unit= user-unit= since= until= priority= output= lines= grep= identifier= case-sensitive=? field=",
    "timedatectl": "|1 status show",
    "hostnamectl": "|1 status show",
    "systemctl": "",
    **{f"systemctl {x}": "altqrn:p:t:o:P: no-pager all full plain no-legend quiet value recursive reverse before after with-dependencies user system failed show-types type= state= property= lines= output=" for x in (
        "status is-active is-enabled is-failed is-system-running list-units list-unit-files list-timers list-sockets list-dependencies list-jobs show cat get-default".split())},
    "ip": "",
    "git status": "sbuvz short branch long show-stash porcelain=? untracked-files=? ignored=?",
    **{f"git {x}": "pnzisuwbqMCRtcm0123456789n:U:L:S:G: oneline graph all decorate=? no-decorate stat=? shortstat numstat name-only name-status summary patch no-patch reverse merges no-merges first-parent follow since= until= after= before= author= grep= format= pretty=? abbrev-commit max-count= date= cached staged color=? no-color word-diff=? ignore-all-space ignore-space-change tags=? branches=? remotes=? no-ext-diff no-textconv" for x in ("log", "show", "diff")},
    "git branch": "arv show-current all remotes verbose merged=? no-merged=? contains=? sort= |0",
    "git remote": "v verbose |0",
    "git describe": " tags always long",
    "git rev-parse": " short=? abbrev-ref=? verify quiet show-toplevel git-dir is-inside-work-tree",
    **{f"docker {x}": row for x, row in {
        "ps": "aqnlsf:n: all quiet no-trunc latest size last= filter= format= |0", "logs": "tn: tail= since= until= timestamps details",
        "images": "aqf: all quiet no-trunc digests tree filter= format=", "stats": "a all no-stream no-trunc format=", "version": "f: format= |0",
        "info": "f: format= |0", "top": "", "port": "", "diff": "", "events": "f: since= until= filter= format= |0"}.items()},
    **{f"docker compose {x}": row for x, row in {
        "ps": "aq all quiet services no-trunc orphans=? status= filter= format=", "logs": "tn: tail= since= until= timestamps no-color no-log-prefix",
        "images": "q quiet format=", "top": "", "version": "f: short format= |0", "ls": "aq all quiet filter= format= |0"}.items()},
    "zpool status": "xvPLDpsTt", "zpool list": "vHpPLo: ", "zpool iostat": "vylHpPL", "zpool get": "Hpo:",
    "zfs list": "rHpd:t:o:s:S:", "zfs get": "rHpd:t:o:s:",
    **{f"apt {x}": "a installed upgradable upgradeable all-versions names-only" for x in ("list", "show", "policy", "search")},
    "dpkg": "lsLS list status listfiles search",
    "rpm": "qailfRcd all info list last changelog requires",
    **{f"tmux {x}": row for x, row in {"ls": "", "list-sessions": "", "list-windows": "at:", "has-session": "t:", "capture-pane": "pJeNt:S:E:"}.items()},
    **{f"kubectl {x}": "An:o:l:L:c:p all-namespaces all-containers show-labels no-headers previous timestamps short namespace= output= selector= label-columns= sort-by= field-selector= context= container= tail= since= containers" for x in (
        "get", "describe", "logs", "top", "version")},
}
# What may stand before the subcommand. For docker nothing: `--host` and `--config` lead elsewhere.
_BEFORE = {"systemctl": _ROWS["systemctl status"], "git": "C: no-pager", "docker compose": "f:p: file= project-name= profile=", "tmux": "", "kubectl": "n: namespace= context="}
_WITH_SUB = {k.rpartition(" ")[0] for k in _ROWS if " " in k}
_MUST = {"top": "b", "ping": "c", "crontab": "l", "dpkg": "lsLS", "rpm": "q", "tmux capture-pane": "p"}   # without one of these it does something else
_FIND = frozenset("""name iname path ipath wholename regex iregex regextype type size mtime mmin atime amin ctime cmin newer newermt
anewer cnewer user group uid gid nouser nogroup perm links inum samefile empty readable writable executable maxdepth mindepth xdev mount
daystart depth follow print print0 printf ls prune quit true false o or a and not H L P""".split())
_ADDRESS = r"(?:\d+|\$|/(?:[^/\\]|\\.)*/)"
_SED = re.compile(rf"(?:{_ADDRESS}(?:,[+~]?{_ADDRESS})?)?\s*!?[pdq=](?:\s*;\s*(?:{_ADDRESS}(?:,[+~]?{_ADDRESS})?)?\s*!?[pdq=])*;?"
                  r"|(?:\d+(?:,\d+)?|\$)?s([/|,#:])(?:(?!\1)[^\\\n]|\\.)*\1(?:(?!\1)[^\\\n]|\\.)*\1[gpiI0-9]*")
_IP = re.compile(r"-(?:br|brief|4|6|s|stats|c|color|o|oneline|j|json|d|details|p|pretty)")


def _options(args: list[Word], row: str, stop: bool = False) -> tuple[list[Word], str, int] | None:
    """The words that are no option, the letters used, and how many words were read (`stop`: up to the first that is no
    option). None: an option that `row` doesn't list."""
    letters, _, names = row.partition(" ") if row[:1] != "|" else ("", "", row)
    takes = {m[1]: m[2] for m in re.finditer(r"(.)([:?]?)", letters)}
    longs = {n.partition("=")[0]: n.partition("=")[2] if "=" in n else None for n in names.split() if n[0] != "|"}
    words, used, i = [], "", 0
    while i < len(args):
        a = args[i]
        i += 1
        if a == "--":
            return None if stop else (words + args[i:], used, len(args))
        if len(a) < 2 or a[0] != "-":
            if stop:
                return words, used, i - 1
            words.append(a)
            continue
        value = False   # does the next word belong to it
        if a.startswith("--"):
            name, eq, _ = a[2:].partition("=")
            if name not in longs or eq and longs[name] is None:
                return None
            used += name[0]
            value = longs[name] == "" and not eq
        else:
            for at, c in enumerate(a[1:], 2):
                if c not in takes:
                    return None
                used += c
                if takes[c]:
                    value = takes[c] == ":" and at == len(a)
                    break
        if value:
            if i >= len(args) or re.match(r"-(?!\d+\w*$|$)", args[i]):
                return None   # not a value, or one that may be an option after all
            i += 1
    return words, used, i


def _without_sudo(words: list[Word]) -> list[Word]:
    """[] when sudo is given more than whose rights to use."""
    if words[0] != "sudo":
        return words
    got = _options(words[1:], "nu:g:", stop=True)
    return words[1 + got[2]:] if got else []


def _only_looks(words: list[Word]) -> bool:
    words = _without_sudo(words)
    if not words:
        return False
    folder, _, prog = words[0].rpartition("/")
    if folder not in ("", "/bin", "/usr/bin", "/sbin", "/usr/sbin") or words[0].glob:
        return False
    args = words[1:]
    if any(a.glob and a.glob[0] in "*?[" for a in args) and prog not in _ANY:
        return False   # a file named like an option could fill it in
    if prog == "find":
        return all(a[1:] in _FIND or re.match(r"-\d", a) for a in args if a[:1] == "-")
    if prog == "sed":
        got = _options(args, "nEr quiet regexp-extended")
        return bool(got and got[0] and not got[0][0].glob and _SED.fullmatch(got[0][0]))
    if prog == "service":
        return len(args) == 2 and args[1] == "status" and args[0][:1] != "-" or args == ["--status-all"]
    if prog == "ip":
        rest = [a for a in args if not _IP.fullmatch(a)]
        return not any(a[:1] == "-" for a in rest) and (not rest or rest[0] in (
            "a", "addr", "address", "r", "route", "l", "link", "n", "neigh", "rule") and (
            len(rest) == 1 or rest[1] in ("show", "list", "ls", "get") or rest[1] == "s" and rest[0][0] != "l"))   # `ip link s` sets
    prog = "docker" if prog == "podman" else prog
    if args == ["--version"]:
        return prog in _ANY or prog in _ROWS or prog in _WITH_SUB
    if prog in _ANY:
        return prog not in _MUST or any(re.match(rf"-\w*[{_MUST[prog]}]", a) for a in args)
    if prog == "systemctl" and not (got := _options(args, _BEFORE[prog]) or ([""],))[0]:
        return True   # the list of units
    while prog in _WITH_SUB:
        got = _options(args, _BEFORE.get(prog, ""), stop=True)
        if not got or got[2] == len(args):
            return False
        prog, args = f"{prog} {args[got[2]]}", args[got[2] + 1:]
    if (row := _ROWS.get(prog)) is None:
        return False
    row, _, most = row.partition("|")
    got = _options(args, row)
    if not got or prog in _MUST and not set(_MUST[prog]) & set(got[1]):
        return False
    rest = got[0]
    if prog == "date":
        return all(a[:1] == "+" for a in rest)
    if prog.startswith("tmux "):
        return not any(a.endswith(";") for a in args)   # tmux's own chain of commands
    if prog in ("timedatectl", "hostnamectl"):
        return not rest or rest in (["status"], ["show"])
    return not most or len(rest) <= int(most.split()[0]) and not any(a.glob for a in rest)   # which may be several


def not_just_looking(command: str) -> str:
    """The part of the command that may do more than look, "" when there is none."""
    if (cmds := split(command)) is None:
        return command.strip()
    return next((" ".join(c) for c in cmds if not _only_looks(c)), "")


# ---------- credentials that the command's plain text doesn't show ----------

_NAMES = (".ssh", ".aws", ".gnupg", ".kube", ".azure", ".docker", ".password-store", ".env", ".envrc", ".netrc", ".git-credentials", ".pgpass",
          ".pypirc", ".npmrc", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "authorized_keys", "server.pem", "server.key", "server.p12", "server.pfx", "environ")
_PATHS = ("/etc/shadow", "/etc/gshadow", "/etc/sudoers", "/etc/ssh/ssh_host_rsa_key", "/etc/ssh/ssh_host_ed25519_key")
_NAMES_ONLY = ("ls", "ll", "du", "stat", "find", "df", "test", "[", "file", "readlink", "realpath", "dirname", "basename", "echo", "tree", "which")
_OPEN = re.compile(r"/(?:var/log|sys)/")
_PRIVATE = re.compile(r"~|/root/|/home/|/etc/(?:ssl|ssh|pki|letsencrypt)/|/etc/[*]|(?!/)")   # where a bare * may well be a key
_WIDE = re.compile(r"\.|/|~\w*|/etc|/root|/home(?:/[^/]+)?|/proc/[^/]+/(?:cwd|root)")


def names_secret(command: str, plain) -> bool:
    """Would it show credentials? `plain` tells for a path as it is written; here is what the shell makes of the words."""
    for words in split(command) or []:
        words = _without_sudo(words) or words
        prog = words[0].rpartition("/")[2] if words else ""
        args = words[1:]
        if any(map(plain, args)) or any(re.search(r"/proc/.*/environ\b", w) for w in args):
            return True
        if prog not in _NAMES_ONLY and any(_fits(w.glob) for w in args if w.glob):
            return True
        if prog in ("grep", "egrep", "fgrep", "diff", "zgrep") and _recursive(args):
            rest = [a for a in args if a[:1] != "-" or a == "-"]
            if any(a.glob or ".." in a.split("/") for a in rest):
                return True
            if prog != "diff" and len(rest) < 2 or any(_WIDE.fullmatch(posixpath.normpath(a)) for a in (rest if prog == "diff" else rest[1:] or rest)):
                return True
        if prog == "getent" and {"shadow", "gshadow"} & set(args) or prog == "jq" and any(re.search(r"\benv\b|\$ENV", a) for a in args):
            return True
        if prog == "ps" and any(re.fullmatch(r"[A-Za-z]*e[A-Za-z]*", a) and not re.fullmatch(r"-\w*[CuUpoOGgtqs]|\w*[oOpUtk]", before)
                                for before, a in zip(["", *args], args)):   # shows the variables of programs; not `ps -u peter`
            return True
        if prog == "kubectl" and any(re.search(r"(?:^|,)secrets?\b", a, re.I) for a in args) and "describe" not in args:
            return True
    return False


def _fits(pattern: str) -> bool:
    """Can the shell fill in the name of a credential here?"""
    if ".." in pattern.split("/"):
        return True
    pattern = re.sub(r"\[[!^]?\]?(?:\[:\w+:\]|[^\]])*\]", "?", re.sub(r"/(?:\.?/)+", "/", pattern))   # [^a] and [[:alpha:]]: any one
    if any(pattern.count("/") == p.count("/") and all(map(fnmatch.fnmatchcase, p.split("/"), pattern.split("/"))) for p in _PATHS):
        return True
    if _OPEN.match(pattern):
        return False
    *folders, last = pattern.split("/")
    hidden = [part for part in (*folders, last) if part[:1] in (".", "?") and re.search(r"[*?[]", part)]   # a * leaves out .names, and so does a ?, but not every shell's [.]
    if any(fnmatch.fnmatchcase(n, part) for n in _NAMES if n[0] == "." for part in hidden):
        return True
    return bool(re.search(r"[*?[]", last)) and (last != "*" or bool(_PRIVATE.match(pattern))) and any(
        fnmatch.fnmatchcase(n, last) for n in _NAMES if n[0] != ".")


def _recursive(args: list[Word]) -> bool:
    return any(a.startswith(("--r", "--de", "--di")) and not a.startswith("--reg") or re.match(r"-[^-efmABCDd]*[rR]|-\w*d", a) for a in args)
