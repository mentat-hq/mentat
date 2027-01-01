"""Films a JMP script becoming saved analyses, in a plain terminal: real commands of this checkout, as FOLDER/jmp-script.cast.json for film_cast.mjs."""
import fcntl
import json
import os
import pty
import select
import struct
import sys
import tempfile
import termios
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COLS, ROWS = 104, 35
SCRIPT = """// Tablet review, every Monday
dt = Open( "tablets.csv" );
dt << Select Where( :moisture_pct > 3 );
dt << Delete Rows;
New Window( "Tablet review",
  V List Box(
    Button Box( "Hardness by dryer",
      dt << Oneway( Y( :hardness_n ), X( :dryer ) ) ),
    Button Box( "Hardness by press",
      dt << Oneway( Y( :hardness_n ), X( :press ) ) )
  )
);
"""
STEPS = [("cat review.jsl", "sam@laptop", 3.2), ("mentat convert review.jsl", "To list them", 3), ("clear; mentat run hardness-by-dryer.mentat", "leave_out left out", 6)]


def main(to: Path) -> None:
    sys.path.insert(0, str(ROOT / "src"))
    from mentat.erg import demo
    home = Path(tempfile.mkdtemp(prefix="mentat-film-"))
    work = home / "tablets"
    work.mkdir()
    (work / "tablets.csv").write_text(demo.rows(), encoding="utf-8")
    (work / "review.jsl").write_text(SCRIPT, encoding="utf-8")
    (home / "rc").write_text("PS1='\\[\\e[01;32m\\]sam@laptop\\[\\e[00m\\]:\\[\\e[01;34m\\]\\w\\[\\e[00m\\]$ '\n"
                             f"mentat() {{ PYTHONPATH={ROOT}/src {ROOT}/.venv/bin/python -m mentat \"$@\"; }}\n", encoding="utf-8")
    env = {"HOME": str(home), "PATH": os.environ["PATH"], "TERM": "xterm-256color", "COLORTERM": "truecolor", "LANG": "C.UTF-8"}
    pid, fd = pty.fork()
    if not pid:
        os.chdir(work)
        os.execvpe("bash", ["bash", "--noprofile", "--rcfile", str(home / "rc")], env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
    cast, began, said = [], time.monotonic(), ""

    def read(seconds: float, want: str = "") -> None:
        nonlocal said
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if select.select([fd], [], [], 0.02)[0]:
                text = os.read(fd, 65536).decode("utf-8", "replace")
                cast.append([round(time.monotonic() - began, 3), text])
                said += text
            if want and want in said:
                return
        if want:
            raise SystemExit(f"waited for {want}: {said}")

    read(1)
    os.write(fd, b"clear\r")
    read(0.5)
    cast[:] = [[0, "\x1b[2J\x1b[H" + cast[-1][1].rsplit("\x1b[2J", 1)[-1]]]  # the film begins with an empty screen
    began = time.monotonic()
    read(0.6)
    for command, until, rest in STEPS:
        for letter in command:
            os.write(fd, letter.encode())
            read(0.045)
        read(0.25)
        said = ""
        os.write(fd, b"\r")
        read(60, until)
        read(rest)
    os.close(fd)
    to.mkdir(parents=True, exist_ok=True)
    (to / "jmp-script.cast.json").write_text(json.dumps({"cols": COLS, "rows": ROWS, "cast": cast}), encoding="utf-8")


main(Path(sys.argv[1]))
