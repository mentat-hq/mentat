"""The whole `mentat setup` on a Windows PC that has neither WSL nor VS Code, then `mentat doctor` on both sides.

Run by .github/workflows/wsl-setup.yml. It answers setup's questions the way a person does, in a console of its own,
because the Linux password is asked for only there. It changes the computer it runs on: only for a throwaway one.
    uvx --with pywinpty==3.1.2 python scripts/wsl_setup_check.py dist/mentat-X.whl
"""
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

MODEL = "qwen3.5:4b"  # the smallest one mentat has (3.4 GB)
password = secrets.token_hex(8)
ANSWERS = [(r"Choice \[1\]: ?$", "", "Enter for Ubuntu"), (r"(?i)new password: ?$", password, "a password")]
ESCAPES = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")

CURSOR = "\x1b[6n"  # "where is the cursor?"


def console(cmd: list[str]) -> int:
    """Run cmd in a Windows console, print what it shows, and answer the questions in ANSWERS."""
    from winpty import PtyProcess
    p, new = PtyProcess.spawn(cmd, dimensions=(50, 200)), ""  # new: the text since the last answer
    while True:
        try:
            text = p.read(4096)
        except EOFError:
            return p.wait()
        print(ESCAPES.sub("", text), end="", flush=True)
        new = (new + text)[-4000:]
        if CURSOR in new:  # a real terminal answers this; without it, wsl.exe started inside WSL waits forever
            print("<cursor position>", flush=True)
            p.write("\x1b[1;1R")
            new = new.replace(CURSOR, "")
        for question, answer, what in ANSWERS:
            if re.search(question, ESCAPES.sub("", new).rstrip("\r\n")):
                print(f"<{what}>", flush=True)
                p.write(answer + "\r")
                new = ""


def run(cmd: str) -> tuple[int, str]:
    print(f"\n$ {cmd}", flush=True)
    out = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=900)
    text = out.stdout.decode("utf-8", "replace").replace("\x00", "")
    print(text, f"(exit code {out.returncode})", flush=True)
    return out.returncode, text


def flawed(text: str) -> bool:
    """A warning counts too: without the sandbox or the extension, doctor only warns."""
    return "[fail]" in text or "[warn]" in text


def main() -> int:
    wheel = str(Path(sys.argv[1]).resolve())
    problems = []
    os.environ.update(UV_NO_PROGRESS="1", WSLENV="UV_NO_PROGRESS")  # a readable log, also inside WSL
    code = console(["uvx", "--from", wheel, "mentat", "setup", "--yes", "--model", MODEL, "--source", wheel])
    if code != 0:
        problems.append(f"setup ended with {code}")
    run("wsl --terminate Ubuntu")  # doctor then has to start the engine by itself, as after a restart of the PC
    code, text = run(f'uvx --from "{wheel}" mentat doctor')
    if code != 0 or flawed(text):
        problems.append(f"doctor on Windows isn't all fine (exit code {code})")
    inside = re.search(r"Run inside WSL for the rest: +(.+)", text)
    if not inside:
        problems.append("doctor on Windows doesn't say how to run it in WSL")
    else:
        code, text = run(inside[1].strip() + " --speed")
        if code != 0 or flawed(text) or "All good." not in text:
            problems.append(f"doctor inside WSL isn't all fine (exit code {code})")
        _, text = run(inside[1].split(" -- ")[0] + " -- cat ~/.config/mentat/settings.json")
        if MODEL not in text:
            problems.append(f"the picked model {MODEL} isn't saved inside WSL")
    for p in problems:
        print(f"::error::{p}")
    print("FAILED" if problems else "Setup and both doctors are fine.")
    return bool(problems)


if __name__ == "__main__":
    sys.exit(main())
