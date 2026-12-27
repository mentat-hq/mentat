#!/usr/bin/env python3
"""Editor speed race on a real screen: CodeMirror in a Chromium app window, VS Code, Zed, Sublime Text.

Run from the desktop session:  uv run --with python-xlib --with numpy --with pillow python race.py [editors...]
Everything happens in one X window of its own (rootful Xwayland), so no key press can reach another window.
Results go to out/results.json, out/summary.txt and one picture per editor and file. Look at the pictures.

What is measured
  type   key press (XTest) until the pixels of the editor change, 200 keys per round, cursor blinking off
  open   program start with the file until its text is on the screen (cold program, warm disk cache)
  memory PSS of the program's processes after opening
"""
import json, os, random, shutil, signal, statistics as S, subprocess, sys, tempfile, threading, time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import numpy as np
from PIL import Image
from Xlib import X, XK, display
from Xlib.ext import xtest

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
W, H = 1280, 800
KEYS, ROUNDS = int(os.environ.get("RACE_KEYS", 200)), int(os.environ.get("RACE_ROUNDS", 3))
SMALL, BIG = 5_000, 750_000
SETTLE = float(os.environ.get("RACE_SETTLE", 8))
SOFT = os.environ.get("RACE_SOFTWARE") == "1"  # only for trying the script on a machine without a graphics card


def which(*names):
    return next((p for n in names if (p := shutil.which(n) or (n if os.path.isabs(n) and os.path.exists(n) else None))), None)


BIN = {
    "codemirror": os.environ.get("RACE_CHROMIUM") or which("google-chrome", "chromium", "chromium-browser"),
    "vscode": os.environ.get("RACE_CODE") or which("/usr/share/code/code", "/snap/code/current/usr/share/code/code", "code"),
    "zed": os.environ.get("RACE_ZED") or which(str(HERE / "zed.app/libexec/zed-editor"), "zed-editor"),
    "sublime": os.environ.get("RACE_SUBLIME") or which(str(HERE / "sublime_text/sublime_text"), "/opt/sublime_text/sublime_text"),
}


def make_files(work):
    body = [f"def step_{i % 977}(value, scale={i % 13}):  # line {i} of the test file\n" if i % 4 == 0 else
            f"    total_{i % 31} = value * scale + {i}\n" if i % 4 == 1 else
            f"    return total_{(i - 1) % 31}\n" if i % 4 == 2 else "\n" for i in range(BIG)]
    (work / "small.py").write_text("".join(body[:SMALL]))
    (work / "big.py").write_text("".join(body))


def command(name, file, home, port):
    """argv for one cold start with a fresh profile"""
    path = home / file.name
    shutil.copy(file, path)
    if name == "codemirror":
        return [BIN[name], f"--user-data-dir={home}/p", "--no-first-run", "--no-default-browser-check", "--ozone-platform=x11",
                f"--window-size={W},{H}", "--window-position=0,0", *(["--no-sandbox"] if os.geteuid() == 0 else []),
                f"--app=http://127.0.0.1:{port}/i.html?f={file.name}"]
    if name == "vscode":
        u = home / "p/User"
        u.mkdir(parents=True)
        (u / "settings.json").write_text(json.dumps({
            "editor.cursorBlinking": "solid", "editor.minimap.enabled": False, "workbench.startupEditor": "none",
            "telemetry.telemetryLevel": "off", "update.mode": "none", "security.workspace.trust.enabled": False,
            "chat.disableAIFeatures": True, "workbench.secondarySideBar.defaultVisibility": "hidden",
            "editor.quickSuggestions": {"other": "off"}, "extensions.autoCheckUpdates": False}))
        return [BIN[name], f"--user-data-dir={home}/p", f"--extensions-dir={home}/x", "--ozone-platform=x11", "--skip-welcome",
                "--disable-extensions", "--password-store=basic", *(["--no-sandbox"] if os.geteuid() == 0 else []), str(path)]
    if name == "zed":
        c = home / ".config/zed"
        c.mkdir(parents=True)
        (c / "settings.json").write_text(json.dumps({
            "cursor_blink": False, "telemetry": {"diagnostics": False, "metrics": False}, "auto_update": False,
            "session": {"trust_all_worktrees": True, "restore_unsaved_buffers": False}, "restore_on_startup": "none",
            "show_completions_on_input": False, "disable_ai": True, "enable_language_server": False, "autosave": "off"}))
        return [BIN[name], str(path)]
    c = home / ".config/sublime-text/Packages/User"
    c.mkdir(parents=True)
    (c / "Preferences.sublime-settings").write_text(json.dumps({
        "caret_style": "solid", "auto_complete": False, "hot_exit": "disabled", "remember_open_files": False,
        "update_check": False, "draw_minimap": False}))
    return [BIN[name], "--new-window", "--wait", str(path)]


