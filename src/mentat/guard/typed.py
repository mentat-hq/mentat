"""`git fetch`, `git pull` and `git push` in the page's terminal, started by `git` beside this file. It runs in the sandbox: mentat (typedgit.py) downloads
what is new with the person's sign-in, then git itself fetches from that copy here, by way of `git-remote-mentat`."""
import fnmatch
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(HERE)  # python -I leaves it out
import ghwords  # noqa: E402
OWN = "for this, try it in your own terminal"
WITH_WORD = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env", "--attr-source"}
TAKES_WORD = {"-j", "--jobs", "-s", "--strategy", "-X", "--strategy-option", "-o", "--server-option", "--depth", "--negotiation-tip", "--refmap",
              "--shallow-since", "--shallow-exclude", "--deepen", "--upload-pack", "--filter", "--cleanup"}
NOT_HERE = re.compile(r"--(unshallow|deepen|update-shallow|upload-pack|stdin|multiple|refmap|git-dir|work-tree|bare|namespace)(=.*)?")
PUSHES = {"-u", "--set-upstream", "-q", "--quiet", "-v", "--verbose", "--progress", "--no-progress"}
MOST, TOO_LONG = 64 << 10, "a text for GitHub can have 64 KB here"
TAGS = re.compile(r"--tags|-[46afknpquv]*t[46afknpqtuv]*")


def say(text):
    print("mentat: " + text, file=sys.stderr)


def run(words, env):
    p = subprocess.Popen(words, env=env)
    while True:
        try:
            code = p.wait()
            return code if code >= 0 else 128 - code
        except KeyboardInterrupt:  # git has it too, and ends in its own way
            pass


