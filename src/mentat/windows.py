"""Windows side: get WSL ready, then run the Linux setup inside WSL."""

from __future__ import annotations

import ctypes
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from . import release
from .system import Runner

DISTRO = "Ubuntu"
MAIN_SOURCE = "git+https://github.com/mentat-hq/mentat"
RELEASES = "https://github.com/mentat-hq/mentat/releases/download/"
INSTALLER = "irm https://github.com/mentat-hq/mentat/releases/latest/download/install.ps1 | iex"


def own_source() -> str | None:
    """The release wheel, or the git URL and exact commit, this mentat was installed from (uv records it in
    direct_url.json), so the copy that runs inside WSL is the same build, not whatever main is today."""
    try:
        from importlib.metadata import distribution
        info = json.loads(distribution("mentat").read_text("direct_url.json") or "")
    except Exception:  # not installed from a URL (editable, tests)
        return None
    if str(info.get("url")).startswith(RELEASES) and info["url"].endswith(".whl"):
        return info["url"]
    if url := release.own_url(str(info.get("url"))):
        return url
    vcs = info.get("vcs_info") or {}
    if vcs.get("vcs") != "git" or not info.get("url"):
        return None
    return f"git+{info['url']}" + (f"@{vcs['commit_id']}" if vcs.get("commit_id") else "")


DEFAULT_SOURCE = os.environ.get("MENTAT_SOURCE") or own_source() or MAIN_SOURCE


# uv may install mentat from a git URL, and a fresh distro without git would then fail before setup starts.
# Use `wsl -u root` only if it really works from here (interop can be off); otherwise plain sudo and no env switch.
def root_probe() -> str:
    return (
        "if wsl.exe -d " + DISTRO + " -u root -- true >/dev/null 2>&1; then "
        "ROOT=\"wsl.exe -d " + DISTRO + " -u root --\"; export MENTAT_ROOT_VIA_WSL=" + DISTRO + "; else ROOT=sudo; fi; "
    )


def git_install() -> str:
    # root steps run as `wsl -u root` started from Windows (no sudo password); plain sudo if interop is off
    return root_probe() + GIT_INSTALL_TAIL


QUIET = "quiet() { f=$(mktemp); \"$@\" >\"$f\" 2>&1 </dev/null || { cat \"$f\"; rm -f \"$f\"; return 1; }; rm -f \"$f\"; }; "  # other programs' lines show only if they fail
GIT_INSTALL_TAIL = QUIET + (
    "command -v git >/dev/null && command -v tar >/dev/null && command -v curl >/dev/null || { "
    "echo 'mentat needs git, tar and curl, and one of them is not installed in Linux.'; "
    "if command -v apt-get >/dev/null; then PM='apt-get install -y git tar curl'; PRE=\"$ROOT apt-get update -qq\"; "
    "else PM='dnf install -y git-core tar curl'; PRE=true; fi; "
    "if [ \"$MENTAT_YES\" != 1 ]; then read -r -p \"Install them now with ${PM%% *}? [Y/n] \" a || a=n; "
    "case \"$a\" in n|N|no) echo \"OK, not installing. Run: sudo $PM  then run setup again.\"; exit 1;; esac; fi; "
    "echo '  Installing them...'; $ROOT true && "  # the password, before the lines are held back
    "quiet sh -c \"$PRE && $ROOT $PM\" "
    "|| { echo \"Could not install git. Run: sudo $PM  and run setup again. (Red Hat: register first with sudo subscription-manager register.)\"; exit 1; }; }; "
)


def _wsl(*args: str, user: str | None = None, timeout: int = 120) -> subprocess.CompletedProcess:
    cmd = ["wsl.exe", "-d", DISTRO]
    if user:
        cmd += ["-u", user]
    cmd += list(args)
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,
                              env={**os.environ, "WSL_UTF8": "1"})
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 1, "", "timed out")


def _decode(raw: bytes) -> str:
    return raw.decode("utf-16-le", "replace") if b"\x00" in raw else raw.decode("utf-8", "replace")


def wsl_list() -> list[tuple[str, bool, int]]:
    """Installed distros as (name, is_default, wsl_version), from `wsl -l -v`. [] when WSL answers with an error."""
    try:
        out = subprocess.run(["wsl.exe", "-l", "-v"], capture_output=True, timeout=60, stdin=subprocess.DEVNULL,
                             env={**os.environ, "WSL_UTF8": "1"})
    except (OSError, subprocess.TimeoutExpired):
        return []
    rows = []  # no exit-code check: an error message or the header never looks like a row
    for line in _decode(out.stdout).replace("\x00", "").splitlines():
        parts = line.replace("*", " ").split()
        if len(parts) >= 3 and re.fullmatch(r"[A-Za-z0-9._-]+", parts[0]) and parts[-1] in ("1", "2"):
            rows.append((parts[0], line.lstrip().startswith("*"), int(parts[-1])))
    return rows


def distros() -> list[str]:
    return [name for name, _, _ in wsl_list()]


RHEL_FAMILY = re.compile(r"(AlmaLinux|RLCPlus|Rocky|OracleLinux|RedHat|RHEL|CentOS)", re.I)
EL7 = re.compile(r"(^|[^0-9])7([^0-9]|$)")  # OracleLinux_7_9, CentOS7: no dnf, too old