class Screen:
    """One X screen of our own, shown as a window on the person's screen."""

    def __init__(self, num=77):
        self.name = f":{num}"
        env = dict(os.environ)
        if not env.get("WAYLAND_DISPLAY"):
            sys.exit("No Wayland session here. Do not run this in the desktop's own X screen: key presses would reach other windows.")
        self.p = subprocess.Popen(["Xwayland", self.name, "-geometry", f"{W}x{H}", "-nolisten", "tcp", "-noreset"],
                                  env=env, stderr=open(OUT / "xwayland.log", "w"))
        for _ in range(100):
            time.sleep(.1)
            try:
                self.d = display.Display(self.name)
                break
            except Exception:
                pass
        else:
            sys.exit("Xwayland did not start, see out/xwayland.log")
        self.root = self.d.screen().root
        self.d.change_keyboard_control(auto_repeat_mode=X.AutoRepeatModeOff)

    def grab(self, x=100, y=120, w=800, h=400):
        return self.root.get_image(x, y, w, h, X.ZPixmap, 0xffffffff).data

    def picture(self, path):
        r = self.root.get_image(0, 0, W, H, X.ZPixmap, 0xffffffff)
        Image.frombytes("RGB", (W, H), r.data, "raw", "BGRX").save(path)

    def windows(self):
        out = []
        for w in self.root.query_tree().children:
            try:
                a, g = w.get_attributes(), w.get_geometry()
                if a.map_state == X.IsViewable and g.width > 300 and g.height > 200:
                    out.append((w, g))
            except Exception:
                pass
        return out

    def fit(self):
        """No window manager here: put the program's window over the whole screen and give it the keyboard."""
        for w, g in self.windows()[-1:]:
            try:
                if (g.x, g.y, g.width, g.height) != (0, 0, W, H):
                    w.configure(x=0, y=0, width=W, height=H, border_width=0)
                w.set_input_focus(X.RevertToParent, X.CurrentTime)
                self.d.sync()
            except Exception:
                pass

    def key(self, name):
        k = self.d.keysym_to_keycode(XK.string_to_keysym(name))
        for t in (X.KeyPress, X.KeyRelease):
            xtest.fake_input(self.d, t, k)
        self.d.sync()

    def click(self, x, y):
        xtest.fake_input(self.d, X.MotionNotify, x=x, y=y)
        self.d.sync()
        for t in (X.ButtonPress, X.ButtonRelease):
            xtest.fake_input(self.d, t, 1)
            self.d.sync()
            time.sleep(.05)


def ink(buf, w=800, h=400):
    a = np.frombuffer(buf, np.uint8).reshape(h, w, 4)[:, :, :3].astype(int).sum(2)
    return abs(a - np.bincount(a.ravel()).argmax()) > 90


def mine(p, sid, home):
    if os.getpgid(int(p.name)) == sid or os.getsid(int(p.name)) == sid:
        return True
    return f"HOME={home}".encode() in (p / "environ").read_bytes().split(b"\0")


