"""mentat command line."""

from __future__ import annotations

import argparse
import contextlib
import functools
import http.client
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
import warnings
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from . import __version__, agent, banner, chatdates, daemons, demo, devchannel, engine, enginebuild, gpuqueue, hardware, links, llamacpp, llm, ollama, ollama_removal, other_agents, ownfolders, plain, release, settings, sources, trace, undostore, updates, windows
from .erg import duck
from .models import ORDER, TIERS, Tier, get_tier, pick_tier
from .system import Machine, Runner, detect, detect_os


def ok(msg: str) -> None:
    print(f"  [ok]   {msg}")


def bad(msg: str) -> None:
    print(f"  [fail] {msg}")


def warn(msg: str) -> None:
    print(f"  [warn] {msg}")


def describe(m: Machine) -> str:
    gpu = f"{m.gpu_name} ({m.vram_gb:g} GB)" if m.gpu_name else "no NVIDIA GPU found"
    ram = f"{m.ram_gb:g} GB RAM" if m.ram_gb else "RAM unknown"
    return f"{m.os}, {gpu}, {ram}"


def confirm(question: str, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        print("  Not a terminal: pass --yes to go ahead without asking.")
        return False
    return input(f"{question} [Y/n] ").strip().lower() in ("", "y", "yes")


# ---------- models ----------

def cmd_models(args: argparse.Namespace) -> int:
    if getattr(args, "action", None) == "ensure":
        emit = (lambda obj: print(json.dumps(obj), flush=True)) if args.json else None
        return ensure_defaults(Runner(dry_run=args.dry_run), check_only=args.check, emit=emit,
                               model=args.model)
    m = detect()
    fit = pick_tier(m.vram_gb)
    print(f"This machine: {describe(m)}\n")
    for name in ORDER:
        t = TIERS[name]
        mark = "  <- fits this machine" if t.name == fit.name else ""
        needs = f"needs {t.min_vram_gb:g} GB+ VRAM" if t.min_vram_gb else "no GPU needed"
        print(f"  {t.name:<7} {t.model:<17} {t.download_gb:>4g} GB download, {needs}, "
              f"{t.context // 1024}k context{mark}")
        print(f"          {t.summary}")
    print(f"\nPick one with: mentat setup --tier {'|'.join(ORDER)}  (default: auto)")
    have = llm.local_models()
    if have:
        print("\nDownloaded:")
        for name in have:
            print(f"  {name}")
    if old := engine.unused():
        print("\nNo longer used, still on disk (to delete one: mentat engine remove NAME):")
        for x in old:
            print(f"  {x['name']}  {x['bytes'] / 1e9:.1f} GB")
    return 0


# ---------- use ----------

def cmd_use(args: argparse.Namespace) -> int:
    """Download a model if needed and save it as your model, for the terminal and the page."""
    r = Runner(dry_run=args.dry_run)
    model = args.model
    if model in sources.dropped():
        bad(f"mentat no longer has {model}. `mentat models` lists the ones it has")
        return 1
    try:
        r.dry_run or settings.may_change()
    except ValueError as e:
        bad(str(e))
        return 1
    if r.dry_run or not engine.complete(model):
        print(f"Downloading {model}")
        model = download_model(r, model)
        if model is None:
            return 1
    if not r.dry_run and not _keep_model(model):
        return 1
    ok(f"mentat {'would use' if r.dry_run else 'now uses'} {model}, in the terminal and on the page.")
    return 0


def _keep_model(model: str) -> bool:
    """Save it as the model of the terminal and the page."""
    try:
        settings.save({"model": model})
    except (OSError, ValueError) as e:
        bad(str(e))
        return False
    return True


# ---------- downloading ----------

def download_model(r: Runner, model: str) -> str | None:
    """Get `model` from mentat's pinned Docker Hub copies, and llama.cpp first when it isn't there. Returns the name."""
    if not r.dry_run and not engine.binary():
        moving = ollama.installed()
        print("  mentat now runs its models with llama.cpp instead of Ollama. It downloads llama.cpp and its own copy of the models."
              if moving else "  llama.cpp")
        try:
            ok(engine.install())
        except (OSError, RuntimeError, ValueError) as e:
            bad(str(e))
            return None
    try:
        ok("would download it for llama.cpp" if r.dry_run else
           f"already downloaded: {model}" if engine.complete(model) else engine.get(model))
    except (OSError, RuntimeError, ValueError) as e:
        if model not in llm.local_models():
            bad(str(e))
            return None
        warn(f"{model} works, but its other files (vision, drafter) could not be checked: {e}")
    return model


def mentat_defaults(m: Machine | None = None) -> set[str]:
    """mentat's own default for this machine: its tier's model.
    Only it installs without asking (#437). Anything else (another tier's bigger model, a name typed
    into Settings, a typo) asks first: a Download button on the page, `mentat use NAME` in a terminal."""
    m = m or detect()
    return {pick_tier(m.vram_gb).model}


def models_in_use(m: Machine | None = None, model: str | None = None) -> list[str]:
    """The model this machine runs: the saved one (else the tier's). `model` comes from the page."""
    m = m or detect()
    return [(settings.load()["model"] if model is None else model).strip() or pick_tier(m.vram_gb).model]


def default_models(m: Machine | None = None, model: str | None = None) -> list[str]:
    """The models in use that install without asking: the ones that are mentat's own defaults here."""
    m = m or detect()
    own = mentat_defaults(m)
    return [x for x in models_in_use(m, model) if x in own]


def _missing(defaults: list[str]) -> list[str]:
    have = {x for x in llm.local_models() if engine.complete(x)}  # weights without vision aren't done
    if not engine.binary():
        have = set()  # download_model() gets the engine first
    return [x for x in defaults if x not in have and f"{x}:latest" not in have]


AGAIN = 24 * 3600  # seconds until a download that failed is tried once more without anybody asking


def _failures() -> Path:
    """What ensure_defaults couldn't download, and when: {name: time}."""
    return Path.home() / ".cache" / "mentat" / "not-downloaded.json"


def _note_failures(names: list[str]) -> None:
    with contextlib.suppress(OSError):
        _failures().write_text(json.dumps(dict.fromkeys(names, time.time())))


def can_wait(missing: list[str]) -> tuple[bool, bool]:
    """For a start of the page, on a computer that may have no internet: (leave these for now, a failure was said before).
    Both False when mentat can't answer without one of them: then each start tries and says what to do."""
    have = llm.local_models() if engine.binary() else []
    if any(x not in have and not x.startswith("llama.cpp ") for x in missing):
        return False, False
    try:
        tried = {str(k): float(v) for k, v in json.loads(_failures().read_text()).items()}
    except (OSError, ValueError, TypeError, AttributeError):
        tried = {}
    known = all(x in tried for x in missing)
    return known and all(0 <= time.time() - tried[x] < AGAIN for x in missing), known


def _waits_for() -> str:
    """What llama.cpp can't start without on a new computer, for someone in the page. '' if it isn't that."""
    if os.environ.get("MENTAT_LLAMACPP_API") or engine.binary() and engine.models():
        return ""
    return enginebuild.missing_libraries() or "mentat is getting ready. It can answer as soon as its model is downloaded."


def cmd_engine(args) -> int:
    if args.force and args.what != "unload":
        bad("--force goes with `mentat engine unload`")
        return 2
    if args.what in ("get", "remove") and not args.name or args.name and args.what in ("status", "start", "stop", "install", "models"):
        bad(f"`mentat engine {args.what}` " + ("takes no name" if args.name else "needs a model"))
        return 2
    try:
        if args.what == "models":
            have = engine.models()
            print(json.dumps(have) if args.json else "\n".join(
                f"{m['name']}  {m['bytes'] / 1e9:.1f} GB{'  (loaded)' if m['loaded'] else ''}" for m in have) or "no models")
        else:
            print(getattr(engine, args.what)(*([args.name] if args.name else []), **({"force": True} if args.force else {})))
    except (OSError, RuntimeError, ValueError) as e:
        bad(str(e))
        return 1
    return 0


def ensure_defaults(r: Runner, check_only: bool = False, emit=None, model: str | None = None, quiet: bool = False) -> int:
    """Install any missing default model and mentat's newer llama.cpp, without asking. A local check
    comes first, so nothing touches the network when all is there. One install at a time across windows (lock, then check again)."""
    def say(obj: dict) -> None:
        if emit:
            emit(obj)
    if os.environ.get("MENTAT_MODEL_ENSURE", "").lower() == "off":
        say({"missing": [], "skipped": True})  # sandboxes, tests
        return 0
    m = detect()
    in_use = models_in_use(m, model)
    defaults = [x for x in in_use if x in mentat_defaults(m)]
    missing = _missing(defaults)
    ask = _missing([x for x in in_use if x not in defaults])  # not a default: never downloaded without a yes
    behind = [f"llama.cpp {enginebuild.BUILD}"] if engine.behind() else []
    say({"missing": behind + missing, "ask": ask})
    if ask and not emit:
        for x in ask:
            warn(f"{x} is set in mentat's settings but isn't downloaded. It's not a default, so it won't download "
                 f"by itself: run `mentat use {x}` to download it.")
    if not missing and not behind:
        if not emit and not ask and not quiet:
            ok("default models are downloaded")
        return 0
    if check_only:
        if not emit:
            print("missing: " + ", ".join(behind + missing))
        return 0
    lock_path = Path.home() / ".cache" / "mentat" / "models.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "w") as lock:
        try:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)  # another window or `mentat update` may be installing the same model
        except ImportError:  # native Windows: the CLI runs in WSL there
            pass
        failed = []
        if behind and engine.behind():
            try:
                ok(f"would install {behind[0]}" if r.dry_run else f"{engine.install()}. It's used from the engine's next start.")
            except (OSError, RuntimeError, ValueError) as e:
                warn(f"the newer llama.cpp couldn't be installed, so the older one stays: {e}")
                failed.append(behind[0])
        todo = _missing(defaults)
        for i, x in enumerate(todo, 1):
            print(f"Default model {i} of {len(todo)}: {x}", flush=True)
            if download_model(r, x) is None:
                failed.append(x)
        if not r.dry_run:
            failed += [x for x in _missing(defaults) if x not in failed and x in llm.local_models()]  # it works, but without its vision file, for example
            _note_failures(failed)
    return 1 if failed else 0


# ---------- setup ----------