def _best(cands: list[tuple[str, bool]]) -> str | None:
    """The default one if it is among them, else the highest version number in the name, else the first."""
    for name, is_default in cands:
        if is_default:
            return name
    ordered = sorted((n for n, _ in cands), key=lambda n: [int(x) for x in re.findall(r"\d+", n)], reverse=True)
    return ordered[0] if ordered else None


def _supported_groups(rows: list[tuple[str, bool, int]]) -> tuple[list[tuple[str, bool]], list[tuple[str, bool]]]:
    ubuntus = [(n, d) for n, d, _ in rows if n == "Ubuntu" or n.startswith("Ubuntu-")]
    reds = [(n, d) for n, d, _ in rows if RHEL_FAMILY.match(n) and not EL7.search(n)]
    return ubuntus, reds


def pick_distro(rows: list[tuple[str, bool, int]]) -> str:
    """The distro to use: an Ubuntu (plain "Ubuntu" first, else the newest Ubuntu-NN.NN), else a Red Hat family
    distro (AlmaLinux, Rocky, Oracle Linux, RHEL), and in both cases the WSL default wins if it is one of them.
    A WSL 1 distro is still picked, so ensure_wsl can say how to convert it. With none, "Ubuntu": setup installs it."""
    ubuntus, reds = _supported_groups(rows)
    for group in (ubuntus, reds):
        if group:
            if any(n == "Ubuntu" for n, _ in group) and not any(d for _, d in group):
                return "Ubuntu"
            return _best(group) or "Ubuntu"
    return "Ubuntu"


def select_distro() -> str:
    """Set DISTRO to the Ubuntu already on this machine (see pick_distro) and return it."""
    global DISTRO
    DISTRO = pick_distro(wsl_list())
    return DISTRO


def has_user(distro_users_out: str) -> bool:
    """True if `id -un` in the distro returns a normal user (Ubuntu's first-run setup is done)."""
    name = distro_users_out.strip()
    return bool(name) and name != "root"


def whoami(out: subprocess.CompletedProcess | None = None) -> str:
    """The Linux user that WSL starts with, or '' when the Linux doesn't answer: wsl.exe prints its own errors where the name would be."""
    out = out or _wsl("--", "id", "-un")
    name = out.stdout.strip()
    return name if out.returncode == 0 and re.fullmatch(r"[^\s:/-][^\s:/]*", name) else ""


def has_avx2() -> bool:
    """AlmaLinux 10 doesn't start without it. True where Windows can't tell."""
    kernel = getattr(getattr(ctypes, "windll", None), "kernel32", None)
    return not kernel or platform.machine() != "AMD64" or bool(kernel.IsProcessorFeaturePresent(40))  # PF_AVX2_INSTRUCTIONS_AVAILABLE


# Not networkingMode=mirrored: it changes how localhost services reach WSL and broke a working setup. Try the light keys first.
WSL_NET_KEYS = {"dnsTunneling": "true"}  # same as the known-working setup; no mirrored, no autoProxy
NET_PROBE = """\
getent hosts github.com >/dev/null 2>&1 || { echo "DNS lookup of github.com failed" >&2; exit 1; }
command -v curl >/dev/null 2>&1 || exit 0  # cannot check without curl: not the same as offline
for u in https://github.com https://registry-1.docker.io/v2/; do
  # no -f: an HTTP 401/404 still means the server answered, so the network works
  err=$(curl -sS -o /dev/null --max-time 15 "$u" 2>&1) || { echo "$u: $(echo "$err" | tail -n1)" >&2; exit 1; }
done
"""
NO_PROBE = "could not run the check"
NET_HINTS = (
    "  If WSL has no internet, try:\n"
    "  - Behind a proxy: set HTTPS_PROXY (and HTTP_PROXY) inside WSL, e.g. in ~/.bashrc.\n"
    "  - Company network that inspects traffic: install its root certificate inside WSL\n"
    "    (Ubuntu: copy to /usr/local/share/ca-certificates/, then sudo update-ca-certificates;\n"
    "    Red Hat family: copy to /etc/pki/ca-trust/source/anchors/, then sudo update-ca-trust).\n"
    "  - DNS fails: put 'nameserver 1.1.1.1' in /etc/resolv.conf and set generateResolvConf=false under [network] in /etc/wsl.conf.\n"
    "  - Pages hang on a VPN: lower the MTU (sudo ip link set dev eth0 mtu 1350).\n"
)
WSL_BLOCKED = (
    "\n  WSL is not installed yet. If Windows asked for permission and nobody clicked Yes in time, try again. If it asked for a restart, restart first.\n"
    "  Otherwise it is usually a company policy or a Windows feature that is switched off.\n"
    "  Ask your IT team to allow WSL 2 (the 'Windows Subsystem for Linux' and 'Virtual Machine Platform' features),\n"
    "  or run mentat on a Linux machine. Details: https://learn.microsoft.com/windows/wsl/install\n"
)