def pss(pgid, home):
    kb = 0
    for p in Path("/proc").iterdir():
        if p.name.isdigit():
            try:
                if mine(p, pgid, home):
                    kb += next(int(l.split()[1]) for l in open(p / "smaps_rollup") if l.startswith("Pss:"))
            except Exception:
                pass
    return kb // 1024


def drawing(sid, home):
    """Which graphics device the program holds open, and whether a software renderer is loaded."""
    dev, soft = set(), set()
    for p in Path("/proc").iterdir():
        if p.name.isdigit():
            try:
                if not mine(p, sid, home):
                    continue
                dev |= {t for f in (p / "fd").iterdir() if (t := os.readlink(f)).startswith(("/dev/nvidia", "/dev/dri", "/dev/kfd"))}
                soft |= {n for n in ("swiftshader", "lvp_icd", "libvulkan_lvp", "swrast") if n in (p / "maps").read_text()}
            except OSError:
                pass
    return {"device": sorted(dev), "software": sorted(soft)}


def tell(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def one(sc, name, file, port, keys, tag, wait):
    home = Path(tempfile.mkdtemp(prefix=f"race-{name}-"))
    env = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "WAYLAND_SOCKET")}
    env |= {"DISPLAY": sc.name, "HOME": str(home), "XDG_CONFIG_HOME": f"{home}/.config", "XDG_DATA_HOME": f"{home}/.data",
            "XDG_CACHE_HOME": f"{home}/.cache", "XDG_SESSION_TYPE": "x11", "GDK_BACKEND": "x11"}
    if SOFT:
        env |= {"LIBGL_ALWAYS_SOFTWARE": "1", "ZED_ALLOW_EMULATED_GPU": "1", "ZED_ALLOW_ROOT": "true"}
    cmd = command(name, file, home, port)
    t0 = time.perf_counter()
    p = subprocess.Popen(cmd, env=env, cwd=home, stdout=subprocess.DEVNULL, stderr=open(OUT / f"{name}.err", "w"), start_new_session=True)
    res = {"editor": name, "file": file.stem, "tag": tag}
    try:
        frames, last, fitted, quiet = [], None, 0, time.perf_counter()
        while (now := time.perf_counter()) - t0 < wait:
            if now - fitted > .25:
                sc.fit()
                fitted = now
            b = sc.grab()
            if b != last:
                last, quiet = b, now
                frames.append((now - t0, ink(b)))
            if len(frames) > 1 and ink(last).mean() > .005 and now - quiet > SETTLE:
                break
            time.sleep(.004)
        final = frames[-1][1]
        same = [t for t, f in frames if final.any() and (f & final).sum() / max(1, (f | final).sum()) > .9]
        res["open_ms"] = round(same[0] * 1000) if final.mean() > .005 else None
        res["memory_mb"] = pss(p.pid, home)
        res["drawing"] = drawing(p.pid, home)
        if keys:
            sc.click(640, 300)
            time.sleep(1)
            sc.key("End")
            time.sleep(.5)
            took, idle, missed, order = [], 0, 0, []
            for i in range(keys + 10):
                a = sc.grab(x=60, y=260, w=840, h=80)
                time.sleep(random.uniform(.08, .16))
                b = sc.grab(x=60, y=260, w=840, h=80)
                if a != b:
                    idle += 1
                t = time.perf_counter()
                sc.key("asdf"[i % 4])
                while sc.grab(x=60, y=260, w=840, h=80) == b and time.perf_counter() - t < 3:
                    pass
                dt = (time.perf_counter() - t) * 1000
                if i >= 10 and a == b:
                    took.append(dt)
                    order.append(round(dt, 1))
                    missed += dt >= 3000
                if i % 20 == 19:
                    if i < 20:
                        sc.picture(OUT / f"{name}-{file.stem}.png")
                    for _ in range(20):
                        sc.key("BackSpace")
                        time.sleep(.02)
                    time.sleep(.6)
            took.sort()
            t = time.perf_counter()
            for _ in range(20):
                sc.grab(x=60, y=260, w=840, h=80)
            grab = (time.perf_counter() - t) * 50
            res |= {"typing_order_ms": order, "typing_ms": [round(x, 1) for x in took], "median": round(S.median(took), 1), "p95": round(took[int(len(took) * .95) - 1], 1),
                    "max": round(took[-1], 1), "moved_by_itself": idle, "missed": missed, "one_grab_ms": round(grab, 2)}
        elif not (OUT / f"{name}-{file.stem}.png").exists():
            sc.picture(OUT / f"{name}-{file.stem}.png")
    except Exception as e:
        res["error"] = repr(e)
    finally:
        for s in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(p.pid, s)
            except OSError:  # gone, or a sandboxed child that is ending by itself
                pass
            for q in Path("/proc").iterdir():
                if q.name.isdigit():
                    try:
                        if mine(q, p.pid, home):
                            os.kill(int(q.name), s)
                    except OSError:
                        pass
            time.sleep(.7)
        p.wait()
        shutil.rmtree(home, ignore_errors=True)
    print({k: v for k, v in res.items() if not k.startswith("typing")}, flush=True)
    return res