def _sandbox(r: Runner, asked: bool = True, question: bool = True) -> int:
    from . import boxsetup, sietch
    if why := boxsetup.install(r, asked, question):
        warn(f"Sandbox off. {why}" if sietch.missing() else why)
    elif asked and not r.dry_run:
        ok(boxsetup.ON)
    return int(bool(why))


def setup_linux(r: Runner, tier: Tier, m: Machine, args: argparse.Namespace) -> int:
    print("\n[1/5] llama.cpp")
    if _sandbox(r, question=not getattr(args, "yes", False)):  # first, so that one password does for both
        bad("Setup stopped, since mentat runs commands only where Sietch protects this computer. Fix the line above, then run mentat setup again.")
        return 1
    enginebuild.system_libraries(r)
    try:
        ok("would install it" if r.dry_run else engine.install())
    except RuntimeError as e:
        bad(str(e))
        return 1
    print(f"\n[2/5] Settings: {hardware.detect().context // 1024}k context, this computer only")

    print(f"\n[3/5] Model {tier.model}")
    model = download_model(r, tier.model)
    if model is None:
        return 1
    tier = replace(tier, model=model)
    # A picked one is kept, or the chat would go back to this computer's default. From Windows a pick comes as --model.
    if (args.model or args.tier != "auto" and not args.from_windows) and not r.dry_run and not _keep_model(model):
        return 1

    print("\n[4/5] Check")
    if r.dry_run:
        print("\n[5/5] The app")
        setup_app(r, m)
        return 0
    engine.start()
    res = engine.check(tier.model)
    (ok if res["tools"] else warn)(f"{tier.model} answered at {res['tok_s']} tokens/sec" + ("" if res["tools"] else
                                   ", but didn't call a tool when asked to"))
    if _demo_folder():
        ok(f"demo project written to {demo.DEFAULT_PATH}")
    if not install_self(r, source=getattr(args, "source", None)):
        return 1
    print("\n[5/5] The app")
    setup_app(r, m, ask=sys.stdin.isatty() and not getattr(args, "yes", False))
    if not getattr(args, "from_windows", False):  # there setup ends with its own word on the Start menu
        print("\nDone. Open it: search for \"mentat\" in your apps, or run: mentat web")
    print("A small project with bugs to try it on: mentat demo")
    print("Check everything any time: mentat doctor --speed")
    return 0


def setup_app(r: Runner, m: Machine, ask: bool = False, quiet: bool = False) -> None:
    """mentat's page without a terminal: its entry in the app menu, a free port, its start with the computer.
    `ask`: somebody can answer. `quiet`: an update, which says only what is new or wrong."""
    if m.os not in ("linux", "wsl"):
        return
    from . import shelltab, starter
    wsl = m.os == "wsl"
    if r.dry_run:
        print("  (would add mentat to your apps" + ("" if wsl else ", start it with the computer") + ", let Tab complete its commands in your shell and check its port)")
        return
    for line in starter.install(wsl):
        if not starter.installed(wsl):
            warn(line)
        elif not quiet:
            ok(line)
    if not (wsl or quiet) and starter.tab_only():
        ok("mentat opens as a tab in your browser. With Chromium or Chrome installed, it gets a window of its own.")
    try:
        if (said := shelltab.install(build_parser(), setup=not quiet)) and not quiet:
            ok(said)
    except (OSError, ValueError) as e:
        warn(f"Tab doesn't complete mentat's commands in your terminal: {e}")
    _page_port(wsl, ask)
    if wsl or starter.declined():
        return
    try:
        already = quiet and starter.boot()
        starter.boot(True)
        already or ok("mentat starts by itself from now on, without loading a model. To turn that off: mentat web --boot off")
    except ValueError as e:
        warn(str(e))


def _page_port(wsl: bool, ask: bool) -> None:
    """Another program on the page's port? Then a free one is suggested and saved."""
    from . import starter, web
    port = settings.load().get("webPort") or web.PORTS[0]
    if starter.running() or (who := starter.who_has(port, wsl)) is None:
        return
    free = starter.suggest()
    print(f"  {who or 'Another program'} uses port {port}, which mentat's page wants.")
    said = input(f"  Port for mentat [{free}]: ").strip() if ask else ""
    while said and not (said.isdigit() and 1024 <= int(said) < 65536 and starter.who_has(int(said), wsl) is None):
        said = input(f"  That one can't be used. Port for mentat [{free}]: ").strip()
    try:
        settings.save({"webPort": int(said or free)})
        ok(f"mentat's page uses port {said or free}")
    except (OSError, ValueError) as e:
        warn(f"That could not be saved: {e}")