def merged_wslconfig(text: str) -> str:
    """Add the networking keys to the [wsl2] section, keeping every other line and key as it is."""
    lines = text.splitlines()
    want = dict(WSL_NET_KEYS)
    out: list[str] = []
    in_wsl2 = False
    seen_section = False
    def flush() -> None:
        for k, v in want.items():
            out.append(f"{k}={v}")
        want.clear()
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_wsl2:
                flush()
            in_wsl2 = stripped.lower() == "[wsl2]"
            seen_section = seen_section or in_wsl2
        elif in_wsl2 and "=" in stripped and not stripped.startswith(("#", ";")):
            key = stripped.split("=", 1)[0].strip()
            if key in want:
                out.append(f"{key}={want.pop(key)}")
                continue
        out.append(line)
    if in_wsl2:
        flush()
    elif not seen_section:
        out += ([""] if out else []) + ["[wsl2]"]
        flush()
    return "\n".join(out) + "\n"


def wslconfig_path() -> Path:
    """.wslconfig lives in the Windows profile, which can have a different name than the Ubuntu user.
    This runs in Windows Python, so the profile is %USERPROFILE%, never anything from inside WSL."""
    return Path(os.environ.get("USERPROFILE") or Path.home()) / ".wslconfig"


def wsl_probe() -> str:
    """Empty string when WSL can reach github.com and the model registry, else the one-line reason it cannot."""
    try:
        res = subprocess.run(["wsl.exe", "-d", DISTRO, "--", "sh", "-s"], input=NET_PROBE.encode(),
                             capture_output=True, timeout=120, env={**os.environ, "WSL_UTF8": "1"})
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"{NO_PROBE} : {e}"
    if res.returncode == 0:
        return ""
    lines = (res.stderr or res.stdout).decode("utf-8", "replace").strip().splitlines()
    return lines[-1] if lines else f"check exited with {res.returncode}"


def wsl_online() -> bool:
    return wsl_probe() == ""


def usable_dns(servers: list[str]) -> list[str]:
    """Drop link-local, site-local fec0:: and non-IPv4 entries; keep order, no duplicates."""
    out: list[str] = []
    for s in servers:
        if s.count(".") != 3 or s.startswith(("169.254.", "127.", "0.")) or s in out:
            continue
        out.append(s)
    return out


VPN_WORDS = ("pangp", "globalprotect", "vpn", "anyconnect", "fortinet", "forticlient", "wireguard", "openvpn", "tap-windows",
             "zscaler", "pulse", "juniper", "sonicwall", "wintun", "tailscale")


def rank_dns(rows: list[tuple[str, int, list[str]]]) -> list[str]:
    """rows = (adapter name + description, interface metric, dns servers). Company DNS usually sits on a VPN
    adapter that has no default gateway, so VPN adapters come first, then the lowest metric."""
    ordered = sorted(rows, key=lambda r: (not any(w in r[0].lower() for w in VPN_WORDS), r[1]))
    return usable_dns([ip for _, _, ips in ordered for ip in ips])


def parse_dns_rows(text: str) -> list[tuple[str, int, list[str]]]:
    rows = []
    for line in text.splitlines():
        parts = line.split("|")
        if len(parts) == 4 and parts[1].strip().lstrip("-").isdigit():
            rows.append((parts[0] + " " + parts[2], int(parts[1]), parts[3].split(",")))
    return rows


def windows_dns() -> tuple[list[str], str]:
    """DNS servers (VPN adapters first, then best metric) and the global search suffix."""
    ps = ("Get-NetIPInterface -AddressFamily IPv4 | Where-Object { $_.ConnectionState -eq 'Connected' } | ForEach-Object { "
          "$n = Get-NetAdapter -InterfaceIndex $_.InterfaceIndex -ErrorAction SilentlyContinue; "
          "$d = (Get-DnsClientServerAddress -InterfaceIndex $_.InterfaceIndex -AddressFamily IPv4).ServerAddresses -join ','; "
          "\"$($_.InterfaceAlias)|$($_.InterfaceMetric)|$($n.InterfaceDescription)|$d\" }; "
          "'---'; (Get-DnsClientGlobalSetting).SuffixSearchList -join ' '")
    try:
        out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=30).stdout.split("---")
    except (OSError, subprocess.TimeoutExpired):
        return [], ""
    servers = rank_dns(parse_dns_rows(out[0]))
    rest = out[1].split() if len(out) > 1 else []
    return servers, rest[0] if rest else ""


FALLBACK_DNS = ["8.8.8.8"]  # last in the list, used only if the Windows DNS servers fail


def resolv_conf(servers: list[str], suffix: str) -> str:
    servers = servers + [s for s in FALLBACK_DNS if s not in servers]
    lines = ([f"search {suffix}"] if suffix else []) + [f"nameserver {s}" for s in servers]
    return "\n".join(lines) + "\n"


def read_line(prompt: str) -> str | None:
    """Read one line from the person. Under `irm | iex` or uv, stdin may not report as a terminal on Windows,
    so fall back to the console device. None = nobody can answer (CI, pipes)."""
    if sys.stdin and sys.stdin.isatty():
        try:
            return input(prompt)
        except EOFError:
            return None
    if os.name == "nt":
        try:
            with open("CONIN$") as con:
                print(prompt, end="", flush=True)
                return con.readline().rstrip("\r\n")
        except OSError:
            return None
    return None