def summary(rows):
    lines = [f"{'editor':<11} {'file':<6} {'open ms':>8} {'typing median':>14} {'p95 per round':>22} {'memory MB':>10} {'missed':>7}"]
    for n in BIN:
        for f in ("small", "big"):
            r = [x for x in rows if x["editor"] == n and x["file"] == f and "error" not in x]
            if not r:
                continue
            o = [x["open_ms"] for x in r if x.get("open_ms")]
            m = [x["median"] for x in r if "median" in x]
            lines.append(f"{n:<11} {f:<6} {round(S.median(o)) if o else '-':>8} {round(S.median(m), 1) if m else '-':>14} "
                         f"{' '.join(str(x['p95']) for x in r if 'p95' in x):>22} {round(S.median(x['memory_mb'] for x in r)):>10} {sum(x.get('missed', 0) for x in r):>7}")
    return "\n".join(lines)


def main():
    OUT.mkdir(exist_ok=True)
    names = sys.argv[1:] or [n for n in BIN if BIN[n]]
    print("programs:", {n: BIN[n] for n in names}, flush=True)
    work = Path(tempfile.mkdtemp(prefix="race-files-"))
    make_files(work)
    for f in (HERE / "cm").iterdir():
        shutil.copy(f, work)
    quiet = type("Q", (SimpleHTTPRequestHandler,), {"log_message": lambda *a: None})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(quiet, directory=str(work)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    sc, rows = Screen(), []
    info = {"cpu": os.cpu_count(), "load_before": os.getloadavg(), "software_drawing": SOFT,
            "programs": {n: BIN[n] for n in names},
            "card": tell("nvidia-smi", "--query-gpu=name,driver_version,utilization.gpu,memory.used,memory.total", "--format=csv,noheader"),
            "xrandr_inside": tell("xrandr", "-display", sc.name),
            "xwayland_fell_back_to_software": "falling back to sw" in (OUT / "xwayland.log").read_text()}
    print({k: info[k] for k in ("card", "xwayland_fell_back_to_software", "load_before")}, flush=True)
    if info["xwayland_fell_back_to_software"] and not SOFT:
        sc.p.terminate()
        sys.exit("Xwayland draws in software here, so the numbers would mean nothing.")
    try:
        for r in range(ROUNDS):
            for f in ("small", "big"):
                random.shuffle(names)
                for n in names:
                    rows.append(one(sc, n, work / f"{f}.py", srv.server_port, KEYS if f == "small" else KEYS // 2, r, 60 if f == "small" else 120))
                    (OUT / "results.json").write_text(json.dumps({"info": info, "rows": rows}, indent=1))
    finally:
        sc.p.terminate()
        shutil.rmtree(work, ignore_errors=True)
    s = summary(rows)
    (OUT / "summary.txt").write_text(s + "\n")
    print(s)


if __name__ == "__main__":
    main()