def install_self(r: Runner, source: str | None = None) -> bool:
    """Run with uvx, the `mentat` command disappears afterwards; install it so `mentat doctor`,
    `mentat demo` and the rest work in any new terminal."""
    if not source and release.command() is not None:
        return True
    src = source or windows.own_source() or demo.SOURCE
    uv_bin = shutil.which("uv")
    if not uv_bin:
        warn(f"uv not found on your PATH, so the mentat command was not installed. Install uv ({release.UV_PAGE}), open a new terminal and run setup again.")
        return False
    res = r.run(["uv", "tool", "install", "--force", "--quiet", *release.OWN_COPY, *release.PYTHON, src], check=False, env=release.own_python(), says="Installing the mentat command")
    bin_dir = release.bin_dir().resolve()
    stripped = os.pathsep.join(
        p for p in os.environ.get("PATH", "").split(os.pathsep)
        if p and Path(p).resolve() != bin_dir
    )
    shell = r.run([uv_bin, "tool", "update-shell"], check=False, capture=True, quiet=True, env={"PATH": stripped})
    said = " ".join((shell.stderr or "").split()) if shell and shell.returncode else ""
    if said and "already up-to-date" not in said:  # uv calls it an error when an earlier install did it
        warn(f"your terminal may not find the mentat command: {said}")
    if r.dry_run:
        return True
    rc = 0 if res is None else res.returncode
    if rc != 0:
        warn(f"uv tool install failed (exit {rc}); run: {release.by_hand(src)}")
        if missing := release.no_python():
            print(f"  {missing}")
        return False
    bin_path = release.command()
    if bin_path is None:
        warn(f"mentat did not install cleanly; try: {release.by_hand(src)}")
        return False
    try:
        ver = subprocess.run([str(bin_path), "--version"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        ver = None
    if ver is None or ver.returncode != 0:
        warn(f"mentat did not install cleanly; try: {release.by_hand(src)}")
        return False
    which = shutil.which("mentat")
    if which is None or release.is_uvx(which):
        print("  The 'mentat' command is installed; open a new terminal to use it.")
    return True


def _demo_folder(reset: bool = False) -> bool:
    """Write the demo, if it isn't there. The person needn't trust what mentat itself wrote."""
    made = demo.create(demo.DEFAULT_PATH, reset=reset)
    if made:
        from . import tui
        tui.remember_trust(demo.DEFAULT_PATH.resolve())
    return made


def cmd_demo(args: argparse.Namespace) -> int:
    path = demo.DEFAULT_PATH
    if args.test:
        return demo.test(args.model)
    if args.check:
        if not (path / "checkout.py").is_file():
            bad(f"no demo in {path} (mentat demo --reset writes it)")
            return 2
        return 0 if demo.report(*demo.check(path)) else 1
    if _demo_folder(args.reset):
        ok(f"{'reset' if args.reset else 'created'} {path}")
    else:
        ok(f"using {path} (start over with --reset)")
    if not args.no_open and sys.platform.startswith("linux"):
        from . import tui
        there = banner.is_tty() and sys.stdin.isatty()
        if (tui.trust_check if there else tui.is_trusted)(path.resolve()):
            print(f"  What to try: {path / 'TRY.md'}", flush=True)
            if _open_page([path.resolve()]):
                return 0
            if there:  # no browser: try it right here
                return cmd_agent(build_parser().parse_args([CHAT, "--no-worktrees", "--dir", str(path)]))
    print(f"  In a terminal: cd {path} && mentat")
    return 0


def _tried(command: str) -> bool:
    if tried := devchannel.is_me():
        bad(f"this is a mentat you are trying, and `{command}` would change your own. Use that one: ~/.local/bin/mentat {command}")
    return tried


def cmd_setup(args: argparse.Namespace) -> int:
    if _tried("setup"):
        return 1
    r = Runner(dry_run=args.dry_run)
    m = detect()
    if getattr(args, "app_only", False):
        setup_app(r, m, ask=sys.stdin.isatty() and not args.yes)
        return 0
    try:
        tier = get_tier(args.tier, m.vram_gb)
    except ValueError as e:
        bad(str(e))
        return 2
    if not args.model and (args.tier == "auto" or args.from_windows) and m.os != "windows":
        args.model = settings.load()["model"]  # an earlier pick stays: the chat runs it, not this computer's default
    if args.model:  # any Ollama model, keeping the tier's context size
        tier = Tier(tier.name, args.model, 0, 0, tier.context, "custom model")
    if m.os == "macos":
        bad("macOS isn't supported yet.")
        return 1

    print(f"mentat {__version__}")
    print(f"Machine: {describe(m)}")
    size = f"{tier.download_gb:g} GB download, " if tier.download_gb else ""
    print(f"Tier:    {tier.name} -> {tier.model} ({size}{hardware.detect().context // 1024}k context)")  # the card decides the context, not the model
    if m.vram_gb is None:
        warn("no NVIDIA GPU found: the model will run on the CPU and be slow.")
    elif tier.min_vram_gb and m.vram_gb < tier.min_vram_gb:
        warn(f"{tier.name} wants {tier.min_vram_gb:g} GB of GPU memory; you have {m.vram_gb:g} GB. "
             "It will run partly on the CPU (slower).")
    if m.os == "windows":
        print("Plan:    WSL with a Linux that you pick, then the model engine, the model and the app inside WSL")
    else:
        print("Plan:    llama.cpp, the model, mentat in your apps")
    fresh_here = args.fresh and m.os != "windows"  # the word is typed where the removal happens, even from WSL
    if fresh_here:
        if not confirm_fresh(tier.model, args.dry_run):
            return 1
    elif not args.from_windows and not confirm("\nContinue?", args.yes or args.dry_run):
        return 1

    try:
        if m.os == "windows":
            forward = ["--tier", tier.name, "--yes"]
            if args.model or args.tier != "auto":  # picked: the Linux side keeps it
                forward += ["--model", tier.model]
            forward += (["--fresh"] if args.fresh else [])
            return windows.setup(r, args.source, forward, assume_yes=args.yes)
        if fresh_here:
            fresh_reset(r, tier.model)
        rc = setup_linux(r, tier, m, args)
        if fresh_here and rc != 0:
            warn(f"setup stopped after removing {tier.model}. Run the same command again without --fresh to finish.")
        return rc
    except Exception as e:  # show a plain message instead of a traceback
        plain = isinstance(e, (RuntimeError, OSError)) and str(e)  # mentat's own words or the system's; others need their name
        bad(f"Setup stopped: {plain or f'{type(e).__name__}: {e}'}\n  Run setup again{' without --fresh' if args.fresh else ''}. "
            "If it stops again, report it: https://github.com/mentat-hq/mentat/issues")
        return 1


# ---------- doctor ----------

def _doctor_key() -> bool:
    """Says so when part of the engine answers programs that lack mentat's key."""
    if where := engine.without_key():
        bad(f"{where} answers without mentat's key. When no chat runs: mentat engine stop, then mentat engine start")
    return bool(where)


def _doctor_engine(args: argparse.Namespace) -> int:
    server, have = engine.binary(), engine.models()
    (ok if server else bad)(f"llama.cpp: {server or 'not installed (run: mentat setup)'}")
    if why := enginebuild.missing_libraries():
        bad(why)
        return 1
    (ok if have else bad)(f"models: {', '.join(m['name'] for m in have) or 'none downloaded (run: mentat setup)'}")
    for m in have:
        if engine.files(m["name"]) and not engine.complete(m["name"]):  # it can still answer
            warn(f"{m['name']} has files that are missing or not checked yet. To get them: mentat engine get {m['name']}")
    if not server or not have:
        return 1
    try:
        ok(engine.start())
        problem = _doctor_key()
        if args.speed:
            model = models_in_use()[0]   # the panel's, else this machine's default
            model = model if model in [m["name"] for m in have] else have[0]["name"]
            res = engine.check(model)
            ok(f"{model}: {res['tok_s']} tokens/sec")
            (ok if res["tools"] else bad)("tool calling: " + ("calls tools correctly" if res["tools"] else "no valid tool call"))
            return 0 if res["tools"] and not (_doctor_key() or problem) else 1
        return int(problem)
    except (OSError, RuntimeError, ValueError) as e:
        bad(str(e))
        return 1
    return 0


def _doctor_app(wsl: bool, fix: bool) -> int:
    from . import starter, web
    entry = starter.installed(wsl)
    if fix and not entry:
        for line in starter.install(wsl):
            print(f"  {line}")
        entry = starter.installed(wsl)
    (ok if entry else bad)("mentat in your apps: " + ("yes" if entry else "missing or out of date (run: mentat doctor --fix)"))
    ports = dict.fromkeys([settings.load().get("webPort") or web.PORTS[0], *web.PORTS])
    taken = {}
    if port := starter.running():
        ok(f"mentat's page answers on port {port}")
    else:
        for port in ports:
            if (who := starter.who_has(port, wsl)) is None:
                ok(f"port {port} is free for mentat's page")
                break
            taken[port] = who or "another program"
        else:
            bad("no port for mentat's page: " + ", ".join(f"{who} uses {port}" for port, who in taken.items()) + " (run: mentat setup --app-only)")
    if wsl:
        return (not entry) + (len(taken) == len(ports))
    broken = starter.boot() and starter.gone()
    if broken and fix:
        try:
            starter.boot(True)
            broken = starter.gone()
        except ValueError as e:
            warn(str(e))
    if broken:
        bad(f"mentat doesn't start with the computer: {broken} is gone" + ("" if fix else " (run: mentat doctor --fix)"))
    else:
        print("  [info] starts with the computer: " + ("yes" if starter.boot() else "no (mentat web --boot on)"))
    return (not entry) + (len(taken) == len(ports)) + bool(broken)


def _doctor_database(where: str) -> int:
    from .erg import wincheck
    # Only the person lets Windows sign in, never a command that mentat runs, also not one that brings a terminal of its own
    if os.environ.get("MENTAT_RUNS_THIS") or where and not sys.stdin.isatty():
        print("  [no] Run this yourself, in a terminal outside mentat. It asks you before Windows signs in to a server.")
        return 1
    answers = []
    for answer, text in wincheck.check(where, _yes):
        answers.append(answer)
        print(f"  [{'yes' if answer else 'not tried' if answer is None else 'no'}] {text}")
    if not where and all(answers):
        print("\nNow try a server: mentat doctor --database 'SERVER/DATABASE'")
    return int(not all(answers))


def cmd_doctor(args: argparse.Namespace) -> int:
    if args.database is not None and detect_os() != "windows":
        return _doctor_database(args.database)
    m = detect()
    problems = 0
    print(f"Machine: {describe(m)}\n")
    if m.os == "windows":
        windows.select_distro()
        dist = windows.distros()
        problems += windows.DISTRO not in dist
        (ok if windows.DISTRO in dist else bad)(f"WSL distro {windows.DISTRO}: {'found' if windows.DISTRO in dist else 'missing'}")
        if windows.DISTRO in dist:
            why = windows.wsl_probe()
            problems += bool(why)
            (bad if why else ok)("WSL internet access (github.com, model registry)" + (f": {why}" if why else ""))
            if why.startswith(windows.NO_PROBE):
                print(f"  Does Linux open with this? wsl -d {windows.DISTRO}")
            elif why:
                print(windows.NET_HINTS)
        options = "".join(f" --{name}" for name in ("speed", "fix") if getattr(args, name))
        if args.database is not None:
            options += " --database" + (f" {shlex.quote(args.database)}" if args.database else "")
        doctor = f"~/.local/bin/mentat doctor{options}"
        if re.search(r"[^\w ./:=-]", options):  # PowerShell, cmd and the shell in WSL would each read \, $ or a quote in their own way
            print(f"\nFor the rest, open WSL first:  wsl -d {windows.DISTRO}\nThen run there:  {doctor}")
        else:
            print(f"\nRun inside WSL for the rest:  wsl -d {windows.DISTRO} -- {doctor}")
        return int(problems > 0)

    problems += _doctor_engine(args)
    from . import boxsetup, sietch
    why = sietch.missing()
    gap = why or sietch.gap()
    (warn if gap else ok)(f"Sandbox off. {why}" if why else gap or boxsetup.ON)
    if Path(new := f"{sietch.PROFILE}.dpkg-dist").exists():  # after an upgrade to a release that has its own
        warn(f"Ubuntu has a newer rule for the sandbox. To take it: sudo mv {new} {sietch.PROFILE} && sudo apparmor_parser -r {sietch.PROFILE}")

    problems += _doctor_app(m.os == "wsl", args.fix)

    print(f"  [info] Python {sys.version.split()[0]} in {sys.base_prefix}")
    print(f"  [info] DuckDB, for data files: {duck.state()}")
    print("\nAll good." if problems == 0 else f"\n{problems} problem(s) found.")
    return 0 if problems == 0 else 1


# ---------- update ----------

def _warn_stale_daemons(*, write_stamp: bool) -> None:
    build = daemons.current_build()
    if write_stamp:
        daemons.write_installed_stamp(build)
    stale = daemons.stale_daemons(build)
    if stale:
        warn(daemons.format_stale_warning(stale))




def _models_after_update(r: Runner) -> None:
    """A release can change the default models, the engine or what the sandbox needs. A failure here doesn't fail the update."""
    if sys.platform == "win32":
        return  # all three are inside WSL, where mentat runs
    _sandbox(r, asked=False)
    if sys.stdout.isatty() and not r.dry_run and (moved := settings.left()):  # else the next chat or the page says it
        warn(moved)
    if ensure_defaults(r, quiet=True) == 0 and sys.stdin.isatty() and ollama_removal.offered():
        remove_ollama(r, offer=True)


def _where(m: Machine) -> str:
    if m.os not in ("linux", "wsl"):
        return ""  # before the import: Windows' own Python has no fcntl
    from . import starter
    if not starter.installed(m.os == "wsl"):
        return ""
    return f' To open it, search for "mentat" in {"the Windows Start menu" if m.os == "wsl" else "your apps"}.'


def _install_release(r: Runner, version: str, sha256: str, back: bool) -> int:
    """Put this release in place of the running mentat. The new one then does the rest, under the name that older versions call it by."""
    if r.dry_run:
        r.run([release.uv() or "uv", "tool", "install", "--force", *release.OWN_COPY, *release.PYTHON, f"mentat-{version}-py3-none-any.whl"])
        return 0
    was = "" if back else release.mark(__version__) if release.installed() else "-"
    print(f"  {'Going back from' if back else 'Updating'} mentat {__version__} to {version}", flush=True)
    try:
        if kept := release.put(version, sha256, __version__, was):
            warn(kept)
    except release.HalfWay as e:
        bad(f"mentat {version} was not installed completely: {e}")
        return 1
    except (RuntimeError, OSError) as e:
        # In one line: an error on the page shows only the last one
        bad(f"Stopped: {str(e).rstrip('.')}. mentat {__version__} stays. Try again; if it stops again, report it: {release.ISSUES}")
        return 1
    try:
        done = release.settle(was or __version__)
    except OSError as e:
        bad(f"mentat {version} is installed, but it didn't start ({e}). In a new terminal, run: mentat update --ext-only")
        return 1
    if done and not back and release.before(version):
        bad(f"mentat {version} is installed, but its setup didn't finish (see above). To go back to {__version__}: mentat update --back")
    return done


def _replaced() -> None:
    """Note which release this one took the place of. Older versions don't say it: then it is what the last update left. One that was
    never updated left nothing. If it downloaded this release's wheel, it was a release: 0.2.1184, the last that doesn't say it."""
    was = os.environ.pop(release.FROM, None)  # the page that starts next must not hand it to a later update
    if was is None:
        if last := daemons.read_installed_stamp():
            was = "-" if last["commit"] or last["channel"] != "prod" else last["version"]
        elif (release.folder() / f"mentat-{__version__}-py3-none-any.whl").is_file():
            was = "0.2.1184"
    if was is not None:
        release.replaced(was, __version__)


def _news() -> None:
    """What this release brings, in a few lines. Only a release has the file (release.yml)."""
    try:
        news = [line for line in (Path(__file__).parent / "news.txt").read_text(encoding="utf-8").splitlines() if line.strip() and line.isprintable()]
        if news:
            print("\n" + "\n".join(f"  {line}" for line in news) + f"\n  More: {release.notes(__version__)}\n")
    except (OSError, ValueError):  # no file, or signs that this terminal can't show: the update itself went well
        return


def cmd_news(words: str) -> int:
    """What's new on the page, in words: since the last update, or `all` versions, one of them, or those that say something."""
    if words and words == updates.out():
        try:
            news = updates.coming(words)
        except RuntimeError as e:
            bad(str(e))
            return 1
        news = {**news, **updates.since(news, __version__)}
        print(f"What's new in mentat {words}, {'since ' + news['since'] if news['since'] else news['date']}. It isn't installed yet: mentat update")
        _say_notes(news)
        return 0
    news = updates.news()
    if not news:
        bad("only a mentat that came from a release says what is new in it")
        return 1
    versions = [{**news, "version": __version__}, *news["older"]]
    lines = lambda r: [x for n in r["notes"] for x in (n["title"], n["text"], *n["points"]) if x]  # noqa: E731
    if not words:
        news = {**news, **updates.since(news)}
        print(f"What's new in mentat {__version__}, " + (f"since {news['since']}" if news["since"] else news["date"]))
    elif one := next((r for r in versions if r["version"] == words), None):
        news = one
        print(f"What's new in mentat {words}, {news['date']}")
        if not news["notes"] and not news["security"]:
            print("It is from before mentat kept notes.")
    else:
        found = [(r, r["about"]) for r in versions] if words == "all" else [
            (r, line) for r in versions if (line := next((x for x in lines(r) if words.lower() in x.lower()), ""))]
        for r, line in found:
            print(f"{r['date']}  {r['version']:<10}  {line}".rstrip())
        if not found:
            bad(f"no version says {words!r}. All of them: mentat update --notes all")
        return 0 if found else 1
    _say_notes(news)
    if (page := updates.notes()) and not words:
        print(f"\nTo share it: {page}")
    return 0


def _say_notes(news: dict) -> None:
    if news["security"]:
        print("This release has security fixes.")
    for kinds, title in ((("new",), "New"), (("better", "fixed"), "Better and fixed"), (("know",), "Good to know")):
        if some := [n for n in news["notes"] if n["kind"] in kinds]:
            print(f"\n{title}")
            for n in some:
                print("\n".join([f"  - {n['title']}", *(f"    {line}" for line in (n["text"], *n["points"]) if line)]))


def cmd_update(args: argparse.Namespace) -> int:
    """Update mentat to the newest release, or go back to the one before. The new one then repairs its app entry and starts the page again."""
    r = Runner(dry_run=args.dry_run)
    if _tried("update"):
        return 1
    newest = False
    if not args.ext_only:
        found = release.before(__version__) if args.back else ("NEWEST", "")
        if not found:
            bad(f"mentat {__version__} doesn't know of a version before it to go back to. Nothing was changed.")
            return 1
        version, sha256 = found
        if not r.dry_run:
            try:
                version, sha256 = (version, release.published(version, sha256)) if args.back else release.newest()
            except RuntimeError as e:
                then = ("Check your internet connection, and HTTPS_PROXY if you need a proxy, then try again" if str(e).startswith("could not reach")
                        else f"Try again later. If it stays, report it: {release.ISSUES}")
                bad(f"{e}. Nothing was changed. {then}")
                return 1
            newest = not args.back and not release.newer(version, __version__)
        if newest:
            kept = f" This one, {__version__}, is newer than the last release, {version}." if release.newer(__version__, version) else ""
            ok(f"mentat is already up to date.{kept}")  # Update in Settings reads this
        else:
            done = _install_release(r, version, sha256, args.back)
            if done or not r.dry_run:
                return done
    m = detect()
    setup_app(r, m, quiet=True)
    if not newest:
        ok(f"mentat {__version__} is installed.{_where(m)}")
    if not r.dry_run:
        _replaced()  # before the stamp, which it may read
        stamp = daemons.read_installed_stamp()
        other = stamp != daemons.current_build()
        updated = other and release.before(__version__)
        _warn_stale_daemons(write_stamp=True)  # idle backends of an older build restart
        _models_after_update(r)
        if sys.platform.startswith("linux"):
            from . import starter
            if other and not (newest and stamp is None):  # the first `mentat update` found nothing newer: the page is this version already
                starter.renew()
        if updated:
            _news()  # last, so that nothing pushes it out of sight
    return 0


# ---------- try (dev channel) ----------

def cmd_try(args: argparse.Namespace) -> int:
    """Try an open PR, or main, in a page of its own until Ctrl+C. Your mentat stays as it is."""
    emit = (lambda obj: print(json.dumps(obj), flush=True)) if args.json else None
    try:
        if args.list:
            prs = devchannel.list_prs()
            current = devchannel.current_with_status(prs)
            if not args.all:
                prs = [p for p in prs if p["ci"] == "pass"]
            if emit:
                emit({"prs": prs, "current": current})
            else:
                for p in prs:
                    print(f"#{p['number']:<5} {p['ci']:<8} {p['title']}")
                if not prs:
                    print("No open PRs with green CI.")
            return 0
        if args.status or not args.ref:
            st = devchannel.load_state()
            if emit:
                emit({"current": st})
            else:
                print(f"tried last: {st.get('label')} {st.get('sha', '')[:7]} {st.get('title', '')}" if st else "nothing tried yet")
            return 0
        log = (lambda m: None) if emit else (lambda m: print(f"  {m}"))
        st = devchannel.install(args.ref, log=log)
    except Exception as e:  # noqa: BLE001 - reported to the panel as one line
        detail = getattr(e, "stderr", None) or str(e)
        if emit:
            emit({"error": str(detail).strip()[-400:]})
        else:
            bad(str(detail).strip()[-400:])
        return 1
    if emit:
        emit({"current": st})
        return 0
    ok(f"{st['label']} ({st['sha'][:7]}) is ready. Its page opens now; Ctrl+C ends it")
    with subprocess.Popen([st["cli"], "web", *(["--dir", args.dir] if args.dir else [])]) as page:
        while True:
            try:
                return page.wait()
            except KeyboardInterrupt:  # it got the same Ctrl+C and is saving
                pass


# ---------- agent ----------

def cmd_config(args: argparse.Namespace) -> int:
    done, said = settings.command(args.words)
    print(said) if done else bad(said)
    return 0 if done else 1


def _open_page(folders: list[Path]) -> bool:
    """The page in a window of its own, for these folders, which the person trusts. It asks nothing: there may be no terminal."""
    from . import start, starter, web, webprojects
    wsl = detect_os() == "wsl"
    if not wsl and not starter.has_screen(starter.screen()):
        bad("There is no screen for a window here. `mentat web --no-open` prints the page's address instead, and `mentat` chats in this terminal")
        return False
    if not starter.start():
        bad("mentat's page doesn't start. This says why: mentat web")
        ports = list(dict.fromkeys((settings.load().get("webPort") or web.PORTS[0], *web.PORTS)))
        who = [starter.who_has(port, wsl) for port in ports]
        taken = not {None, "mentat"} & set(who)  # mentat itself: its page hangs
        start.failed(f"Another program uses its port, {ports[0]}" if taken else "Its page doesn’t answer", taken)
        return False
    address, where, waits = web.told(starter.ask(folders))
    if waits:
        warn(waits)
        if waits == webprojects.ASKS:
            return True  # a new window would end the page with the question
    elif folders and where != ", ".join(map(str, folders)):
        warn(f"mentat is busy in {where}. Stop that run, then try again")
    if not address or not starter.open_window(address, wsl):
        bad("No browser opened mentat's page. This prints its address: mentat web")
        start.failed("Its window didn’t open")
        return False
    start.opened()
    if wsl:
        if sys.stdout.isatty():
            print("  Leave this terminal open while you use the page, or open mentat from the Windows Start menu.", flush=True)
        starter.stay()
    return True


def cmd_web(args: argparse.Namespace) -> int:
    if not sys.platform.startswith("linux"):
        bad("mentat's page runs on Linux, and on Windows inside WSL")
        return 1
    from . import starter, tui, webhost
    if args.boot:
        try:
            settings.may_change()
            starter.boot(args.boot == "on")
        except (OSError, ValueError) as e:
            bad(str(e))
            return 1
        ok("mentat starts with the computer" if args.boot == "on" else "mentat no longer starts with the computer. A page that runs goes on")
        return 0
    if args.serve:  # nobody can answer a question here
        return webhost.run(webhost.last_project(), detect_os() == "wsl", quiet=True)
    folders = [Path(d).expanduser().resolve() for d in args.dir or ([] if args.app else ["."])]
    if missing := next((d for d in folders if not d.is_dir()), None):
        bad(f"not a folder: {missing}")
        return 1
    if not args.app and sys.stdin.isatty() and sys.stdout.isatty():
        if not all(tui.trust_check(f) for f in folders):
            return 1
    elif unknown := next((f for f in folders if f == Path.home().resolve() or not tui.is_trusted(f)), None):
        bad(f"mentat hasn't been told to trust {unknown} yet. Run `mentat web` there in a terminal once.")
        return 1
    if args.app:
        return 0 if _open_page(folders) else 1
    return webhost.run(folders, detect_os() == "wsl", browser=not args.no_open)


def cmd_agent(args: argparse.Namespace) -> int:
    trace.via = "terminal" if not args.json else "page" if args.saved else "json"
    settings.fill(args, settings.load() if args.saved or not args.json else None)
    if args.json and args.saved:  # the panel has a conductor and worktrees unless they are off
        args.orchestrator, args.worktrees = args.orchestrator is not False, args.worktrees is not False
    if getattr(args, "temperature", None) is not None:  # env, so workers get it too
        os.environ["MENTAT_TEMPERATURE"] = str(args.temperature)
    if getattr(args, "seed", None) is not None:
        os.environ["MENTAT_SEED"] = str(args.seed)
    if getattr(args, "hardware", "auto") != "auto":
        os.environ["MENTAT_HW"] = args.hardware
    hw = hardware.detect()
    hardware.apply_env(hw, simulated=bool(os.environ.get("MENTAT_HW") or os.environ.get("MENTAT_VRAM_GB")))
    dirs = [Path(d).expanduser().resolve() for d in args.dir or ["."]]
    if missing := next((d for d in dirs if not d.is_dir()), None):
        bad(f"not a folder: {missing}")
        return 1
    try:
        root = links.folder(dirs)
    except (OSError, ValueError) as e:
        bad(str(e))
        return 1
    projects = links.projects(root)
    last, name = getattr(args, "last", False), getattr(args, "resume", None)
    name = name if name is None else name.strip()
    if why := _cannot_start_with(args, last, name):
        bad(why)
        return 1
    profile = "sysops" if getattr(args, "sysops", False) else getattr(args, "profile", "coder")
    sysops = profile == "sysops"
    plan = bool(args.plan or sysops)
    model = args.model or hw.model
    chat, newer, was = not args.json, "", ""
    if chat and banner.is_tty() and sys.stdin.isatty():
        from . import tui
        if not all(tui.trust_check(d) for d in projects):
            return 0
        newer, was = updates.out(), updates.untold()
        updates.look_soon()
        print("\033[2J\033[H", end="", flush=True)  # the chat starts on a clean screen, like `claude`
    # piped stdout carries only the answer (#375): the banner goes to stderr
    intro = banner.Intro(__version__, stream=None if sys.stdout.isatty() else sys.stderr, newer=newer, was=was) if chat else None
    try:
        if chat:
            intro.step("connecting to llama.cpp" if engine.up() else "starting llama.cpp")
        elif not engine.up():
            print(json.dumps({"type": "starting", "text": "Starting llama.cpp"}), flush=True)  # the page shows it until `ready`
            if not getattr(args, "incognito", False):  # that can take as long as a download
                with contextlib.suppress(Exception):  # a file nobody can read must not keep mentat from starting
                    print(json.dumps(chatdates.before_start(agent.session_path(root), agent.Agent._chat_tokens, max(0, int(args.history_days or 0)))), flush=True)
        try:
            engine.start()  # when needed; it keeps away from a stranger on its port
            up = True
        except (OSError, RuntimeError) as e:
            up, why = False, str(e)
        if up and chat:
            intro.show(model, llamacpp.api(), root, plan=plan)
            if was:
                updates.told()
    except BaseException:
        if intro:
            intro.done()
        raise
    if not up:
        if intro:
            intro.done()
        if chat:
            if moved := settings.left():  # why it asks for another model than yesterday
                warn(moved)
            bad(why)
            return 1
        waits = _waits_for()  # the page says it, beside its line about the download
        print(waits or why, file=sys.stderr)
        return engine.NOT_READY if waits else 1
    ctx = hardware.max_ctx(args.context or hardware.detect().context)
    allow = agent.split_allow(args.allow, sysops=sysops)
    for extra in agent.split_allow(getattr(args, "allow_add", None) or "", sysops=sysops):
        if extra not in allow:
            allow.append(extra)
    sfile = agent.session_path(root)
    history_days = max(0, int(args.history_days or 0))
    if args.json:
        ui = agent.JsonUI(allow=allow, auto_edit=args.auto_edit)
        ui.other_agents = getattr(args, "other_agents", None)
        a = agent.Agent(root=root, model=model, ui=ui, context=ctx, plan=plan, profile=profile, session_file=sfile,
                        read_dirs=getattr(args, 'read_dir', None), incognito=getattr(args, "incognito", False),
                        attribution=getattr(args, "attribution", True),
                        auto_checks=getattr(args, "checks", True))
        a.hardware = {**hw.to_dict(), "model": model}
        ui.saved_allow, a.history_days = args.allow is None, history_days
        a.prune_history()
        _start_mode(a, args)
        return agent.json_repl(a, orchestrator=_conductor(args, root, model, ui, plan, profile, sfile) if args.orchestrator else None)
    args.task = (args.task or "").strip() or None
    boxed, moved = _has_box(args), settings.left()
    if boxed:
        from .termchat import UI
    ui = (UI if boxed else agent.TerminalUI)(allow=allow, auto_edit=args.auto_edit)
    ui.other_agents, ui.saved_allow = args.other_agents, args.allow is None
    if args.orchestrator and not boxed:
        intro.done()
        if moved:
            _to_stderr(moved)
        orch = _conductor(args, root, model, ui, plan, profile, sfile)
        # The mode sits on the ui, which each worker shares.
        _start_mode(SimpleNamespace(plan=orch.plan_only, ws=SimpleNamespace(ui=ui), set_plan=lambda on: setattr(orch, "plan_only", on)), args)
        if args.task:
            print(orch.run(args.task))
            if args.once or not sys.stdin.isatty():
                return 130 if orch.was_cancelled else 0
        while True:
            try:
                line = input("\nmentat (orchestrator)> ").strip()
            except (EOFError, KeyboardInterrupt):
                return 0
            if not line:
                continue
            if line in ("/quit", "/exit"):
                return 0
            print(orch.run(line))
    try:
        intro.step("starting mentat")
        a = agent.Agent(root=root, model=model, ui=ui, context=ctx, plan=plan, profile=profile, session_file=sfile,
                        read_dirs=getattr(args, 'read_dir', None), incognito=getattr(args, "incognito", False),
                        attribution=getattr(args, "attribution", True),
                        auto_checks=getattr(args, "checks", True))
        a.history_days = history_days
        a.prune_history()
    finally:
        intro.done()
    said: list[str] = []    # the box clears the screen first
    if moved:
        (said.append if boxed else _to_stderr)(moved)
    _start_mode(a, args, said.append if boxed else _to_stderr)
    if why := _cannot_resume(a, name, last, bool(args.task)):
        bad(why)
        return 1
    if boxed:
        from . import commands, modes, resume, termchat, tui
        conductor = None
        if args.orchestrator is not False:
            args.worktrees = args.worktrees is not False
            conductor = _conductor(args, root, model, ui, plan, profile, sfile)
        box = tui.InputBox(modes.Switch(a), model, commands=[n for n, _, _ in commands.COMMANDS] + ["/quit"], root=root,
                           history=None if a.incognito else tui.history_file(), chats=resume.Chats(a, conductor))
        return termchat.Chat(a, box, banner.banner(__version__, model, llamacpp.api(), root, plan=plan, newer=newer, was=was), conductor, args.notify).run(args.task, last, name, said, once=args.once)
    return plain.repl(a, first_task=args.task, once=args.once or bool(args.task and not sys.stdin.isatty()), last=last, name=name)


def _conductor(args, root, model: str, ui, plan: bool, profile: str, sfile):
    from .orchestrator import Orchestrator
    ghost = getattr(args, "incognito", False)
    given = {"read_dirs": args.read_dir, **({"context": args.context} if args.context else {})}  # for each worker too
    it = Orchestrator(root=root, model=model, ui=ui, plan_only=plan, profile=profile, attribution=getattr(args, "attribution", True),
                      transcript_dir=None if ghost else agent.worker_log_dir(sfile), auto_checks=getattr(args, "checks", True),
                      worktrees=bool(args.worktrees), worker_factory=functools.partial(agent.Agent, **given))
    it.ghost = ghost
    return it


def _has_box(args) -> bool:
    """The chat with an input box (termchat.py). Not for a pipe, TERM=dumb or a tiny window: plain.py."""
    if (args.once and not args.task) or not (sys.stdin.isatty() and banner.is_tty()):
        return False
    from . import termchat
    return termchat.fits()


def _cannot_start_with(args, last: bool, name: str | None) -> str:
    """Why -c or -r don't go with the other arguments. Empty: they do."""
    if args.json or not (last or name is not None):
        return ""
    if getattr(args, "incognito", False):
        return "a ghost chat starts empty: leave out --incognito to open a saved chat"
    if args.orchestrator and not _has_box(args):
        return "-c and -r need the input box with --orchestrator"
    if last or name:
        return ""
    if args.task or args.once:
        return 'mentat -r shows a list. To send a message: mentat -c "MESSAGE" or mentat -r NAME "MESSAGE"'
    if not _has_box(args):
        return "the list needs a terminal with room for the input box: use mentat -c for the last chat, or mentat -r NAME"
    return ""


def _cannot_resume(a, name: str | None, last: bool, task: bool) -> str:
    """Why there is no one chat to open, before a message goes to the wrong one. Empty: there is."""
    from . import resume
    if not last and not name:
        return ""  # a new chat, or the list
    hits = resume.Chats(a).find(name or "")
    if last:
        return "" if hits else "no saved chat in this folder yet"
    if not hits:
        return f"no saved chat has {name!r} in its title. To send a message to the last chat: mentat -c \"MESSAGE\""
    if task and len(hits) > 1 and hits[0]["title"].lower() != " ".join(name.lower().split()):
        return f"{len(hits)} chats have {name!r} in the title: use more of it"
    return ""


def _to_stderr(text: str) -> None:
    print(text, file=sys.stderr)


def _start_mode(a, args: argparse.Namespace, say=_to_stderr) -> str | None:
    """--hands-off / --auto-preset: the panel's mode switch from the command line. None when neither is given."""
    from . import modes as modes_mod
    folders, preset = getattr(args, "hands_off", None) or [], getattr(args, "auto_preset", None)
    if not folders and not preset:
        return None
    m, zones, refused, _p = modes_mod.apply_mode(a, "hands-off" if folders else "auto", folders, preset)
    for r in refused:
        say(f"Hands-off won't take {r}")
    if note := modes_mod.remotes_note(a):
        say(note)
    if folders and not zones:
        say("No Hands-off folder left: starting in edit mode")
    return m


# ---------- uninstall ----------

def remove_ollama(r: Runner, yes: bool = False, offer: bool = False) -> int:
    """Show what would go, ask, remove it. `offer`: `mentat update` asks, once; a no is remembered."""
    needed = models_in_use()
    why = ollama_removal.blocked(needed)
    if not why and not r.dry_run:
        print("Checking that llama.cpp answers before Ollama goes...")
        why = ollama_removal.answers(needed[0])
    if why:
        if not offer:
            bad(why)
        return 0 if offer else 1
    p = ollama_removal.plan()
    print(f"\nmentat runs on llama.cpp now, so it doesn't need Ollama any more. Removing Ollama frees about {p['bytes'] / 1e9:.1f} GB{' or more' if p['models'] is None else ''}:")
    for path, size in p["paths"]:
        print("     ?     " if size is None else f"  {size / 1e9:6.1f} GB", f" {path}")
    if p["elsewhere"]:
        print(f"  Its models stay where they are: {p['elsewhere']}")
    elif p["models"] is None:
        print("  All its models are deleted too. Ollama isn't running, so they can't be listed.")
    elif p["models"]:
        print(f"  Its models are deleted too: {', '.join(p['models'])}")
    print("  Other apps that use Ollama (Zed, Cline and others) stop working with it. mentat's own models stay.")
    if not r.dry_run and not yes:
        if not sys.stdin.isatty():
            print("  Not a terminal: nothing removed. Run `mentat uninstall --ollama` in one.")
            return 0 if offer else 1
        try:
            said = input("Remove Ollama? [y/N] ").strip().lower()
        except EOFError:
            said = ""
        if said not in ("y", "yes"):
            ollama_removal.keep()
            print("  Ollama stays. `mentat uninstall --ollama` removes it later.")
            return 0
    try:
        left = ollama_removal.remove(r)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as e:
        bad(f"Ollama is only partly removed: {e}" if isinstance(e, subprocess.CalledProcessError) else str(e))
        return 1
    (bad if left else ok)(f"still there: {', '.join(left)}" if left else "Ollama removed" if not r.dry_run else "nothing changed")
    return 1 if left else 0


def cmd_uninstall(args: argparse.Namespace) -> int:
    if _tried("uninstall"):
        return 1
    r = Runner(dry_run=args.dry_run)
    if args.keep_ollama:
        ollama_removal.keep()
        return 0
    if args.ollama and args.json:  # the panel: may it ask? Without loading a model; the removal itself checks that
        ask = ollama_removal.offered() and not ollama_removal.blocked(models_in_use())
        print(json.dumps({"ask": ask, "bytes": ollama_removal.plan()["bytes"] if ask else 0}))
        return 0
    if args.ollama:
        return remove_ollama(r, args.yes)
    if ollama.installed():
        print("Ollama is still here too, and this leaves it. To remove both, run `mentat uninstall --ollama` first.")
    if not confirm("Remove mentat from this computer: the program, its engine, its icon and its start with the computer?", args.yes):
        return 1
    share, wsl = engine.DIR.parent, detect_os() == "wsl"
    models = [m["name"] for m in engine.models() + engine.unused() if engine.files(m["name"])]
    chats = [p for name in CHATS if (p := share / name).exists()]
    if not args.yes and not r.dry_run:  # with --yes only what a flag names
        args.models = args.models or bool(models) and _yes(f"Delete the {len(models)} downloaded models too?")
        args.chats = args.chats or bool(chats) and _yes("Delete your chats, notes and logs too? They can't be brought back.")
        args.settings = args.settings or settings.folder().exists() and _yes("Delete your settings, rules and approvals too?")
    failed = []

    @contextlib.contextmanager
    def part(what: str, by_hand: str):
        """One that fails is said, and the others still go, the mentat command too: without sudo it could else never go."""
        try:
            yield
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, http.client.HTTPException) as e:
            failed.append(what)
            warn(f"{what}: {e}\n         To do it by hand: {by_hand}")

    if sys.platform.startswith("linux") and not r.dry_run:
        from . import starter
        with part("mentat's icon and start", f"delete {starter._unit()} and mentat's files in {starter._data() / 'applications'}"):
            for line in starter.remove(wsl):
                print(f"  {line}")
        from . import shelltab
        with part("Tab for mentat's commands", "delete mentat's line at the end of ~/.zshrc"):
            for gone in shelltab.remove():
                print(f"  removed {gone}")
    with part("The firewall rule that an older mentat gave Ollama", f"delete {ollama.RULE} and {ollama.RULE_UNIT}, those that are there"):
        if ollama.RULE_UNIT.exists() and not r.dry_run and not args.settings and (line := settings.left_offline()):
            print(f"  {line}")
        if settings.was_offline() and ollama.RULE_UNIT.exists() and not r.dry_run and not args.settings:
            raise RuntimeError("it is the only sign that mentat offline was on, and your settings can't be saved")
        ollama.remove_rule(r)
    if not r.dry_run:
        with part("The engine", f"delete {engine.DIR}"):  # stopped before the models go: one that is answering would stay
            engine.stop()
    for name in models if args.models else []:
        with part(name, f"delete {engine.files(name)['model'].parent}"):
            print(f"  would remove {name}" if r.dry_run else f"  {engine.remove(name)}")
    if not r.dry_run:
        with part("The engine", f"delete {engine.DIR}"):
            engine.uninstall()
    if ollama.DROPIN.exists():
        with part("The settings that an older mentat gave Ollama", f"sudo rm -f {ollama.DROPIN} && sudo systemctl daemon-reload && sudo systemctl restart ollama"):
            ollama.remove_config(r)
    for p in [*(chats if args.chats else []), *([settings.folder()] if args.settings and settings.folder().exists() else [])]:
        with part(str(p), "delete it"):
            if not r.dry_run:
                shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()
            print(f"  {'would delete' if r.dry_run else 'deleted'} {p}")
    dry = r.dry_run  # then a flag says what would go
    left = ([f"your settings and rules ({settings.folder()})"] if settings.folder().exists() and not (dry and args.settings) else []) + (
        [f"your chats ({share})"] if any(p.exists() for p in chats) and not (dry and args.chats) else []) + (
        [f"the models ({engine.MODELS})"] if any(map(engine.files, models)) and not (dry and args.models) else []) + (
        ["Ollama"] if ollama.installed() else [])
    gone = True
    with part("The mentat command", "uv tool uninstall mentat"):
        gone = _remove_program(r)
    print(("Not everything could be removed, see above." if failed else "Done.") + (f" Still here: {', '.join(left)}." if left else "") + (
        "" if gone else " " + PROGRAM_STAYS))
    return int(bool(failed))


CHATS = ("sessions", "context", "traces", "cli-history", "scratch", "data", "workspaces", "no-folder", "undo", "page.json", "prefill.json", "stats.json", "context-overflow.log")
PROGRAM_STAYS = "The mentat command itself wasn't installed with uv, so remove it the way you installed it."


def _yes(question: str) -> bool:
    return sys.stdin.isatty() and input(f"{question} [y/N] ").strip().lower() in ("y", "yes")


def _remove_program(r: Runner) -> bool:
    """The command, last: this process still runs from it. False when uv doesn't have it, as in a clone or with pip."""
    where = Path(sys.prefix)
    if where.name != "mentat" or not (where / "uv-receipt.toml").is_file():
        return False
    uv = release.uv() or "uv"
    if r.dry_run:
        print("  would remove the mentat command")
        return True
    done = subprocess.run([uv, "tool", "uninstall", "mentat"], capture_output=True, text=True, check=False)
    if done.returncode:
        raise RuntimeError(f"uv didn't remove it: {done.stderr.strip()[-300:] or done.returncode}")
    shutil.rmtree(release.own_python()["UV_PYTHON_INSTALL_DIR"], ignore_errors=True)  # this process has loaded what it still needs
    return True


def confirm_fresh(model: str, dry_run: bool) -> bool:
    """--fresh deletes the downloaded model, so it needs the word typed in a terminal. --yes does not cover it."""
    if dry_run:
        print(f"\n(dry run) Fresh start would remove the downloaded model {model}, then set up again.")
        return True
    print(f"\nFresh start: the downloaded model {model} is removed, then setup runs again.")
    print(f"{llm.engine_name()}, WSL, your projects, your Linux user and every other model stay as they are.")
    if not sys.stdin.isatty():
        print("  Not a terminal: --fresh needs you to type the word, so run it in a terminal window.")
        return False
    return input("Type 'fresh' to go ahead: ").strip().lower() == "fresh"


def fresh_reset(r: Runner, model: str) -> None:
    """Remove this run's model so setup downloads it again."""
    if r.dry_run or model not in llm.local_models():
        print(f"  would remove {model}" if r.dry_run else f"  no downloaded {model} to remove")
    else:
        print("  " + engine.remove(model))


# ---------- entry ----------

CHAT = "agent"  # hidden subcommand name of the chat (see main)

def _sampling(kind):
    """--temperature / --seed: a finite number, 0 or more (Ollama gets invalid JSON for nan or inf)."""
    def parse(text: str):
        import math
        try:
            v = kind(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"not a number: {text}") from None
        if not math.isfinite(v) or v < 0:
            raise argparse.ArgumentTypeError(f"must be a finite number, 0 or more: {text}")
        return v
    return parse


def _other_agents(text: str) -> dict[str, str]:
    try:
        return other_agents.parse(text)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


def _auto_preset(name: str) -> str:
    from . import presets
    every, wrong = presets.load()
    if name.strip().lower() not in every:
        raise argparse.ArgumentTypeError(f"no preset {name!r}; there is: {', '.join(every)}" + (f" ({wrong})" if wrong else ""))
    return name


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mentat",
                                description="Private local-only AI coding: llama.cpp + open model, in a page of its own or the terminal.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    s = sub.add_parser("setup", help="install and configure everything")
    s.add_argument("--tier", default="auto", choices=["auto", *ORDER], help="model size (default: auto)")
    s.add_argument("--model", help="use this model instead of the tier's (e.g. qwen3.8:27b-q3)")
    s.add_argument("--yes", "-y", action="store_true", help="don't ask before starting")
    s.add_argument("--dry-run", action="store_true", help="show what would run, change nothing")
    s.add_argument("--app-only", action="store_true", help="only mentat's entry in your apps, Tab for its commands, its port and its start with the computer")
    s.add_argument("--skip-vscode", action="store_true", help="does nothing any more: mentat needs no VS Code")  # install.sh knows ours by it
    s.add_argument("--fresh", action="store_true",
                   help="remove mentat's settings and downloaded models first, then set up again (asks you to type 'fresh')")
    s.add_argument("--source", help="(Windows) where WSL installs mentat from: git URL or local path")
    s.add_argument("--from-windows", action="store_true", help=argparse.SUPPRESS)
    s.set_defaults(func=cmd_setup)

    mo = sub.add_parser("models", help="show the model tiers, which fits, and downloaded models; "
                        "'ensure' installs missing default models")
    mo.add_argument("action", nargs="?", choices=["ensure"])
    mo.add_argument("--check", action="store_true", help="with ensure: only list missing defaults, download nothing")
    mo.add_argument("--json", action="store_true", help="with ensure: print {\"missing\": [...]} as JSON")
    mo.add_argument("--model", help="with ensure: the model in use (default: the tier's)")
    mo.add_argument("--dry-run", action="store_true")
    mo.set_defaults(func=cmd_models)
    gq = sub.add_parser("gpu", help="show the GPU queue: running job, waiting jobs, loaded model, VRAM")
    gq.add_argument("--json", action="store_true", help="print JSON instead of text")
    gq.set_defaults(func=lambda a: gpuqueue.main(["--json"] if a.json else []))

    en = sub.add_parser("engine", help="llama.cpp's server and its models")
    en.add_argument("what", nargs="?", default="status", choices=["status", "start", "stop", "install", "models", "get", "unload", "remove"])
    en.add_argument("name", nargs="?", help="with get, unload or remove: a model")
    en.add_argument("--force", action="store_true", help="with unload: also when a model is answering")
    en.add_argument("--json", action="store_true", help="with models: print JSON")
    en.set_defaults(func=cmd_engine)

    si = sub.add_parser("sietch", help="what protects you from a wrong command, and the sites that mentat may send to")
    si.add_argument("part", nargs="?", choices=["on", "sites", "trust"], help="on: install what the sandbox needs; sites: the trusted sites; trust on: sites can be added for 10 minutes")
    si.add_argument("what", nargs="?", default="list", choices=["list", "add", "remove", "on", "off"])
    si.add_argument("site", nargs="?", help="such as harbor.corp:8443 or github.com/owner/repo")
    si.add_argument("--every", action="store_true", help="with add: for every project, not only the one in this folder")
    si.set_defaults(func=cmd_sietch)

    ch = sub.add_parser("chart", help="numbers and tests from a data file (CSV, TSV, Parquet), for people and agents")
    ch.add_argument("file", nargs="?", help="CSV, TSV or Parquet")
    ch.add_argument("what", nargs="?", metavar="DESCRIPTION", help="what to show, as one JSON object; without it you get the file's columns and how to write one")
    ch.add_argument("--demo", action="store_true", help="instead of a file: every chart on 400 made-up tablet batches, or the one that a DESCRIPTION asks for")
    ch.set_defaults(func=cmd_chart)

    rn = sub.add_parser("run", help="run a saved analysis (FILE.mentat) on its data files, its Snowflake database or its SQL Server")
    rn.add_argument("file", nargs="?", metavar="FILE", help="the .mentat file. A folder, or nothing for this one, lists the analyses in it")
    rn.add_argument("--with", dest="inputs", nargs="+", action="extend", default=[], metavar="NAME=VALUE", help="what it asks, such as from=2026-01-31 or from=today-30d, or lots=@lots.txt for a list from a file; the others keep the file's own start")
    rn.add_argument("--only", nargs="+", action="extend", default=[], metavar="FILTER", help="read only these rows, such as \"lot=L0001,L0002\", \"lot!=L0003\" or \"made>=today-30d\", in quotes; any column of the query works, and several have to hold together")
    rn.add_argument("--chart", action="append", metavar="NAME", help="only this chart, by its name in the file; may be given again")
    rn.add_argument("--again", action="store_true", help="read the database anew. Without it, rows of the same query and inputs that are still here are used")
    rn.add_argument("--last", action="store_true", help="show the newest run of this file again, from the record that each run leaves, without running anything")
    who = rn.add_argument_group("signing in to a database", "Once for each, then mentat remembers it. Snowflake opens a page in your browser, unless you give a key file. SQL Server takes your Windows sign-in, or a database user, whose password is asked here and kept only in the desktop's password store.")
    who.add_argument("--user", help="your user name there")
    who.add_argument("--role", help="Snowflake: best one that can only read")
    who.add_argument("--warehouse", help="Snowflake: which one runs the query")
    who.add_argument("--schema", help="Snowflake: where tables without a schema are looked for")
    who.add_argument("--company", action=argparse.BooleanOptionalAction, default=None, help="Snowflake: sign in with your company's own login")
    who.add_argument("--key-file", metavar="FILE", help="Snowflake: sign in with this private key, without a page. Its password, if it has one, comes from PRIVATE_KEY_PASSPHRASE, else it is asked here and kept only in the desktop's password store")
    who.add_argument("--windows", action="store_true", default=None, help="SQL Server: go back to your Windows sign-in, in WSL")
    rn.set_defaults(func=cmd_run)

    cv = sub.add_parser("convert", help="turn a JMP script (.jsl) into saved analyses, one for each button of its menu")
    cv.add_argument("file", metavar="MENU.jsl", help="the script. Those that its buttons start are looked for beside it")
    cv.add_argument("--to", metavar="FOLDER", help="where the .mentat files go (default: beside the script)")
    cv.add_argument("--answer", action="append", default=[], metavar="NAME=ANSWER", help="answers a question ahead, by the name that the command shows for it; may be given again")
    cv.add_argument("--replace", action="store_true", help="write over the files of an earlier try")
    cv.set_defaults(func=cmd_convert)

    lp = sub.add_parser("loops", help="show open loops: launched jobs and promises not yet collected")
    lp.add_argument("what", nargs="*", metavar="done TARGET",
                    help="`done <thread-or-PR>`: exit 0 only if its PRs are merged and its loops are closed")
    lp.add_argument("--collect", metavar="ID", help="mark a finished loop as read")
    lp.add_argument("--dismiss", metavar="ID", help="give up on a loop")
    lp.set_defaults(func=cmd_loops)

    pw = sub.add_parser("pr", help="wait for a pull request and say how it ended: merged, ready, conflict or red")
    pw.add_argument("action", choices=["watch"])
    pw.add_argument("number", help="the pull request's number, in this folder's GitHub project")
    pw.set_defaults(func=cmd_pr)

    co = sub.add_parser("config", help="show or save your settings, for the terminal and the page")
    co.add_argument("words", nargs=argparse.REMAINDER, metavar="NAME [VALUE | --reset | --remove COMMAND]",
                    help="one setting, its new value (for allowCommands: one more command), or --reset for the default")
    co.set_defaults(func=cmd_config)

    wb = sub.add_parser("web", help="the chat as a page in your browser, on this computer only")
    wb.add_argument("--dir", action="append", metavar="FOLDER", help="the project (default: this folder)")
    wb.add_argument("--no-open", action="store_true", help="only print the address")
    wb.add_argument("--app", action="store_true", help="in a window of its own, with the page in the background: what mentat's icon does")
    wb.add_argument("--boot", choices=["on", "off"], help="whether the page starts with the computer")
    wb.add_argument("--serve", action="store_true", help="run without a browser, as mentat's own start with the computer does")
    wb.set_defaults(func=cmd_web)

    us = sub.add_parser("use", help="download a model if needed")
    us.add_argument("model", help="model name, e.g. qwen3.5:9b (`mentat models` lists them)")
    us.add_argument("--dry-run", action="store_true")
    us.set_defaults(func=cmd_use)

    de = sub.add_parser("demo", help="open a small project with bugs to try the agent on")
    de.add_argument("--reset", action="store_true", help="put the demo files back to the start")
    de.add_argument("--no-open", action="store_true", help="don't open the page")
    de.add_argument("--check", action="store_true", help="tell which of the demo's three bugs are fixed")
    de.add_argument("--test", action="store_true",
                    help="let mentat fix a fresh copy alone, then check it (exit code 0 = all fixed)")
    de.add_argument("--model", help="with --test: use this model")
    de.set_defaults(func=cmd_demo)

    d = sub.add_parser("doctor", help="check that everything works")
    d.add_argument("--speed", action="store_true", help="also load the model and measure speed")
    d.add_argument("--fix", action="store_true", help="put mentat back in your apps if it is missing, and repair its start with the computer")
    d.add_argument("--database", nargs="?", const="", metavar="SERVER/DATABASE", help="only this, in WSL: can mentat read a SQL Server with your Windows sign-in? The name of an ODBC source is looked up once")
    d.set_defaults(func=cmd_doctor)

    up = sub.add_parser("update", help="update mentat to the newest release")
    up.add_argument("--ext-only", action="store_true", help="only what follows a new version: the app entry, the models")
    up.add_argument("--back", action="store_true", help="go back to the release that was here before the last update")
    up.add_argument("--notes", nargs="*", metavar="WHAT", help="only say what's new since your last update, in one VERSION, in `all` of them, or where the notes say WHAT")
    up.add_argument("--dry-run", action="store_true")
    up.set_defaults(func=lambda a: cmd_update(a) if a.notes is None else cmd_news(" ".join(a.notes)))

    tr = sub.add_parser("try", help="try an open PR (or main) in a page of its own, beside your mentat")
    tr.add_argument("ref", nargs="?", help="PR number, or main")
    tr.add_argument("--list", action="store_true", help="list open PRs with green CI")
    tr.add_argument("--all", action="store_true", help="with --list, include PRs whose CI isn't green")
    tr.add_argument("--status", action="store_true", help="show which one you tried last")
    tr.add_argument("--dir", metavar="FOLDER", help="the project to open in it (default: this folder)")
    tr.add_argument("--json", action="store_true", help="one JSON line, and no page")
    tr.set_defaults(func=cmd_try)

    # The chat: plain `mentat [options] [TASK]`. main() routes it here; "agent" is its old name, kept hidden
    # so extensions and scripts from before Dec 18 2026 still start.
    ag = sub.add_parser(CHAT, prog="mentat", usage="mentat [options] [TASK]", help=argparse.SUPPRESS,
                        description="Chat with the local-only coding agent in this folder (talks only to the model server on 127.0.0.1).")
    p.chat = ag
    ag.add_argument("task", nargs="?", help="optional first task to run")
    ag.add_argument("--dir", "-C", action="append",
                    help="project folder (default: current directory); repeat it to work in several projects at once")
    ag.add_argument("--model", "-m", help="model name (default: tier default)")
    ag.add_argument("--context", type=int, help="context window in tokens (default: this computer's tier)")
    ag.add_argument("--plan", action="store_true", help="start in PLAN mode (read-only)")
    ag.add_argument("--profile", default="coder", choices=list(agent.PROFILES),
                    help="specialist profile: coder, sysops, ux, stats (default: coder)")
    ag.add_argument("--sysops", action="store_true", help="shorthand for --profile sysops (PLAN mode + read-only Linux allowlist)")
    ag.add_argument("--incognito", action="store_true", help="do not save session or history")
    ag.add_argument("--history-days", type=int, metavar="N",
                    help="auto-delete past chats older than N days (0 keeps them)")
    ag.add_argument("--allow", help="comma-separated command prefixes allowed without asking (empty to ask for all)")
    ag.add_argument("--allow-add", metavar="PREFIXES",
                    help="comma-separated command prefixes added to the default allowlist for this chat (`mentat config allowCommands` keeps one)")
    ag.add_argument("--read-dir", action="append", default=[], metavar="PATH",
                    help="extra folder mentat may read without asking (repeatable), e.g. a sibling ETL repo")
    ag.add_argument("--auto-edit", action=argparse.BooleanOptionalAction, help="apply file edits without asking")
    ag.add_argument("--hands-off", action="append", default=[], metavar="PATH",
                    help="start in Hands-off mode: edits, deletes and runs commands inside PATH without asking (repeatable)")
    ag.add_argument("--other-agents", type=_other_agents, metavar="AGENT=CHOICE,...",
                    help="AI agents that Hands-off may start in this chat, e.g. claude=allow,codex=ask; all others are rejected")
    ag.add_argument("--auto-preset", type=_auto_preset, metavar="NAME",
                    help="start in auto mode with this preset: default, aggressive, or one of your own")
    ag.add_argument("--attribution", action=argparse.BooleanOptionalAction,
                    help="add the mentat Co-Authored-By trailer to commits and the PR footer (on unless saved otherwise)")
    ag.add_argument("--worktrees", action=argparse.BooleanOptionalAction, default=None,
                    help="workers change files in their own git worktree and branch, with a checkpoint per step (on in the terminal chat)")
    ag.add_argument("--checks", action=argparse.BooleanOptionalAction,
                    help="run the project's checks (tests, syntax) after edits and repair failures (on unless saved otherwise)")
    ag.add_argument("--notify", action=argparse.BooleanOptionalAction,
                    help="a desktop notification when mentat needs you, or ends a run of 30 seconds or more, while you're in another app (on unless saved otherwise)")
    ag.add_argument("--once", action="store_true", help="exit after finishing the first task")
    ag.add_argument("--temperature", type=_sampling(float), metavar="T",
                    help="sampling temperature for every model call, e.g. 0 for repeatable scripted runs "
                         "(same as MENTAT_TEMPERATURE=T)")
    ag.add_argument("--seed", type=_sampling(int), metavar="N", help="fixed sampling seed (same as MENTAT_SEED=N)")
    old = ag.add_mutually_exclusive_group()  # opening a saved chat; a TASK after it is sent there
    old.add_argument("-c", "--continue", dest="last", action="store_true", help="open the last chat of this folder")
    old.add_argument("-r", "--resume", nargs="?", const="", metavar="NAME",
                     help="pick a chat of this folder from a list, or open the one with NAME in its title")
    ag.add_argument("--orchestrator", action=argparse.BooleanOptionalAction, default=None,
                    help="an orchestrator answers you while its workers do the work (same model, two contexts; on in the terminal chat)")
    ag.add_argument("--hardware", default="auto", choices=["auto", "full", "small", "cpu"],
                    help="hardware tier: model and limits for this machine (default: auto, from VRAM; "
                         "MENTAT_VRAM_GB=N simulates a smaller GPU)")
    ag.add_argument("--json", action="store_true", help="line-delimited JSON protocol on stdin/stdout (for mentat's page)")
    ag.add_argument("--saved", action="store_true", help="with --json: start with your saved settings, as the terminal chat does")
    ag.set_defaults(func=cmd_agent)

    u = sub.add_parser("uninstall", help="remove mentat; it asks before it deletes chats, models or settings. --ollama removes only Ollama")
    u.add_argument("--models", action="store_true", help="also delete the downloaded models")
    u.add_argument("--chats", action="store_true", help="also delete your chats, notes and logs")
    u.add_argument("--settings", action="store_true", help="also delete your settings, rules and approvals (~/.config/mentat)")
    u.add_argument("--yes", "-y", action="store_true")
    u.add_argument("--dry-run", action="store_true")
    u.add_argument("--ollama", action="store_true", help="remove Ollama itself and its models from this computer; mentat stays")
    u.add_argument("--keep-ollama", action="store_true", help="keep Ollama and don't offer to remove it again")
    u.add_argument("--json", action="store_true", help="with --ollama: only say whether removing it can be offered")
    u.set_defaults(func=cmd_uninstall)
    return p


def cmd_sietch(args) -> int:
    from . import boxsetup, sietch, sites
    from .access import Access
    if args.part == "on":
        return _sandbox(Runner())
    acc = Access(Path.cwd())
    if args.part == "trust" and args.what not in ("on", "off", "list") or args.part != "trust" and args.what in ("on", "off") or args.part == "trust" and args.site:
        bad("that is `mentat sietch trust on` or `off`, and `mentat sietch sites add` or `remove`")
        return 2
    if args.what != "list":
        if args.part != "trust" and not args.site:
            bad(f"name the site: mentat sietch sites {args.what} harbor.corp:8443")
            return 2
        if not sys.stdin.isatty():  # a command that mentat runs has no terminal: only the person changes this list
            bad("run this yourself in a terminal")
            return 1
        try:
            if args.part == "trust":
                sites.allow(acc, args.what == "on")
                ok("Sites can be added for the next 10 minutes" if args.what == "on" else "Trusting new sites is off")
                return 0
            site = sites.change(acc, args.site, args.what == "add", not args.every)
        except ValueError as e:
            bad(f"{args.site or 'trust'}: {sites.typed_why(e)}")
            return 1
        ok(f"{site} {'added' if args.what == 'add' else 'removed'}")
        return 0
    if not args.part:
        why = sietch.missing()
        (warn if why else ok)(f"Sandbox off. {why}" if why else boxsetup.ON)
    mine = sites._names(acc._load().get("sites"))
    print("Trusted sites, where a command may send without asking:")
    named = sites.named(acc)
    for site in sites.trusted(acc):
        print(f"  {site}" + ("" if site in mine else "  (this project)" if site in named else "  (this project, git and gh only)"))
    if not sites.trusted(acc):
        print("  none yet")
    left = -(-sites.allowed(acc) // 60)
    print(f"Sites can be added for {left} more min: mentat sietch sites add harbor.corp:8443" if left else
          "Trusting new sites is off. Turn it on for 10 minutes: mentat sietch trust on")
    return 0


def cmd_loops(args) -> int:
    from . import donegate, loops
    root = Path.cwd()
    if args.what:
        if len(args.what) < 2 or args.what[0] != "done":
            print("usage: mentat loops done <thread-or-PR>")
            return 2
        ok, lines = donegate.check(root, " ".join(args.what[1:]))
        print("\n".join(lines))
        return 0 if ok else 1
    for lid, fn in ((args.collect, loops.collect), (args.dismiss, loops.dismiss)):
        if lid and not fn(root, lid):
            print(f"no such loop to update: {lid}")
            return 1
    loops.poll(root)
    print(loops.block(root) or "No open loops.")
    return 0


def cmd_chart(args) -> int:
    from .erg import chart, demo, duck, spec
    path, what = args.file, args.what
    if args.demo and what or not args.demo and not path:
        print("Give a file, such as `mentat chart lots.csv`, or --demo in its place.", file=sys.stderr)
        return 2
    if args.demo:
        path, what = "", path

    def show(what, whole=True):
        found = chart.answer(path, what, say=lambda text: print(text, file=sys.stderr), picture=sys.stdout.isatty())
        if found.plot:  # a person looks; a script or an agent gets the text alone
            from .erg import draw
            print(draw.paint(found.plot, shutil.get_terminal_size().columns, not os.environ.get("NO_COLOR")) + "\n")
        print(found.text() if whole else found.head)
    try:
        path = path or str(demo.file())
        if args.demo and not what:
            for d in demo.SHOWS:
                print(demo.command(d) + "\n", flush=True)
                show(d, whole=False)
                print("\n")
            print(f"Copy one and change it: alone it also gives its table and test. This one finds what made the tablets soft:\n\n{demo.command(demo.WHY)}\n\n"
                  "The columns are batch, dryer, press, test_date, moisture_pct and hardness_n.\nFor your own data put a file in place of --demo. `mentat chart FILE` lists its columns.")
            return 0
        show(what)
    except duck.DataError as e:
        print(e, file=sys.stderr)
        return 2
    if not what:
        print(f"\nNext: mentat chart {shlex.quote(path)} '{{...}}'\n{spec.PAGE}", end="")
    return 0


def cmd_run(args) -> int:
    from .erg import runfile
    return runfile.command(args)


def cmd_convert(args) -> int:
    from .erg import convertfile
    return convertfile.command(args)


def cmd_pr(args) -> int:
    from . import donegate, prwatch
    n = donegate.parse_pr(args.number)
    if not n:
        print("usage: mentat pr watch NUMBER")
        return 2
    code, line = prwatch.watch(n)
    print(line)
    return code


class _Terminated(BaseException):
    pass


def _on_sigterm(_signum, _frame):
    raise _Terminated()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    warnings.filterwarnings("ignore", category=SyntaxWarning)  # about code that mentat only reads, such as a command's
    p = build_parser()
    sub = next(a for a in p._actions if isinstance(a, argparse._SubParsersAction))
    if argv[:1] in (["-h"], ["--help"]):  # the chat's options, then the other commands
        print(p.chat.format_help().replace("[TASK]\n", "[TASK]\n       mentat COMMAND ... (mentat COMMAND -h for its options)\n", 1))
        print("commands:")
        for c in sub._choices_actions:
            if c.help != argparse.SUPPRESS:
                print(f"  {c.dest:<10}  {c.help}")
        return 0
    commands = sub.choices
    if not argv or (argv[0] not in commands and argv[0] != "--version"):
        argv = [CHAT, *argv]  # bare `mentat`, `mentat "fix the test"`, `mentat --json ...` open the chat
    args = p.parse_args(argv)
    if not getattr(args, "dry_run", False):  # that one changes nothing
        ownfolders.close()
        undostore.forget_old()
    prev_term = None
    if hasattr(signal, "SIGTERM"):
        try:
            prev_term = signal.signal(signal.SIGTERM, _on_sigterm)
        except ValueError:  # not main thread (e.g. unit test)
            pass
    try:
        return args.func(args)
    except _Terminated:
        return 0 if getattr(args, "json", False) else 143
    except KeyboardInterrupt:
        if not getattr(args, "json", False):
            print("\nStopped.")
        return 130
    finally:
        if prev_term is not None:
            signal.signal(signal.SIGTERM, prev_term)


if __name__ == "__main__":
    sys.exit(main())