def prompt_dns() -> tuple[list[str], str]:
    """Windows would not tell us the DNS servers: ask the person (blank = skip). Nothing is stored anywhere but resolv.conf."""
    print("  Could not read your DNS servers from Windows. If your network needs its own DNS for WSL, enter it (blank to skip).")
    ips = (read_line("  DNS server IP(s), space separated, e.g. <company-dns-ip>: ") or "").split()
    if not ips:
        return [], ""
    domain = (read_line("  Search domain, e.g. <company.domain> (blank for none): ") or "").strip()
    return ips, domain


def fix_resolv(r: Runner) -> list[str]:
    """Write WSL's resolv.conf from Windows' own DNS servers (VPN first) and stop WSL regenerating it.
    Returns the servers used, or [] if none (then the person is asked once)."""
    servers, suffix = windows_dns()
    if not servers:
        servers, suffix = prompt_dns()
    if not servers:
        return []
    servers = servers[:2]  # glibc reads three nameservers: two of ours plus the fallback
    body = resolv_conf(servers, suffix)
    script = ("cp -n /etc/wsl.conf /etc/wsl.conf.mentat-backup 2>/dev/null; "
              "cp -n /etc/resolv.conf /etc/resolv.conf.mentat-backup 2>/dev/null; "
              "sed -i '/^[[:space:]]*generateResolvConf/d' /etc/wsl.conf 2>/dev/null; "
              "grep -q '^\\[network\\]' /etc/wsl.conf 2>/dev/null || printf '\\n[network]\\n' >> /etc/wsl.conf; "
              "sed -i '/^\\[network\\]/a generateResolvConf=false' /etc/wsl.conf; "
              "rm -f /etc/resolv.conf; cat > /etc/resolv.conf")
    subprocess.run(["wsl.exe", "-d", DISTRO, "-u", "root", "--", "sh", "-c", script], input=body.encode(),
                   env={**os.environ, "WSL_UTF8": "1"})
    return servers


def ensure_network(r: Runner) -> None:
    """Fix missing DNS in WSL without asking (setup's "Continue?" is the consent), keep *.mentat-backup copies,
    and print one line. Any other failure (proxy, blocked site, timeout) is only reported: setup goes on, because
    rewriting DNS would not help and must not lock anyone out."""
    if r.dry_run:
        return
    why = wsl_probe()
    if not why:
        return
    if not why.startswith("DNS lookup"):
        print(f"  Note: WSL could not reach the internet ({why}). Setup continues; see the proxy/certificate hints if it fails.")
        print(NET_HINTS)
        return
    cfg = wslconfig_path()
    old = cfg.read_text(encoding="utf-8-sig") if cfg.exists() else ""
    new = merged_wslconfig(old)
    if new != old:
        if old:
            cfg.with_name(".wslconfig.mentat-backup").write_text(old, encoding="utf-8")
        cfg.write_text(new, encoding="utf-8")
        r.run(["wsl.exe", "--shutdown"], check=False, says="", env={"WSL_UTF8": "1"})
    if wsl_online():
        print("  WSL had no DNS; turned on dnsTunneling in .wslconfig and restarted WSL (backup: .wslconfig.mentat-backup).")
        return
    servers = fix_resolv(r)
    if servers and wsl_online():
        print(f"  WSL had no DNS; using {' '.join(servers)} in /etc/resolv.conf and restarted WSL "
              "(backups: *.mentat-backup).")
        return
    print(f"  Note: WSL still has no internet ({wsl_probe() or 'unknown reason'}). Setup continues.")
    print(NET_HINTS)


def linux_username() -> str:
    """A Linux login name from the Windows one; 'user' when nothing valid is left."""
    name = re.sub(r"[^a-z0-9_-]", "", os.environ.get("USERNAME", "").lower())[:32]
    if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", name) or name in {"root", "user"}:
        return "user"
    return name


FIRST_UID = "1000"  # the UID the distro first-run scripts check (AlmaLinux: oobe.defaultUid = 1000)


