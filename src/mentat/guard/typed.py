"""`git fetch` and `git pull` in the page's terminal, started by `git` beside this file. It runs in the sandbox: mentat (typedgit.py) downloads
what is new with the person's sign-in, then git itself fetches from that copy here, by way of `git-remote-mentat`."""
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WITH_WORD = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env", "--attr-source"}
TAKES_WORD = {"-j", "--jobs", "-s", "--strategy", "-X", "--strategy-option", "-o", "--server-option", "--depth", "--negotiation-tip", "--refmap",
              "--shallow-since", "--shallow-exclude", "--deepen", "--upload-pack", "--filter", "--cleanup"}
NOT_HERE = re.compile(r"--(unshallow|deepen|update-shallow|upload-pack|stdin|git-dir|work-tree|bare|namespace)(=.*)?")
SITES = re.compile(r"(?:refs/)?((?:pull|merge-requests|changes)(?:/\d+){1,3}(?:/head|/merge)?)")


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


def wants(git, options, words):
    """What to ask for. None: git's own matter."""
    ask = lambda *a: subprocess.run([git, *options, *a], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True).stdout.strip()
    if any(NOT_HERE.fullmatch(w) for w in (*options, *words)):
        return None
    named, skip = [], False
    for w in words:
        if skip or w.startswith("-"):
            skip = not skip and w in TAKES_WORD
        else:
            named.append(w)
    known = ask("remote").split()
    if "--all" in words:
        remotes = known
    elif "--multiple" in words:
        remotes = named
    elif named:
        remotes = named[:1]
    else:
        remotes = [ask("config", f"branch.{ask('symbolic-ref', '-q', '--short', 'HEAD')}.remote") or (known[0] if len(known) == 1 else "origin")]
    if not remotes or not set(remotes) <= set(known) or "HEAD" in named[1:]:
        return None
    refs = [m[1] for w in named[1:] if (m := SITES.fullmatch(w.lstrip("+").partition(":")[0]))]
    return {"folder": os.path.realpath(ask("rev-parse", "--show-toplevel")), "remotes": remotes, "refs": refs, "tags": "--tags" in words or "-t" in words}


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
    if args[i] not in ("fetch", "pull"):  # an alias for one of them
        alias = subprocess.run([git, *args[:i], "config", "--get", f"alias.{args[i]}"], stdout=subprocess.PIPE, text=True).stdout
        args = [*args[:i], *shlex.split(alias), *args[i + 1:]]
    options, words, why = args[:i], args[i + 1:], "for this, try it in your own terminal"
    asks = wants(git, options, words)
    if asks:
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
                        return take(git, args, asks["remotes"], m["got"], path)
                    elif "failed" in m:
                        say(m["failed"])
                        return 128
                    elif "no" in m:
                        why = m["no"]
        except (OSError, ValueError):
            pass
        except KeyboardInterrupt:
            return 130
    if code := run([git, *args], None):
        say(why)
    return code


def take(git, args, remotes, got, path):
    env, n = dict(os.environ, MENTAT_GOT=got, PATH=os.pathsep.join([HERE, *path])), os.environ.get("GIT_CONFIG_COUNT", "")
    n = int(n) if n.isdigit() else 0
    more = [("protocol.mentat.allow", "always"), ("fetch.recurseSubmodules", "false"), *((f"remote.{r}.vcs", "mentat") for r in remotes)]
    for k, v in more:
        env[f"GIT_CONFIG_KEY_{n}"], env[f"GIT_CONFIG_VALUE_{n}"] = k, v
        n += 1
    env["GIT_CONFIG_COUNT"] = str(n)
    try:
        return run([git, *args], env)
    finally:
        shutil.rmtree(got, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