def wants(git, options, words, pulls):
    """What to ask for. A sentence, or nothing to say: git's own matter."""
    ask = lambda *a: subprocess.run([git, *options, *a], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout.strip()
    if any(NOT_HERE.fullmatch(w) for w in (*options, *words)):
        return OWN
    named, skip = [], False
    for w in words:
        if skip or w.startswith("-"):
            skip = not skip and w in TAKES_WORD
        else:
            named.append(w)
    known = ask("remote").split()
    if "--all" in words:
        remotes = known
    elif named:
        remotes = named[:1]
    else:
        remotes = [ask("config", f"branch.{ask('symbolic-ref', '-q', '--short', 'HEAD')}.remote") or (known[0] if len(known) == 1 else "origin")]
    if not remotes or not set(remotes) <= set(known):
        return OWN if any(c in "".join(remotes) for c in ":/") else ""  # git says itself that there is no such remote
    refs = [w.lstrip("+").partition(":")[0] for w in named[1:]]
    while "tag" in refs[:-1]:
        i = refs.index("tag")
        refs[i:i + 2] = ["refs/tags/" + refs[i + 1]]
    if any(not r or r in ("HEAD", "@") or r[0] == "^" or "*" in r for r in refs):
        return OWN
    usual = not refs
    if usual and (merge := ask("config", f"branch.{ask('symbolic-ref', '-q', '--short', 'HEAD')}.merge")) and len(remotes) == 1:  # a pull takes it also where a plain fetch doesn't
        specs = [s.lstrip("+").partition(":")[0] for s in ask("config", "--get-all", f"remote.{remotes[0]}.fetch").splitlines()]
        refs = [] if any(fnmatch.fnmatchcase(merge, s) for s in specs) else [merge]
    if pulls and ask("config", "filter.lfs.required") == "true" and ask("grep", "-l", "filter=lfs", "HEAD", "--", ":(top,glob)**/.gitattributes"):
        return "this project has big files in Git LFS, which need your sign-in too: pull in your own terminal"  # git would stop halfway
    return {"folder": os.path.realpath(ask("rev-parse", "--show-toplevel")), "remotes": remotes, "refs": refs, "usual": usual, "tags": any(TAGS.fullmatch(w) for w in words)}


def pushes(git, options, words):
    """The push of the branch that is checked out to its usual place, which is all that mentat does. A sentence for any other."""
    ask = lambda *a: subprocess.run([git, *a], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout.strip()
    named, branch = [w for w in words if not w.startswith("-")], ask("symbolic-ref", "-q", "--short", "HEAD")
    remote = ask("for-each-ref", "--format=%(push:remotename)", f"refs/heads/{branch}") or "origin"
    same = {f"{a}{b}" for a in ("HEAD", "@", branch) for b in ("", f":{branch}", f":refs/heads/{branch}")}
    if options or not {w for w in words if w.startswith("-")} <= PUSHES or len(named) > 2 or named[:1] not in ([], [remote]) or named[1:] and named[1] not in same:
        return "mentat pushes the checked out branch, without other options. For this one use your own terminal"
    return {"folder": os.path.realpath(ask("rev-parse", "--show-toplevel")), "push": True, "remotes": [], "refs": []}


def texts(args, branch, ask):
    """gh's words with the text itself in the place of --body-file and --fill: nothing outside reads a file for the sandbox. A sentence: why not."""
    args, options = list(args), ghwords.read(args)[1]
    for name, file, i, n in reversed(options):
        if name in ("-F", "--body-file") and args[i].partition("=")[0] == name and ("=" in args[i] or args[i + 1:]):
            try:
                with open(0 if file == "-" else file, "rb", closefd=file != "-") as f:
                    text = f.read(MOST + 1)
                if len(text) > MOST:
                    return TOO_LONG
                args[i:i + n] = ["--body=" + text.decode()]
            except OSError as e:
                return f"{file}: {e.strerror}"
            except ValueError:
                return f"{file} is no text"
    options = ghwords.read(args)[1]
    if args[:2] == ["pr", "create"] and (fills := {i for name, _, i, _ in options if name in ("-f", "--fill")}):
        remote = ask("for-each-ref", "--format=%(push:remotename)", f"refs/heads/{branch}") or "origin"
        base = (ghwords.values(options, "-B", "--base") or [""])[-1]
        base = f"{remote}/{base}" if base else ask("symbolic-ref", "-q", "--short", f"refs/remotes/{remote}/HEAD") or f"{remote}/main"
        new = [c.split("\0") for c in ask("log", "--reverse", "--format=%s%x00%b%x01", f"{base}..HEAD").split("\1") if c.strip()]
        if not new:
            return f"there is no commit that {base} hasn't. Name another branch with --base, or write --title and --body"
        title, body = (new[0][0], new[0][1].strip()) if len(new) == 1 else (re.sub("[-_]+", " ", branch), "\n".join("- " + c[0].strip() for c in new))
        args = ["pr", "create", "--title=" + title, "--body=" + body, *(w.replace("f", "", 1) if i in fills else w for i, w in enumerate(args) if i > 1 and not (i in fills and w in ("-f", "--fill")))]
    return TOO_LONG if sum(len(a.encode("utf-8", "surrogateescape")) for a in args) > MOST else args


def gh(args):
    """What gh says comes from mentat (typedgh.py). None: the gh of this shell answers, as for help or with a sign-in that was set here."""
    door = os.environ.pop("MENTAT_DOOR", "")
    if os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or not args or {"-h", "--help", "--version"} & {name for name, *_ in ghwords.read(args)[1]} or args[0] in ("help", "version", "completion"):
        return None
    ask = lambda *a: subprocess.run(["git", *a], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout.strip()
    branch = ask("symbolic-ref", "-q", "--short", "HEAD")
    if isinstance(words := texts(args, branch, ask), str):
        say(words)
        return 1
    asks = {"gh": words, "folder": os.path.realpath(ask("rev-parse", "--show-toplevel") or "/"), "branch": branch,
            "columns": os.get_terminal_size(1).columns if sys.stdout.isatty() else 0}
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(f"/proc/self/fd/{os.open(os.path.dirname(door), os.O_PATH)}/{os.path.basename(door)}")
        s.sendall(json.dumps(asks).encode() + b"\n")
        for line in s.makefile(encoding="utf-8"):
            m = json.loads(line)
            for key, to in ("out", sys.stdout), ("err", sys.stderr):
                if key in m:
                    text = m[key].replace("\f", "\x1b[H\x1b[2J") if asks["columns"] else m[key]
                    to.buffer.write(text.encode("utf-8", "surrogateescape"))
                    to.flush()
            if "code" in m:
                if m["code"] and args[:2] == ["pr", "create"] and not ask("for-each-ref", f"refs/remotes/*/{branch}"):
                    say("is the branch on GitHub yet? git push sends it")
                return m["code"]
            if "no" in m or "failed" in m:
                say(m.get("no") or m["failed"])
                return 1
    say("the terminal's helper has ended: open a new one")
    return 1


def main(args):
    door = os.environ.pop("MENTAT_DOOR", "")  # what git starts from here asks nobody
    path = [d for d in os.environ.get("PATH", "").split(os.pathsep) if d and os.path.abspath(d) != HERE]
    git = shutil.which("git", path=os.pathsep.join(path))
    if not git:
        say("git isn't here")
        return 127
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in WITH_WORD else 1
    if args[i] not in ("fetch", "pull", "push"):  # an alias for one of them
        alias = subprocess.run([git, *args[:i], "config", "--get", f"alias.{args[i]}"], stdout=subprocess.PIPE, text=True).stdout
        args = [*args[:i], *shlex.split(alias), *args[i + 1:]]
    options, words, why = args[:i], args[i + 1:], OWN
    asks = pushes(git, options, words) if args[i] == "push" else wants(git, options, words, args[i] == "pull")
    if isinstance(asks, str):
        why = asks
        if "LFS" in why:
            say(why)
            return 128
    else:
        try:
            with socket.socket(socket.AF_UNIX) as s:
                s.connect(f"/proc/self/fd/{os.open(os.path.dirname(door), os.O_PATH)}/{os.path.basename(door)}")  # the name alone can be too long
                s.sendall(json.dumps(asks).encode() + b"\n")
                for line in s.makefile(encoding="utf-8"):
                    m = json.loads(line)
                    if "say" in m and sys.stderr.isatty() and not {"-q", "--quiet"} & {*words}:
                        sys.stderr.write(m["say"])
                        sys.stderr.flush()
                    elif "got" in m:
                        return take(git, args, asks["folder"], m["got"], path)
                    elif "done" in m:
                        say(m["done"] + (" The upstream isn't saved, since git's settings are closed here." if {"-u", "--set-upstream"} & {*words} else ""))
                        return 0
                    elif "failed" in m:
                        say(m["failed"])
                        return 128
                    elif "no" in m:
                        why = m["no"]
        except (OSError, ValueError):
            pass
    if (code := run([git, *args], None)) and why:
        say(why)
    return code


def take(git, args, folder, got, path):
    """The settings count in this repository alone: git hands its environment on to submodules and hooks."""
    own = os.path.join(got, ".config")
    with open(own, "w") as f:
        f.write('[protocol "mentat"]\nallow = always\n[fetch]\nrecurseSubmodules = false\n' + "".join(f'[remote "{r}"]\nvcs = mentat\n' for r in os.listdir(got) if r[0] != "."))
    env, n = dict(os.environ, MENTAT_GOT=got, PATH=os.pathsep.join([HERE, *path])), os.environ.get("GIT_CONFIG_COUNT", "")
    n = int(n) if n.isdigit() else 0
    here = re.sub(r"([*?\[\]\\])", r"\\\1", folder)
    env |= {f"GIT_CONFIG_KEY_{n}": f"includeIf.gitdir:{here}/.git.path", f"GIT_CONFIG_VALUE_{n}": own, "GIT_CONFIG_COUNT": str(n + 1)}
    try:
        return run([git, *args], env)
    finally:
        shutil.rmtree(got, ignore_errors=True)


if __name__ == "__main__":
    try:
        if sys.argv[1:2] != ["--gh"]:
            sys.exit(main(sys.argv[1:]))
        if (ended := gh(sys.argv[2:])) is not None:
            sys.exit(ended)
        os.execvpe("gh", ["gh", *sys.argv[2:]], {k: v for k, v in os.environ.items() if k != "MENTAT_DOOR"})
    except BrokenPipeError:  # as after `gh pr list | head -1`
        os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
        sys.exit(141)
    except KeyboardInterrupt:
        sys.exit(130)