def create_user(r: Runner) -> bool:
    """Make the Linux user without opening a Linux shell: useradd as root, then passwd asks for the password here."""
    name = linux_username()
    root = ["wsl.exe", "-d", DISTRO, "-u", "root", "--"]
    # No $ in anything handed to wsl.exe: the default shell inside WSL may expand it before the script runs.
    g = "sudo" if _wsl("--", "getent", "group", "sudo", user="root").stdout.strip() else "wheel"  # Red Hat family: wheel
    uid = _wsl("--", "id", "-u", name, user="root").stdout.strip()
    if uid.isdigit() and int(uid) >= 1000:  # an existing name is only reused when it is a normal account
        r.run(root + ["usermod", "-aG", g, name], check=False, says="")
    elif not uid.isdigit():
        # UID 1000 when free (getent exit 2 = not found): the distro's first-run script then skips (finish_first_run)
        free = _wsl("--", "getent", "passwd", FIRST_UID, user="root").returncode == 2
        r.run(root + ["useradd", "-m", "-s", "/bin/bash", "-G", g, *(["-u", FIRST_UID] if free else []), "--", name],
              check=False, says="")
    if _wsl("--", "id", "-u", name, user="root").stdout.strip() in ("", "0"):
        return False
    if not _wsl("--", "sh", "-c", "command -v passwd", user="root").stdout.strip():
        r.run(root + ["dnf", "install", "-y", "passwd"], check=False, says="Installing what sets a password")  # minimal Red Hat images may lack it
    if not sys.stdin.isatty():
        print("  Setup needs a terminal to ask for the Linux password. Run the same command again in a terminal window.")
        return False
    print(f"  Creating Linux user '{name}'. Choose a password for it (typing is hidden).")
    for _ in range(3):  # passwd reads the password on this console; retry a typo
        if r.run(root + ["passwd", "--", name], check=False, quiet=True).returncode == 0:
            break
    else:
        return False  # no password set: do not make this the default user, a rerun asks again
    r.run(root + ["sh", "-c", "sed -i '/^default=/d' /etc/wsl.conf 2>/dev/null; grep -qs '^\\[user\\]' /etc/wsl.conf || "
                  f"printf '\\n[user]\\n' >> /etc/wsl.conf; sed -i '/^\\[user\\]/a default={name}' /etc/wsl.conf"], check=False, says="")
    print(f"  Starting {DISTRO} with it...", flush=True)
    r.run(["wsl.exe", "--terminate", DISTRO], check=False, says="", env={"WSL_UTF8": "1"})
    if not has_user(whoami()):
        return False
    finish_first_run(r)
    return True


def finish_first_run(r: Runner) -> None:
    """Do the distro's first launch now, quietly. WSL runs a distro's first-run script (its OOBE, e.g. AlmaLinux's
    "Please create a default UNIX user account") only on the first plain `wsl -d X` launch, never for
    `wsl -d X -- cmd`, so it would otherwise greet the person later. Only once UID 1000 exists: the AlmaLinux and
    Ubuntu scripts then skip creating a user, and stdin is empty, so nothing can be typed into a prompt.
    Only called right after create_user, never on a distro someone already uses (it runs their login shell)."""
    cmd = ["wsl.exe", "-d", DISTRO]
    if r.dry_run:
        r.run(cmd)
        return
    if not _wsl("--", "getent", "passwd", FIRST_UID, user="root").stdout.strip():
        return
    try:
        subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
                       env={**os.environ, "WSL_UTF8": "1"})
    except subprocess.TimeoutExpired:
        print(f"  Note: the first start of {DISTRO} took over 30 s; it may still show its own first-run text once.")
    except OSError:
        pass  # the person sees the distro's own first-run text later; setup goes on


def register_with_launcher() -> None:
    """Older WSL only installs the package; the launcher registers it. install --root never prompts."""
    exe = shutil.which("ubuntu.exe")
    if not exe:
        return
    try:
        subprocess.run([exe, "install", "--root"], stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired):
        pass


INSTALLABLE = ["Ubuntu", "AlmaLinux-10"]
DISTRO_NAMES = {"AlmaLinux-10": "almalinux10-rhel"}
ALMA_NOTE = "Installed AlmaLinux 10 as almalinux10-rhel: a free rebuild of Red Hat Enterprise Linux 10, same packages and dnf, no Red Hat account needed"
INSTALL_MENU = (
    "\nmentat needs Ubuntu or a Red Hat compatible Linux in WSL and found neither. Which one should it install?\n"
    "  1) Ubuntu (default)\n"
    "  2) RHEL (AlmaLinux 10, free and compatible)\n"
)
ALMA10_NAMES = {"almalinux10", "almalinux-10", "almalinux10-rhel"}
ALMA_NAMES = {"alma", "almalinux"} | ALMA10_NAMES
RHEL_NAMES = ALMA_NAMES | {"redhat", "red hat", "rhel"}
ALMA_WORDS = {"2"} | RHEL_NAMES
UBUNTU_NAMES = {"ubuntu"}
UBUNTU_WORDS = {"", "1"} | UBUNTU_NAMES


