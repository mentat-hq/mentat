"""Setup and update install what Sietch's sandbox needs (bubblewrap), so that it is on without anybody looking for it.

A password is asked for only when the package is missing, and an update asks once: a person who declined isn't asked by the
next one. Where Ubuntu 24.04 blocks it, setup offers to allow it. That changes a security setting, so only the person's own
answer in a terminal counts. Any other limit of the system is said and left alone."""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

from . import approvals, offline, sietch
from .system import Runner, sudo_prefix

ON = "Sandbox on: commands you haven't approved run in a closed box"


def _declined() -> Path:
    return Path.home() / ".local" / "share" / "mentat" / "no-bubblewrap"


def _commands(quiet: bool) -> list[list[str]]:
    """What installs it. `quiet`: nobody can type a password, so sudo gives up at once, and the lists aren't fetched first."""
    su = sudo_prefix(non_interactive=quiet)
    if shutil.which("apt-get"):
        return [*([] if quiet else [[*su, "apt-get", "update", "-q"]]), [*su, "apt-get", "install", "-y", "bubblewrap"]]
    return [[*su, "dnf", "install", "-y", "bubblewrap"]] if shutil.which("dnf") else []


def install(r: Runner, asked: bool = True, question: bool = True) -> str:
    """Install bubblewrap if it is missing, then try the sandbox. Returns why it is off, or "". `asked`: the person ran setup
    or `mentat sietch on`, not an update. `question`: not with --yes. Never raises: mentat works without it."""
    why, mark = sietch.missing(), _declined()
    if why and sys.platform.startswith("linux") and not shutil.which("bwrap"):
        password = sudo_prefix()[:1] == ["sudo"]
        quiet = password and not sys.stdin.isatty()
        commands = [] if offline.is_on() else _commands(quiet)
        if not commands:
            return "Install the package bubblewrap to turn it on. mentat can't do it here: " + (
                "downloads are off (mentat offline off)" if offline.is_on() else "it only knows apt-get and dnf")
        if not asked and password and not quiet and mark.exists():
            return why
        try:
            if not quiet and not r.dry_run:
                print("  Sietch, the protection around commands, needs the package bubblewrap.")
            if password and not quiet and not r.dry_run:
                mark.parent.mkdir(parents=True, exist_ok=True)
                mark.touch()  # before the password: closing the window counts as a no too
            for cmd in commands:
                r.run(cmd, check=False, says="Installing it" if "install" in cmd else "Reading the list of packages")
        except (OSError, KeyboardInterrupt):
            print()
        if r.dry_run:
            return ""
        approvals._BWRAP_OK.clear()
        why = sietch.missing()
        if why and asked and not shutil.which("bwrap"):
            why = "The package bubblewrap wasn't installed, see above"
    if why and asked and shutil.which("bwrap") and sietch.blocked():
        why = _allow(r, question) or why
        if r.dry_run or not sietch.missing():
            why = ""
    if not why and not r.dry_run:
        why = sietch.gap()
        mark.unlink(missing_ok=True)
    return why


def _allow(r: Runner, question: bool) -> str:
    """Ask, then load Ubuntu's own AppArmor profile for bubblewrap, the one that newer releases bring. Only that file: its
    package has rules for some twenty other programs too. Taken back if the sandbox doesn't start with it."""
    if not (shutil.which("apt-get") and shutil.which("apparmor_parser")):
        return "This system's AppArmor blocks bubblewrap. Give bubblewrap a profile that allows user namespaces, then run: mentat sietch on"
    if offline.is_on():
        return "Ubuntu blocks bubblewrap here. Allowing it needs a download, and downloads are off (mentat offline off)"
    if not question or not sys.stdin.isatty():
        return ""  # nobody to answer: the reason names the command
    su, rule = sudo_prefix(), sietch.PROFILE
    half = Path(rule + "~")  # until it is loaded; AppArmor skips files with that ending when the computer starts
    print("  This Ubuntu blocks bubblewrap, so commands would run without the closed box.\n"
          "  mentat can add Ubuntu's own rule that allows it, as newer Ubuntu releases do. It changes a security setting of this computer:\n"
          f"  {rule}. Some Flatpak apps were reported to break with it on 24.04.\n"
          f"  To undo it: {' '.join([*su, 'apparmor_parser', '-R', rule])} && {' '.join([*su, 'rm', rule])}")
    try:
        if not r.dry_run and input("  Add it? [Y/n] ").strip().lower() not in ("", "y", "yes"):
            return "Ubuntu blocks bubblewrap here. To allow it later, run: mentat sietch on"
        with tempfile.TemporaryDirectory() as tmp:
            r.run(["sh", "-c", 'cd "$1" && apt-get -q download apparmor-profiles && dpkg-deb -x apparmor-profiles_*.deb .', "sh", tmp], check=False, says="Downloading the rule")
            got = Path(tmp, "usr/share/apparmor/extra-profiles", Path(rule).name)
            text = got.read_text() if got.is_file() and not got.is_symlink() else ""  # read here: root opens nothing in a folder of ours
        if not text and not r.dry_run:
            return "Ubuntu's rule for bubblewrap couldn't be downloaded. Try again later: mentat sietch on"
        # One command, so one password
        done = r.run([*su, "sh", "-c", 'cat > "$1~" && chmod 644 "$1~" && apparmor_parser -r "$1~" && mv "$1~" "$1"', "sh", rule], check=False, quiet=True, input=text)
        approvals._BWRAP_OK.clear()
        if r.dry_run or approvals.sandbox_ready() and not half.exists():
            return ""
        if done.returncode and not Path(rule).exists() and not half.exists():
            return "Ubuntu's rule wasn't added. To try again, run: mentat sietch on"
    except (OSError, EOFError, KeyboardInterrupt):
        print()
        approvals._BWRAP_OK.clear()
        if not half.exists() and (approvals.sandbox_ready() or not Path(rule).exists()):
            return ""
    try:
        r.run([*su, "sh", "-c", 'apparmor_parser -R "$1" 2>/dev/null || apparmor_parser -R "$1~"; rm -f "$1" "$1~"', "sh", rule], check=False)
    except (OSError, KeyboardInterrupt):
        print()
    approvals._BWRAP_OK.clear()
    if half.exists() or Path(rule).exists():
        return f"Ubuntu's rule for bubblewrap is only half set up. Remove it: {' '.join([*su, 'rm', '-f', rule, str(half)])}, then restart the computer"
    return "Ubuntu's rule for bubblewrap was taken back. To try again, run: mentat sietch on"
