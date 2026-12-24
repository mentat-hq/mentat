"""Runs outside the box: takes a gh command over a unix socket, runs it only if it is a listed read on one repository."""
import json, os, re, socketserver, subprocess, sys
REPO = "mentat-hq/mentat"
OK = {"pr": {"list", "view", "diff", "checks", "status"}, "issue": {"list", "view", "status"}, "run": {"list", "view"},
      "release": {"list", "view"}, "repo": {"view"}, "workflow": {"list", "view"}, "label": {"list"},
      "search": {"prs", "issues", "commits", "code"}}
VALUE = {"-q", "--jq", "-t", "--template", "-H", "--header", "-X", "--method", "-f", "--raw-field", "-F", "--field", "--cache"}
BARE = {"--paginate", "--slurp", "-i", "--include", "--silent", "--verbose"}


def refuse(a):
    """Why this command is not run, or "" when it may."""
    if not a or a[0] in ("help", "version", "--version", "--help"):
        return ""
    if a[0] == "api":
        return refuse_api(a[1:])
    if a[0] not in OK or len(a) < 2 or (a[1] not in OK[a[0]] and a[1] not in ("--help", "-h")):
        return "only read commands are available here"
    rest = a[2:]
    for i, w in enumerate(rest):
        if w in ("-R", "--repo"):
            if i + 1 >= len(rest) or rest[i + 1].lower() != REPO:
                return f"only {REPO} is available here"
        elif w.startswith("--repo="):
            if w[7:].lower() != REPO:
                return f"only {REPO} is available here"
        elif re.match(r"--(web|hostname|owner)\b", w) or w == "-w":
            return "that option is not available here"
        elif re.match(r"-[A-Za-z].", w) and not re.fullmatch(r"-L\d+", w):
            return "write short options apart, or use the long name"
        elif re.search(r"(?:https?://|github\.com/|\brepo:|\borg:|\buser:)", w, re.I):
            if not re.fullmatch(rf"https://github\.com/{REPO}(?:/[\w./#-]*)?", w) or ".." in w:
                return f"only {REPO} is available here"
    if a[0] == "repo" and any(not w.startswith("-") and "/" in w and w.lower() != REPO for w in rest):
        return f"only {REPO} is available here"
    return ""


def refuse_api(rest):
    paths, method, fields, i = [], "", False, 0
    while i < len(rest):
        w = rest[i]
        name, eq, val = w.partition("=") if w.startswith("--") else (w, "", "")
        if name in VALUE:
            if not eq:
                i += 1
                val = rest[i] if i < len(rest) else ""
            if name in ("-X", "--method"):
                method = val.upper()
                if method != "GET":
                    return "only GET is available here"
            elif name in ("-f", "--raw-field", "-F", "--field"):
                fields = True
                if "=@" in val:
                    return "fields from files are not available here"
            elif name in ("-H", "--header") and not re.match(r"accept:", val, re.I):
                return "only an Accept header is available here"
        elif w in BARE:
            pass
        elif w.startswith("-"):
            return f"the option {w} is not available here"
        else:
            paths.append(w)
        i += 1
    if len(paths) != 1:
        return "give one path"
    if fields and method != "GET":
        return "fields need --method GET here"
    p = paths[0].lstrip("/").replace("{owner}/{repo}", REPO).replace(":owner/:repo", REPO)
    if not re.fullmatch(rf"repos/{REPO}(?:[/?][^#%\\]*)?", p, re.I) or ".." in p:
        return f"only paths under repos/{REPO} are available here"
    return ""


def environment():
    keep = ("HOME", "PATH", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "XDG_CONFIG_HOME", "GH_CONFIG_DIR", "SSL_CERT_FILE", "HTTPS_PROXY")
    return {k: os.environ[k] for k in keep if k in os.environ} | {
        "GH_REPO": REPO, "GH_PROMPT_DISABLED": "1", "GH_PAGER": "cat", "NO_COLOR": "1", "GH_NO_UPDATE_NOTIFIER": "1"}


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        a = json.loads(self.rfile.readline())
        why = refuse(a)
        if why:
            out = {"code": 1, "out": "", "err": f"gh: {why}\n"}
        else:
            extra = ["--repo", REPO] if a and a[0] == "search" and not any(w.startswith("--repo") or w == "-R" for w in a) and "--help" not in a else []
            try:
                r = subprocess.run([GH, *a, *extra], capture_output=True, text=True, errors="replace", timeout=90,
                                   stdin=subprocess.DEVNULL, env=environment(), cwd="/")
                out = {"code": r.returncode, "out": r.stdout[:400000], "err": r.stderr[:4000]}
            except subprocess.TimeoutExpired:
                out = {"code": 1, "out": "", "err": "gh: took too long\n"}
        with open(LOG, "a") as f:
            f.write(json.dumps({"args": a, "refused": why, "code": out["code"], "chars": len(out["out"])}) + "\n")
        self.wfile.write(json.dumps(out).encode())


if __name__ == "__main__":
    sock, GH, LOG = sys.argv[1:4]
    class S(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
        daemon_threads = True
    S(sock, Handler).serve_forever()