def wsl_supports_name() -> bool:
    """True if this wsl.exe supports `wsl --install --name`."""
    try:
        out = subprocess.run(
            ["wsl.exe", "--help"],
            capture_output=True,
            timeout=30,
            stdin=subprocess.DEVNULL,
            env={**os.environ, "WSL_UTF8": "1"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    text = _decode(out.stdout or b"") + _decode(out.stderr or b"")
    m = re.search(r"(?ms)^    --install\b.*?(?=^    --|\Z)", text)
    return bool(m and re.search(r"(?m)^\s+--name\b", m.group(0)))


def choose_install(assume_yes: bool, dry_run: bool = False) -> str:
    """Which distro to install when none is there: MENTAT_DISTRO, else ask (Enter = Ubuntu). --yes does not skip the
    question while a person is at the terminal (MENTAT_YES=1 often lingers in a PowerShell window); Ubuntu only when
    nobody can answer. Every path that does not ask prints why, so a skipped menu is never a mystery."""
    wanted = os.environ.get("MENTAT_DISTRO", "").strip().lower().replace(" ", "")
    if wanted:
        if wanted in ALMA_WORDS or wanted in UBUNTU_WORDS:
            pick = INSTALLABLE[1] if wanted in ALMA_WORDS else INSTALLABLE[0]
            print(f"\n  MENTAT_DISTRO is set, so not asking: installing {pick}.")
            return pick
        print(f"  MENTAT_DISTRO={wanted} is not recognised (use Ubuntu or AlmaLinux-10); ignoring it.")
    if dry_run:
        return INSTALLABLE[0]
    if assume_yes and not (sys.stdin and sys.stdin.isatty()):  # unattended: never wait on a console nobody watches
        print("\n  --yes without a terminal, so not asking which Linux to install: Ubuntu. (MENTAT_DISTRO=AlmaLinux-10 picks the other.)")
        return INSTALLABLE[0]
    print(INSTALL_MENU, end="")
    for _ in range(3):
        answer = read_line("Choice [1]: ")
        if answer is None:
            print("\n  Nobody could answer here (no terminal), so installing Ubuntu. (MENTAT_DISTRO=AlmaLinux-10 picks the other.)")
            return INSTALLABLE[0]
        answer = answer.strip().lower()
        if answer in ALMA_WORDS:
            return INSTALLABLE[1]
        if answer in UBUNTU_WORDS:
            return INSTALLABLE[0]
        print("  Type 1 for Ubuntu or 2 for RHEL (AlmaLinux 10).")
    print("  No valid choice after three tries, so installing Ubuntu.")
    return INSTALLABLE[0]


def choose_distro(rows: list[tuple[str, bool, int]], assume_yes: bool, dry_run: bool = False) -> tuple[str, bool]:
    """Always let the person choose the WSL distro, defaulting to what they already have (Enter keeps it),
    while still offering to install RHEL (AlmaLinux 10) or Ubuntu if not yet installed.
    Returns (target_name_or_image, needs_install)."""
    ubuntus, reds = _supported_groups(rows)
    existing = [n for n, _ in ubuntus + reds]
    if not existing:
        return choose_install(assume_yes, dry_run), True
    default = pick_distro(rows)
    choices: list[tuple[str, bool, str]] = [(default, False, f"{default} (installed, default)")]
    for n in existing:
        if n != default:
            choices.append((n, False, f"{n} (installed)"))
    if not ubuntus:
        choices.append((INSTALLABLE[0], True, "Install Ubuntu"))
    if not reds:
        choices.append((INSTALLABLE[1], True, "Install RHEL (AlmaLinux 10, free and compatible)"))

    raw_wanted = os.environ.get("MENTAT_DISTRO", "").strip()
    wanted = raw_wanted.lower().replace(" ", "")
    if wanted:
        by_name = {n.lower(): n for n in existing}
        if raw_wanted.lower() in by_name:
            pick = by_name[raw_wanted.lower()]
            print(f"\n  MENTAT_DISTRO is set, so not asking: using {pick}.")
            return pick, False
        if wanted in ALMA10_NAMES:
            alma_existing = next((n for n, _ in reds if n.lower() in {"almalinux10-rhel", "almalinux-10"}), None)
            if alma_existing:
                print(f"\n  MENTAT_DISTRO is set, so not asking: using {alma_existing}.")
                return alma_existing, False
            print("\n  MENTAT_DISTRO is set, so not asking: installing AlmaLinux-10.")
            return INSTALLABLE[1], True
        if wanted in ALMA_NAMES:
            almas = [(n, d) for n, d in reds if n.lower().startswith("alma")]
            if almas:
                pick = _best(almas) or almas[0][0]
                print(f"\n  MENTAT_DISTRO is set, so not asking: using {pick}.")
                return pick, False
            print("\n  MENTAT_DISTRO is set, so not asking: installing AlmaLinux-10.")
            return INSTALLABLE[1], True
        if wanted in {w.replace(" ", "") for w in RHEL_NAMES}:
            if reds:
                pick = _best(reds) or reds[0][0]
                print(f"\n  MENTAT_DISTRO is set, so not asking: using {pick}.")
                return pick, False
            print("\n  MENTAT_DISTRO is set, so not asking: installing AlmaLinux-10.")
            return INSTALLABLE[1], True
        if wanted in UBUNTU_NAMES:
            if ubuntus:
                pick = "Ubuntu" if any(n == "Ubuntu" for n, _ in ubuntus) and not any(d for _, d in ubuntus) else (_best(ubuntus) or ubuntus[0][0])
                print(f"\n  MENTAT_DISTRO is set, so not asking: using {pick}.")
                return pick, False
            print("\n  MENTAT_DISTRO is set, so not asking: installing Ubuntu.")
            return INSTALLABLE[0], True
        valid = ", ".join(t for t, _, _ in choices)
        print(f"  MENTAT_DISTRO={raw_wanted} is not recognised (use {valid}); ignoring it.")

    if dry_run:
        return default, False
    if assume_yes and not (sys.stdin and sys.stdin.isatty()):
        print(f"\n  --yes without a terminal, so not asking which WSL Linux to use: {default}. (MENTAT_DISTRO=AlmaLinux-10 picks another.)")
        return default, False
    print("\nWhich WSL Linux should mentat use?")
    for i, (_, _, label) in enumerate(choices, 1):
        print(f"  {i}) {label}")
    rhel_compact = {w.replace(" ", "") for w in RHEL_NAMES}
    for _ in range(3):
        answer = read_line("Choice [1]: ")
        if answer is None:
            print(f"\n  Nobody could answer here (no terminal), so using {default}. (MENTAT_DISTRO=AlmaLinux-10 picks another.)")
            return default, False
        ans = answer.strip().lower()
        if ans == "":
            return choices[0][0], choices[0][1]
        if ans.isdigit() and 1 <= int(ans) <= len(choices):
            t, inst, _ = choices[int(ans) - 1]
            return t, inst
        compact = ans.replace(" ", "")
        for t, inst, _ in choices:
            if ans == t.lower() or compact == t.lower().replace(" ", ""):
                return t, inst
        if compact in rhel_compact:
            for t, inst, _ in choices:
                if t == INSTALLABLE[1] or RHEL_FAMILY.match(t):
                    return t, inst
        if compact in UBUNTU_NAMES:
            for t, inst, _ in choices:
                if t == INSTALLABLE[0] or t.startswith("Ubuntu-"):
                    return t, inst
        print(f"  Type 1-{len(choices)} (or Enter for {default}).")
    print(f"  No valid choice after three tries, so using {default}.")
    return default, False


def paste_again(pick: str = "") -> str:
    """The line that starts setup once more. After a restart nothing in the window shows it, and nothing knows what was set."""
    keep = {"MENTAT_REF": os.environ.get("MENTAT_REF", ""), "MENTAT_YES": "1" if os.environ.get("MENTAT_YES") == "1" else "", "MENTAT_DISTRO": pick}
    env = "".join(f"$env:{name}='{value.replace(chr(39), chr(39) * 2)}'; " for name, value in keep.items() if value)
    return f"open PowerShell and paste this line:\n\n    {env}{INSTALLER}\n"


def ensure_wsl(r: Runner, assume_yes: bool = False) -> bool:
    """Returns True when the distro is ready to use; False when the person must finish a step first.

    Judged by what exists afterwards (is the distro listed, does it have a user), never by the exit code."""
    global DISTRO
    installed = distros()
    installed_set = set(installed)
    rows = [row for row in wsl_list() if row[0] in installed_set] or [(n, n == DISTRO, 2) for n in installed]
    target, needs_install = choose_distro(rows, assume_yes, r.dry_run)
    if not needs_install:
        DISTRO = target
    if needs_install:
        image = target
        if image == INSTALLABLE[1] and not has_avx2():
            print(f"\n  This processor is too old for AlmaLinux 10, take Ubuntu: {paste_again(INSTALLABLE[0])}")
            return False
        use_name = image in DISTRO_NAMES and wsl_supports_name()
        DISTRO = DISTRO_NAMES[image] if use_name else image
        install_cmd = ["wsl.exe", "--install", "-d", image, *(["--name", DISTRO] if use_name else []), "--no-launch"]
        print(f"\n[1/3] Installing WSL with {DISTRO} (Windows may ask for permission)")
        fetch = {"says": f"Getting {DISTRO}, which can take some minutes", "env": {"WSL_UTF8": "1"}}
        res = r.run(install_cmd, check=False, **fetch)  # never opens a Linux shell
        if r.dry_run:
            return True
        if DISTRO not in distros() and image != "Ubuntu" and res.returncode != 0 and wsl_list():
            # WSL already works but may be too old for this image: update it once and retry (this stops running distros)
            print("  AlmaLinux 10 needs a newer WSL. The update stops any running WSL distro.")
            r.run(["wsl.exe", "--update"], check=False, says="Updating WSL", env={"WSL_UTF8": "1"})
            use_name = image in DISTRO_NAMES and wsl_supports_name()
            DISTRO = DISTRO_NAMES[image] if use_name else image
            install_cmd = ["wsl.exe", "--install", "-d", image, *(["--name", DISTRO] if use_name else []), "--no-launch"]
            res = r.run(install_cmd, check=False, **fetch)
        if DISTRO not in distros() and image == "Ubuntu":
            register_with_launcher()
        if DISTRO not in distros():
            if res.returncode == 0:
                print(f"\n  Windows needs a restart before it can install {DISTRO}. Restart, then {paste_again(image)}")
            elif DISTRO == "Ubuntu":
                print(f"{WSL_BLOCKED}\n  To try again, {paste_again(image)}")
            else:
                print(f"\n  Could not install {DISTRO}. If Windows asked for a restart, restart first. Otherwise run 'wsl --update' in PowerShell.\n"
                      f"  Then {paste_again(image)}\n  For Ubuntu instead, write 'Ubuntu' in place of '{image}'.\n")
            return False
    if next((v for n, _, v in wsl_list() if n == DISTRO), 2) == 1:  # covers an existing distro and the one just installed
        print(f"\n  {DISTRO} runs on WSL 1, which mentat can't use. Run: wsl --set-version {DISTRO} 2")
        print(f"  Then {paste_again()}")
        return False
    if r.dry_run:
        return True
    first = _wsl("--", "id", "-un")
    if first.returncode and first.stdout.strip():  # what wsl.exe itself says; without a word, making the user shows what is wrong
        print(f"\n  {DISTRO} doesn't start. WSL says:\n\n    " + "\n    ".join(first.stdout.split("\n")).strip() + "\n")
        if DISTRO.lower() in ALMA10_NAMES:
            print("  AlmaLinux 10 needs a processor with AVX2. Ubuntu runs without it.\n")
        print(f"  Once it's fixed, {paste_again()}")
        return False
    if not has_user(whoami(first)):
        if not create_user(r):
            print(f"\n  Could not set up the Linux user: {DISTRO} has no account with a password that mentat can use yet. The lines above may say why.\n  To try again, {paste_again()}")
            return False
        print(f"  {DISTRO} is ready.")
    return True


def inner_source(source: str) -> str:
    """A local Windows path must be turned into a WSL path; other sources pass through."""
    p = Path(source)
    if p.exists():
        out = _wsl("--", "wslpath", "-a", str(p.resolve()).replace("\\", "/"))
        return out.stdout.strip() or source
    return source


def setup_command(src: str, forward: list[str]) -> str:
    """Run setup from `src` with uvx. A release can be older than a mentat installed from main, so when
    `src` is a release wheel and the mentat in Linux is newer, that one runs setup and is kept."""
    args = "".join(" " + shlex.quote(a) for a in forward)
    # On mentat's own Python, as install.sh. The settings go to uv alone: mentat and what it starts would get them too
    own = 'UV_PYTHON_INSTALL_DIR="$HOME/.local/share/mentat/python" UV_PYTHON_PREFERENCE=only-managed uv python'
    want = shlex.quote(release.PYTHON[1])
    old = "An old uv doesn't know this Python: run 'uv self update' in Linux, then this again."
    fetch = f"{{ (cd / && {own} install --quiet --no-bin {want}) || {{ echo \"{old}\" >&2; false; }}; }} && python=$({own} find --system {want}) && uvx --quiet --no-cache --python \"$python\" --from {shlex.quote(src)} mentat setup --from-windows{args} --source {shlex.quote(src)}"
    wheel = re.search(r"/mentat-([0-9.]+)-py3-none-any\.whl$", src) if src.startswith(RELEASES) else None
    if not wheel:
        return fetch
    return (
        f"new={wheel[1]}; have=$(\"$HOME/.local/bin/mentat\" --version 2>/dev/null) || have=; newer=; "
        "if [ -n \"$have\" ] && [ \"$have\" != \"$new\" ] "
        "&& [ \"$(printf '%s\\n' \"$new\" \"$have\" | sort -V | tail -n 1)\" = \"$have\" ]; then "
        # PyPI has another program named mentat, at 1.x: only ours has this option
        "case \"$(\"$HOME/.local/bin/mentat\" setup --help </dev/null 2>/dev/null || :)\" in *--skip-vscode*) newer=1 ;; "
        "*) echo \"Replacing ~/.local/bin/mentat ($have) in Linux: it is a different program with the same name.\" ;; esac; fi; "
        "if [ -n \"$newer\" ]; then "
        "echo \"Keeping mentat $have in Linux: it is newer than the release ($new).\"; "
        f"\"$HOME/.local/bin/mentat\" setup --from-windows{args}; else {fetch}; fi"
    )


def run_inside(r: Runner, source: str, forward: list[str]) -> int:
    print(f"\n[2/3] Running setup inside WSL ({DISTRO})")
    src = inner_source(source) if not r.dry_run else source
    yes = "export MENTAT_YES=1; " if "--yes" in forward else ""
    script = (
        yes + "set -e; "
        f"{git_install()} "
        "(command -v uv >/dev/null || [ -x \"$HOME/.local/bin/uv\" ]) || { echo '  Installing uv, which fetches mentat...'; "
        "quiet bash -o pipefail -c 'curl -LsSf https://astral.sh/uv/install.sh | sh' || { echo 'uv did not install, see above. Run setup again.'; exit 1; }; }; "
        "export PATH=\"$HOME/.local/bin:$PATH\"; "
        + setup_command(src, forward)
    )
    user = [] if r.dry_run else ["-u", whoami() or "root"]  # the configured user, explicitly
    if user == ["-u", "root"]:
        user = []
    res = r.run(["wsl.exe", "-d", DISTRO, *user, "--cd", "~", "--exec", "bash", "-lc", script],  # --exec: no outer shell expands the $ in the script
                check=False, quiet=True)
    return res.returncode


def setup(r: Runner, source: str | None, forward: list[str], assume_yes: bool = False) -> int:
    select_distro()
    if not ensure_wsl(r, assume_yes):
        return 0
    ensure_network(r)
    rc = run_inside(r, source or DEFAULT_SOURCE, forward)
    if rc != 0:
        print("\n  Setup inside WSL failed; see the messages above.")
        return rc
    print("\n[3/3] Done. Open it: search for \"mentat\" in the Start menu.")
    print(f"  In a terminal: open {DISTRO} from the Start menu (or run: wsl -d {DISTRO}), then run mentat")
    if DISTRO == "almalinux10-rhel":
        print(ALMA_NOTE)
    return 0
