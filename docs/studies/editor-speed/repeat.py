#!/usr/bin/env python3
"""Short repeat of race.py that closes three gaps, about 25 minutes.

  same    typing in the 5,000-line file, every editor on an empty line of the same kind, completion off everywhere,
          Sublime with its default drawing and with OpenGL. 3 rounds of 100 keys.
  cause   Zed in Python files of 5,000, 100,000 and 750,000 lines and in the same 750,000 lines as plain text,
          one key every 3 seconds, so nothing queues up. 30 keys each.

Run:  uv run --with python-xlib --with numpy --with pillow python repeat.py [same] [cause]
"""
import json, os, random, re, shutil, signal, statistics as S, subprocess, sys, tempfile, threading, time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from Xlib import X, XK
from Xlib.ext import xtest
import race

OUT = race.OUT = race.HERE / "out-repeat"
KEYS, ROUNDS, SLOW = int(os.environ.get("RACE_KEYS", 100)), int(os.environ.get("RACE_ROUNDS", 3)), int(os.environ.get("RACE_SLOW_KEYS", 30))
STRIP = dict(x=60, y=260, w=840, h=80)
LINE = {"zed": 8}  # its lines are taller. 8 and 12 are both empty lines inside the strip


def start(sc, name, file, port):
    home = Path(tempfile.mkdtemp(prefix="race-"))
    env = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "WAYLAND_SOCKET")}
    env |= {"DISPLAY": sc.name, "HOME": str(home), "XDG_CONFIG_HOME": f"{home}/.config", "XDG_DATA_HOME": f"{home}/.data",
            "XDG_CACHE_HOME": f"{home}/.cache", "XDG_SESSION_TYPE": "x11", "GDK_BACKEND": "x11"}
    if race.SOFT:
        env |= {"LIBGL_ALWAYS_SOFTWARE": "1", "ZED_ALLOW_EMULATED_GPU": "1", "ZED_ALLOW_ROOT": "true"}
    cmd = race.command(name.removesuffix("-opengl"), file, home, port)
    if name == "sublime-opengl":
        f = home / ".config/sublime-text/Packages/User/Preferences.sublime-settings"
        f.write_text(json.dumps(json.loads(f.read_text()) | {"hardware_acceleration": "opengl"}))
    return home, subprocess.Popen(cmd, env=env, cwd=home, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def settle(sc, least):
    """Wait until the picture has been still for 5 seconds."""
    t0, last, quiet = time.time(), None, time.time()
    most = least + 60
    while time.time() - t0 < most and (time.time() - t0 < least or time.time() - quiet < 5):
        sc.fit()
        b = sc.grab()
        if b != last:
            last, quiet = b, time.time()
        time.sleep(.2)


def chord(sc, *names):
    codes = [sc.d.keysym_to_keycode(XK.string_to_keysym(n)) for n in names]
    for c in codes:
        xtest.fake_input(sc.d, X.KeyPress, c)
    for c in reversed(codes):
        xtest.fake_input(sc.d, X.KeyRelease, c)
    sc.d.sync()


def stop(p, home):
    for s in (signal.SIGTERM, signal.SIGKILL):
        for q in Path("/proc").iterdir():
            if q.name.isdigit():
                try:
                    if race.mine(q, p.pid, home):
                        os.kill(int(q.name), s)
                except OSError:
                    pass
        time.sleep(1)
    p.wait(5)
    shutil.rmtree(home, ignore_errors=True)


def typing(sc, name, file, port, keys, pause, warm=8, cap=3):
    home, p = start(sc, name, file, port)
    row = {"editor": name, "file": file.name, "lines": sum(1 for _ in open(file)), "warm_s": warm}
    try:
        settle(sc, warm)
        sc.click(640, 300)
        time.sleep(1)
        chord(sc, "Control_L", "Home")
        time.sleep(1.5)
        for _ in range(LINE.get(name, 12) - 1):
            sc.key("Down")
            time.sleep(.08)
        time.sleep(2)
        took, moved, late = [], 0, 0
        skip = 0 if pause > 1 else 10  # the first keys after a start are slower everywhere
        for i in range(keys + skip):
            a = sc.grab(**STRIP)
            time.sleep(pause if pause > 1 else random.uniform(.08, .16))
            b = sc.grab(**STRIP)
            moved += a != b
            t = time.perf_counter()
            sc.key("asdf"[i % 4])
            while sc.grab(**STRIP) == b and time.perf_counter() - t < cap:
                pass
            dt = (time.perf_counter() - t) * 1000
            if i >= skip:
                took.append(round(dt, 1))
                late += dt >= cap * 1000
            if i == min(9, keys - 1):
                sc.picture(OUT / f"{name}-{file.name}.png")
            if i % 20 == 19 and pause < 1:  # keep the line inside the strip
                for _ in range(20):
                    sc.key("BackSpace")
                    time.sleep(.02)
                time.sleep(.6)
        row |= {"typing_ms": took, "median": round(S.median(took), 1), "p95": sorted(took)[int(len(took) * .95) - 1], "min": min(took), "max": max(took),
                "moved_by_itself": moved, "missed": late, "drawing": race.drawing(p.pid, home)}
        if name == "zed":
            log = next(home.rglob("Zed.log"), None)
            if log:
                shutil.copy(log, OUT / f"zed-{file.name}-{warm}.log")
            row["zed_says"] = [x[:300] for x in log.read_text(errors="replace").splitlines() if re.search(r"zed version|starting zed|adapter|using gpu|gpu context|device_name|llvmpipe", x, re.I)][:6] if log else []
    except Exception as e:
        row["error"] = repr(e)
    finally:
        stop(p, home)
    print({k: v for k, v in row.items() if k not in ("typing_ms", "drawing", "zed_says")}, flush=True)
    return row


def main():
    what = sys.argv[1:] or ["same", "cause"]
    OUT.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="race-files-"))
    race.make_files(work)
    text = (work / "big.py").read_text().splitlines(True)
    (work / "mid.py").write_text("".join(text[:100_000]))
    (work / "big.txt").write_text("".join(text))
    for f in (race.HERE / "cm").iterdir():
        shutil.copy(f, work)
    quiet = type("Q", (SimpleHTTPRequestHandler,), {"log_message": lambda *a: None})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(quiet, directory=str(work)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    sc, rows = race.Screen(), []
    soft = "falling back to sw" in (OUT / "xwayland.log").read_text()
    if soft and not race.SOFT:
        sc.p.terminate()
        sys.exit("Xwayland draws in software here, so the numbers would mean nothing.")
    info = {"cpu": os.cpu_count(), "load_before": os.getloadavg(),
            "versions": {n: race.tell(race.BIN[n], "--version").split("\n")[0] for n in ("codemirror", "sublime") if race.BIN[n]}}
    code = Path(race.BIN["vscode"] or "/nope").resolve().parent / "resources/app/package.json"
    info["versions"]["vscode"] = json.loads(code.read_text())["version"] if code.is_file() else "look it up"

    def save(row):
        rows.append(row)
        (OUT / "results.json").write_text(json.dumps({"info": info, "rows": rows}, indent=1))

    try:
        if "same" in what:
            names = [n for n in ("codemirror", "vscode", "zed", "sublime", "sublime-opengl") if race.BIN[n.removesuffix("-opengl")]]
            for r in range(ROUNDS):
                random.shuffle(names)
                for n in names:
                    save(typing(sc, n, work / "small.py", srv.server_port, KEYS, 0) | {"part": "same", "round": r})
        if "cause" in what and race.BIN["zed"]:
            for f, warm in (("small.py", 20), ("mid.py", 20), ("big.py", 20), ("big.txt", 20), ("big.py", 75)):
                save(typing(sc, "zed", work / f, srv.server_port, SLOW, 3, warm, 10) | {"part": "cause"})
    finally:
        sc.p.terminate()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
