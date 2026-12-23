"""mentat command line."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

from . import __version__, agent, banner, daemons, demo, devchannel, engine, enginebuild, gpuqueue, hardware, llamacpp, llm, offline, ollama, ollama_removal, reviewer, sources, vscode, windows
from .models import ORDER, TIERS, VISION, Tier, get_tier, pick_tier
from .system import Machine, Runner, detect
from .working import WorkingUI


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


def make_ask(args: argparse.Namespace):
    """Yes/no for optional changes like updating VS Code: --update-vscode says yes; otherwise ask
    in a terminal, and say no when nobody can answer. --yes does not cover it."""
    def ask(question: str) -> bool:
        if getattr(args, "update_vscode", False):
            return True
        if not sys.stdin.isatty():
            print("         (not a terminal; pass --update-vscode to allow this)")
            return False
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    return ask


def should_disable_copilot(args: argparse.Namespace) -> bool:
    if getattr(args, "keep_copilot", False):
        return False
    if getattr(args, "yes", False) or not sys.stdin.isatty():
        return True
    ans = input("  Disable VS Code Copilot / built-in AI features? [Y/n] ").strip().lower()
    return ans in ("", "y", "yes")


# ---------- models ----------

def cmd_models(args: argparse.Namespace) -> int:
    if getattr(args, "action", None) == "ensure":
        emit = (lambda obj: print(json.dumps(obj), flush=True)) if args.json else None
        return ensure_defaults(Runner(dry_run=args.dry_run), check_only=args.check, emit=emit,
                               model=args.model, reviewer_setting=args.reviewer)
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
        vm, vgb = VISION[name]
        print(f"          with --vision: {vm} ({vgb:g} GB), also reads images")
    print("\nPick one with: mentat setup --tier cpu|small|medium|large [--vision]  (default: auto)")
    have = llm.local_models()
    if have:
        print("\nDownloaded:")
        for name in have:
            print(f"  {name}")
    return 0


# ---------- use ----------

def _engine_up() -> bool:
    return llamacpp.on() or ollama.running()  # mentat starts llama.cpp itself when it needs it


def cmd_use(args: argparse.Namespace) -> int:
    """Download a model if needed and make it the mentat extension's model, keeping everything else."""
    r = Runner(dry_run=args.dry_run)
    if not r.dry_run and not _engine_up():
        bad("Ollama isn't running (try: sudo systemctl restart ollama)")
        return 1
    model = args.model
    if r.dry_run or not (engine.complete(model) if llamacpp.on() else ollama.has_model(model)):
        if not r.dry_run and offline.is_on() and not (llamacpp.on() and model in llm.local_models()):
            bad("offline mode is on; run 'mentat offline off' to download, then turn it back on")
            return 1
        print(f"Downloading {model}")
        model = download_model(r, model, "hf" if args.from_hf else args.source_models)
        if model is None:
            return 1
    args.model = model
    settings = vscode.user_settings_path(detect().os)
    if settings:
        vscode.merge_json_file(settings, {"mentat.model": args.model}, r)
        ok(f"mentat now uses {args.model}. If VS Code is open: Ctrl+Shift+P > Developer: Reload Window.")
    return 0


# ---------- downloading ----------

def download_model(r: Runner, model: str, source: str = "auto") -> str | None:
    """Get `model` from the first enabled source that works: Docker Hub, then the Ollama library, then Hugging
    Face (sources.py; `mentat sources` turns one off). It installs under its own name whatever the source and
    must pass a tool-call check. Returns the installed name."""
    if llamacpp.on():
        if not r.dry_run and not engine.binary():
            moving = ollama.installed()
            print("  mentat now runs its models with llama.cpp instead of Ollama. It downloads llama.cpp and its own copy of the models."
                  if moving else "  llama.cpp")
            try:
                ok(engine.install())
            except (OSError, RuntimeError, ValueError) as e:
                bad(str(e) + (". To stay on Ollama for now: mentat engine use ollama" if moving else ""))
                return None
        if source not in ("auto", "docker"):
            warn(f"llama.cpp's files come from Docker Hub only, not from {source}")
        try:
            ok("would download it for llama.cpp" if r.dry_run else
               f"already downloaded: {model}" if engine.complete(model) else engine.get(model))
        except (OSError, RuntimeError, ValueError) as e:
            if model not in llm.local_models():
                bad(str(e))
                return None
            warn(f"{model} works, but its other files (vision, drafter) could not be checked: {e}")
        return model
    if not r.dry_run and ollama.has_model(model):
        ok(f"already downloaded: {model}")
        return model
    got = sources.install(r, model, None if source == "auto" else source, say=print)
    if got is None:
        bad(f"could not download {model} from {source if source != 'auto' else ', '.join(sources.enabled())}. "
            "If this network blocks them, ask IT to allow Docker Hub, ollama.com or Hugging Face, "
            "or turn a source back on with 'mentat sources on NAME'.")
        return None
    ok(f"{model} from {got.source}")
    return model


def _panel_settings(os_name: str) -> tuple[str, str]:
    """mentat.model and mentat.reviewer from VS Code's user settings ("" / "auto" when unset or unreadable)."""
    path = vscode.user_settings_path(os_name)
    try:
        data = json.loads(vscode.strip_jsonc(path.read_text(encoding="utf-8")) or "{}") if path and path.is_file() else {}
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    return str(data.get("mentat.model") or "").strip(), str(data.get("mentat.reviewer") or "auto").strip()


def mentat_defaults(m: Machine | None = None) -> set[str]:
    """mentat's own defaults for this machine: its tier's model, that tier's vision model and the reviewer
    pick. Only these install without asking (#437). Anything else (another tier's 30B model, a name typed
    into Settings, a typo) asks first: a Download button in VS Code, `mentat use NAME` in a terminal."""
    m = m or detect()
    tier = pick_tier(m.vram_gb)
    return {tier.model, VISION[tier.name][0], reviewer.PREFERRED[0]}


def models_in_use(m: Machine | None = None, model: str | None = None, reviewer_setting: str | None = None) -> list[str]:
    """The models this machine runs: the panel's model (else the tier's) and the reviewer (auto = the one setup
    installs: 12 GB+, another family; off = none). `model` / `reviewer_setting` come from the extension
    (profiles, workspace, Remote-WSL); None reads VS Code's user settings, so `mentat update` in a terminal
    follows the panel too."""
    m = m or detect()
    if model is None or reviewer_setting is None:
        set_model, set_rev = _panel_settings(m.os)
        model = set_model if model is None else model
        reviewer_setting = set_rev if reviewer_setting is None else reviewer_setting
    worker = model.strip() or pick_tier(m.vram_gb).model
    out = [worker]
    rs = (reviewer_setting or "auto").strip()
    if rs.lower() in ("off", "none", "false", "no", ""):
        return out
    rev = rs if rs.lower() != "auto" else reviewer.PREFERRED[0]
    if rs.lower() == "auto" and ((m.vram_gb or 0) < 12 or reviewer.family(rev) == reviewer.family(worker)):
        return out
    if rev not in out:
        out.append(rev)
    return out


def default_models(m: Machine | None = None, model: str | None = None, reviewer_setting: str | None = None) -> list[str]:
    """The models in use that install without asking: the ones that are mentat's own defaults here."""
    m = m or detect()
    own = mentat_defaults(m)
    return [x for x in models_in_use(m, model, reviewer_setting) if x in own]


def _missing(defaults: list[str]) -> list[str]:
    have = {x for x in llm.local_models() if not llamacpp.on() or engine.complete(x)}  # weights without vision aren't done
    if llamacpp.on() and not engine.binary():
        have = set()  # download_model() gets the engine first
    return [x for x in defaults if x not in have and f"{x}:latest" not in have]


def cmd_engine(args) -> int:
    if args.what == "use" and args.name not in ("llamacpp", "ollama"):
        bad("say `mentat engine use llamacpp` or `mentat engine use ollama`")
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
            print(getattr(engine, args.what)(*([args.name] if args.name else [])))
    except (OSError, RuntimeError, ValueError) as e:
        bad(str(e))
        return 1
    return 0


def ensure_defaults(r: Runner, check_only: bool = False, emit=None, model: str | None = None,
                    reviewer_setting: str | None = None) -> int:
    """Install any missing default model, without asking. A local check comes first, so nothing touches the
    network when every default is there. One install at a time across windows (lock, then check again)."""
    def say(obj: dict) -> None:
        if emit:
            emit(obj)
    if os.environ.get("MENTAT_MODEL_ENSURE", "").lower() == "off" or offline.is_on():
        say({"missing": [], "skipped": True})  # sandboxes, tests, or no internet
        return 0
    if not r.dry_run and not _engine_up():
        bad("Ollama isn't running (try: sudo systemctl restart ollama)")
        return 1
    m = detect()
    in_use = models_in_use(m, model, reviewer_setting)
    defaults = [x for x in in_use if x in mentat_defaults(m)]
    missing = _missing(defaults)
    ask = _missing([x for x in in_use if x not in defaults])  # not a default: never downloaded without a yes
    say({"missing": missing, "ask": ask})
    if ask and not emit:
        for x in ask:
            warn(f"{x} is set in mentat's settings but isn't downloaded. It's not a default, so it won't download "
                 f"by itself: run `mentat use {x}` to download it.")
    if not missing:
        if not emit and not ask:
            ok("default models are downloaded")
        return 0
    if check_only:
        if not emit:
            print("missing: " + ", ".join(missing))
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
        todo = _missing(defaults)
        for i, x in enumerate(todo, 1):
            print(f"Default model {i} of {len(todo)}: {x}", flush=True)
            if download_model(r, x) is None:
                failed.append(x)
    return 1 if failed else 0


def cmd_sources(args: argparse.Namespace) -> int:
    try:
        if args.action in ("on", "off"):
            if not args.source:
                bad("name a source: docker, ollama or hf")
                return 1
            sources.set_enabled(args.source, args.action == "on")
    except ValueError as e:
        bad(str(e))
        return 1
    print(sources.describe())
    return 0


# ---------- setup ----------

def _setup_ollama(r: Runner, tier: Tier, m: Machine, steps: int) -> bool:
    print(f"\n[1/{steps}] Ollama")
    if m.os == "wsl" and not ollama.has_systemd():
        bad("systemd is off in WSL. Add '[boot]\\nsystemd=true' to /etc/wsl.conf, run 'wsl --shutdown' "
            "in Windows, then run setup again.")
        return False
    if ollama.installed():
        ok("already installed")
    else:
        ollama.install(r)

    print(f"\n[2/{steps}] Ollama settings: {tier.context // 1024}k context, localhost only")
    ollama.configure(r, tier)
    return True


def setup_linux(r: Runner, tier: Tier, m: Machine, args: argparse.Namespace) -> int:
    steps = 4 if args.skip_vscode else 5
    if llamacpp.on():
        print(f"\n[1/{steps}] llama.cpp")
        enginebuild.system_libraries(r)
        ok("would install it" if r.dry_run else engine.install())
        print(f"\n[2/{steps}] Settings: {hardware.detect().context // 1024}k context, this computer only")
    elif not _setup_ollama(r, tier, m, steps):
        return 1

    print(f"\n[3/{steps}] Model {tier.model}")
    model = download_model(r, tier.model, "hf" if args.from_hf else args.source_models)
    if model is None:
        return 1
    tier = replace(tier, model=model)
    # The reviewer model (the person's pick, see reviewer.PREFERRED): small enough to stay loaded beside the
    # worker on 12 GB or more. Another reviewer (--reviewer NAME) is downloaded when someone switches to it.
    rev = reviewer.PREFERRED[0]
    if (m.vram_gb or 0) >= 12 and reviewer.family(rev) != reviewer.family(tier.model):
        print(f"  Reviewer model {rev}")
        if not r.dry_run and not llamacpp.on() and ollama.has_model(rev):
            ok(f"already downloaded: {rev}")
        elif download_model(r, rev, args.source_models) is None:
            warn(f"could not download {rev}; mentat works without it (no reviewer)")
    if (not r.dry_run and (m.vram_gb or 0) >= 12 and tier.model != "qwen3.5:9b"
            and "qwen3.5:9b" not in llm.local_models() and sys.stdin.isatty()):
        ans = input("  Also download lightweight Vision companion qwen3.5:9b (~6.6 GB, 29/30)? [y/N] ").strip().lower()
        if ans in ("y", "yes"):
            download_model(r, "qwen3.5:9b", args.source_models)

    if not args.skip_vscode:
        print(f"\n[4/{steps}] VS Code and Mentat extension")
        code = vscode.find_code(m.os)
        if not code and m.os == "linux":
            vscode.install_linux(r)
            code = vscode.find_code(m.os) or ("code" if r.dry_run else None)
        elif code and not args.from_windows:  # the Windows side already checked
            vscode.check_version(r, code, m.os, make_ask(args))
        if code:
            vsix = vscode.bundled_vsix()
            if vsix.is_file():
                vscode.install_extension(r, code, str(vsix))
                ok("Mentat local-only VS Code extension installed from disk")
            settings = vscode.user_settings_path(m.os)
            if settings and not args.from_windows:  # the Windows side already wrote them
                merged = dict(vscode.PRIVACY_SETTINGS)
                if should_disable_copilot(args):
                    merged.update(vscode.COPILOT_DISABLE_SETTINGS)
                vscode.merge_json_file(settings, merged, r)
        else:
            warn("VS Code not found. On WSL, install VS Code on Windows (or run setup from Windows), then "
                 "run setup again.")

    print(f"\n[{steps}/{steps}] Check")
    if r.dry_run:
        return 0
    if llamacpp.on():
        engine.start()
        res = engine.check(tier.model)
        (ok if res["tools"] else warn)(f"{tier.model} answered at {res['tok_s']} tokens/sec" + ("" if res["tools"] else
                                       ", but didn't call a tool when asked to"))
        res = {"tokens_per_sec": res["tok_s"], "gpu_percent": 100}
    else:
        res = ollama.warm_check(tier.model)
        ok(f"{tier.model} answered at {res['tokens_per_sec']} tokens/sec, {res['gpu_percent']}% on GPU")
    if res["gpu_percent"] < 100 and m.vram_gb:
        warn("part of the model runs on the CPU (slower). A smaller tier would fit fully: mentat models")
    if not args.skip_vscode and demo.create():
        ok(f"demo project written to {demo.DEFAULT_PATH}")
    if not install_self(r, source=getattr(args, "source", None)):
        return 1
    me = "mentat" if not r.dry_run else demo.self_cmd()
    print("\nDone. Try it:")
    print(f"  {me} demo")
    print("  That opens a small project with bugs in VS Code. Then:")
    print("  1. If VS Code says Restricted Mode, click Trust (extensions stay off")
    print("     in folders you haven't trusted).")
    print("  2. Click the Mentat icon in the left bar and follow TRY.md.")
    print("  If VS Code was already open: Ctrl+Shift+P > Developer: Reload Window first.")
    print(f"Check everything any time: {me} doctor --speed")
    return 0


def _is_ephemeral_uvx(path: str | Path) -> bool:
    """True when *path* lives inside an ephemeral uvx cache environment."""
    raw = Path(path)
    uv_cache = os.environ.get("UV_CACHE_DIR")
    cache_path = Path(uv_cache).resolve() if uv_cache else None
    for candidate in (raw, raw.resolve()):
        posix = candidate.as_posix()
        if "/archive-" in posix or "/.cache/uv/" in posix or "/uv/cache/" in posix:
            return True
        if cache_path and (candidate == cache_path or candidate.is_relative_to(cache_path)):
            return True
    return False


def _tool_bin_dir() -> Path:
    return Path(os.environ.get("UV_TOOL_BIN_DIR") or os.environ.get("XDG_BIN_HOME") or Path.home() / ".local" / "bin")


def _installed_mentat() -> Path | None:
    """Locate a persistent installed `mentat` binary, ignoring ephemeral uvx paths."""
    cand = _tool_bin_dir() / "mentat"
    if cand.is_file() and os.access(cand, os.X_OK) and not _is_ephemeral_uvx(cand):
        return cand
    which = shutil.which("mentat")
    if which and not _is_ephemeral_uvx(which):
        return Path(which)
    return None


def install_self(r: Runner, source: str | None = None) -> bool:
    """Run with uvx, the `mentat` command disappears afterwards; install it so `mentat doctor`,
    `mentat demo` and the rest work in any new terminal."""
    if not source and _installed_mentat() is not None:
        return True
    src = source or windows.own_source() or demo.SOURCE
    uv_bin = shutil.which("uv")
    if not uv_bin:
        warn("uv not found; cannot install mentat.")
        return False
    res = r.run(["uv", "tool", "install", "--force", "--quiet", "--link-mode=copy", src], check=False)
    bin_dir = _tool_bin_dir().resolve()
    stripped = os.pathsep.join(
        p for p in os.environ.get("PATH", "").split(os.pathsep)
        if p and Path(p).resolve() != bin_dir
    )
    r.run([uv_bin, "tool", "update-shell"], check=False, env={"PATH": stripped})
    if r.dry_run:
        return True
    rc = 0 if res is None else res.returncode
    if rc != 0:
        warn(f"uv tool install failed (exit {rc}); run: uv tool install --force {src}")
        return False
    bin_path = _installed_mentat()
    if bin_path is None:
        warn(f"mentat did not install cleanly; try: uv tool install --force {src}")
        return False
    try:
        ver = subprocess.run([str(bin_path), "--version"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        ver = None
    if ver is None or ver.returncode != 0:
        warn(f"mentat did not install cleanly; try: uv tool install --force {src}")
        return False
    which = shutil.which("mentat")
    if which is None or _is_ephemeral_uvx(which):
        print("  The 'mentat' command is installed; open a new terminal to use it.")
    return True


def cmd_demo(args: argparse.Namespace) -> int:
    path = demo.DEFAULT_PATH
    if args.test:
        return demo.test(args.model)
    if args.check:
        if not (path / "checkout.py").is_file():
            bad(f"no demo in {path} (mentat demo --reset writes it)")
            return 2
        return 0 if demo.report(*demo.check(path)) else 1
    if demo.create(path, reset=args.reset):
        ok(f"{'reset' if args.reset else 'created'} {path}")
    else:
        ok(f"using {path} (start over with --reset)")
    code = None if args.no_open else vscode.find_code(detect().os)
    if code:
        print(f"  In VS Code: click Trust, click the mentat icon, and follow {path / 'TRY.md'}")
        subprocess.Popen(vscode.code_cmd(code, str(path), str(path / "TRY.md")),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif not args.no_open and banner.is_tty() and sys.stdin.isatty():  # no VS Code: try it right here
        return cmd_agent(build_parser().parse_args([CHAT, "--dir", str(path)]))
    print(f"  In a terminal: cd {path} && mentat")
    return 0


def cmd_setup(args: argparse.Namespace) -> int:
    r = Runner(dry_run=args.dry_run)
    m = detect()
    try:
        tier = get_tier(args.tier, m.vram_gb, vision=args.vision)
    except ValueError as e:
        bad(str(e))
        return 2
    if args.model:  # any Ollama model, keeping the tier's context size
        tier = Tier(tier.name, args.model, 0, 0, tier.context, "custom model")
    if m.os == "macos":
        bad("macOS isn't supported yet.")
        return 1

    print(f"mentat {__version__}")
    print(f"Machine: {describe(m)}")
    size = f"{tier.download_gb:g} GB download, " if tier.download_gb else ""
    print(f"Tier:    {tier.name} -> {tier.model} ({size}{tier.context // 1024}k context)")
    if m.vram_gb is None:
        warn("no NVIDIA GPU found: the model will run on the CPU and be slow.")
    elif tier.min_vram_gb and m.vram_gb < tier.min_vram_gb:
        warn(f"{tier.name} wants {tier.min_vram_gb:g} GB of GPU memory; you have {m.vram_gb:g} GB. "
             "It will run partly on the CPU (slower).")
    if m.os == "windows":
        print("Plan:    WSL + Linux (Ubuntu unless you pick another), VS Code + WSL extension, then the model engine and the model inside WSL")
    else:
        print(f"Plan:    {'llama.cpp' if llamacpp.on() else 'Ollama (needs sudo)'}, the model, VS Code, privacy settings")
    fresh_here = args.fresh and m.os != "windows"  # the word is typed where the removal happens, even from WSL
    if fresh_here:
        if not confirm_fresh(tier.model, args.dry_run):
            return 1
    elif not args.from_windows and not confirm("\nContinue?", args.yes or args.dry_run):
        return 1

    was_offline = False
    try:
        if m.os == "windows":
            forward = ["--tier", tier.name, "--yes"] + (["--model", args.model] if args.model else [])
            forward += (["--skip-vscode"] if args.skip_vscode else []) + (["--vision"] if args.vision else [])
            forward += (["--models-from", args.source_models] if args.source_models != "auto" else [])
            forward += (["--from-hf"] if args.from_hf else []) + (["--fresh"] if args.fresh else [])
            return windows.setup(r, args.source, forward, make_ask(args), assume_yes=args.yes)
        was_offline = fresh_reset(r, tier.model) if fresh_here else False
        rc = setup_linux(r, tier, m, args)
        if was_offline and rc == 0:
            offline.turn_on(r)  # fresh start must not leave the privacy rule off
        elif fresh_here and rc != 0:
            warn(f"setup stopped after removing {tier.model}"
                 + ("; offline mode is off, turn it back on with 'mentat offline on'" if was_offline else "")
                 + ". Run the same command again without --fresh to finish.")
        return rc
    except Exception as e:  # show a plain message instead of a traceback
        bad(f"{type(e).__name__}: {e}")
        if was_offline:
            warn("offline mode is off now, turn it back on with 'mentat offline on'")
        return 1


def wait_for_vscode_closed(r: Runner, os_name: str, args: argparse.Namespace) -> bool:
    """Wait until VS Code is closed, so settings written now are not overwritten by an open window."""
    if r.dry_run or not vscode.vscode_running(os_name):
        return True
    interactive = sys.stdin.isatty() and not getattr(args, "yes", False)
    for _ in range(5 if interactive else 0):
        input("  VS Code is open. Close every VS Code window, then press Enter: ")
        if not vscode.vscode_running(os_name):
            return True
    warn("VS Code is still open: it may overwrite these settings. Close it, then run the command again.")
    return False


# ---------- doctor ----------

def _doctor_mcp(root: Path) -> None:
    """List the MCP servers mentat would see for this folder, without starting any."""
    from . import mcp
    entries = mcp.scan(root)
    approvals = mcp._Approvals(None)
    print(f"\nMCP servers for {root}:")
    if not entries:
        print("  [info] none configured (mentat reads mentat, Kiro, KiroCrew, Claude Code and Antigravity configs)")
        return
    for e in entries:
        line = f"{e['name']} [{e['source']}]"
        if e["state"] == "ready":
            cmd = " ".join([e["command"], *e["args"]])[:90]
            approved = approvals.has(mcp.server_key(e["name"], e["command"], e["args"]))
            line += f": {cmd}" + ("" if approved else " (will ask before first start)")
            if e["online_risk"]:
                warn(line + " — may download packages or go online")
            else:
                ok(line)
        else:
            print(f"  [info] {line}: {e['state']}" + (f" ({e['error']})" if e["error"] else ""))


def _doctor_llamacpp(args: argparse.Namespace) -> int:
    server, have = engine.binary(), engine.models()
    (ok if server else bad)(f"llama.cpp: {server or 'not installed (run: mentat setup)'}")
    if why := enginebuild.missing_libraries():
        bad(why)
        return 1
    (ok if have else bad)(f"models: {', '.join(m['name'] for m in have) or 'none downloaded (run: mentat setup)'}")
    if not server or not have:
        return 1
    try:
        ok(engine.start())
        if args.speed:
            model = _panel_settings(detect().os)[0]
            model = model if model in [m["name"] for m in have] else have[0]["name"]
            res = engine.check(model)
            ok(f"{model}: {res['tok_s']} tokens/sec")
            (ok if res["tools"] else bad)("tool calling: " + ("calls tools correctly" if res["tools"] else "no valid tool call"))
            return 0 if res["tools"] else 1
    except (OSError, RuntimeError, ValueError) as e:
        bad(str(e))
        return 1
    return 0


def _doctor_ollama(args: argparse.Namespace) -> int:
    problems = 0
    ok("Ollama installed")
    if ollama.running():
        ok("Ollama running on 127.0.0.1:11434")
    else:
        bad("Ollama not answering (try: sudo systemctl restart ollama)")
        problems += 1
    exposed = ollama.exposed()
    if exposed:
        bad(f"Other machines can reach Ollama at {', '.join(exposed)}. It has no login, so they can all use it.")
        setting = f"OLLAMA_HOST=127.0.0.1:{exposed[0].rsplit(':', 1)[1]}"
        if ollama.has_systemd():
            print(f'         - run: sudo systemctl edit ollama, and add [Service] and Environment="{setting}"')
            print("         - then run: sudo systemctl restart ollama")
        else:
            print(f"         - set {setting} where Ollama is started, and restart it")
        print("         - to use mentat from another computer, connect to this one with SSH and run mentat here")
        problems += 1
    dropin = ollama.read_dropin()
    if dropin and "OLLAMA_CONTEXT_LENGTH" in dropin:
        ctx = dropin.split("OLLAMA_CONTEXT_LENGTH=")[1].split('"')[0]
        ok(f"context window set to {ctx}")
    else:
        warn("mentat's Ollama settings not found (context may be too small)")

    models = ollama.local_models()
    model = models[0] if models else None
    if model and model in models:
        ok(f"Ollama model {model} ready ({len(models)} installed)")
        if args.speed:
            res = ollama.warm_check(model)
            (ok if res["gpu_percent"] == 100 else warn)(
                f"{res['tokens_per_sec']} tokens/sec, {res['gpu_percent']}% on GPU")
            good, detail = ollama.tool_check(model)
            (ok if good else bad)(f"tool calling: {detail}")
            problems += 0 if good else 1
    elif model:
        bad(f"{model} not downloaded (run: ollama pull {model})")
        problems += 1
    else:
        bad("no Ollama models downloaded (run: mentat setup)")
        problems += 1
    return problems


def cmd_doctor(args: argparse.Namespace) -> int:
    m = detect()
    problems = 0
    print(f"Machine: {describe(m)}\n")
    if m.os == "windows":
        windows.select_distro()
        dist = windows.distros()
        (ok if windows.DISTRO in dist else bad)(f"WSL distro {windows.DISTRO}: {'found' if windows.DISTRO in dist else 'missing'}")
        code = vscode.find_code()
        (ok if code else bad)(f"VS Code: {code or 'missing'}")
        if code:
            has = vscode.REMOTE_WSL in vscode.extensions(code)
            (ok if has else bad)("WSL extension " + ("installed" if has else "missing"))
        if windows.DISTRO in dist:
            why = windows.wsl_probe()
            (bad if why else ok)("WSL internet access (github.com, model registry)" + (f": {why}" if why else ""))
        print(f"\nRun inside WSL for the rest:  wsl -d {windows.DISTRO} -- ~/.local/bin/uvx mentat doctor")
        return 0

    if not llamacpp.on() and not ollama.installed():
        bad("Ollama not installed (run: mentat setup)")
        return 1
    problems += _doctor_llamacpp(args) if llamacpp.on() else _doctor_ollama(args)

    code = vscode.find_code(m.os)
    if code:
        exts = vscode.extensions(code)
        has_mentat = vscode.MENTAT_EXT in exts
        if not has_mentat and args.fix and vscode.bundled_vsix().is_file():
            vscode.install_extension(Runner(), code, str(vscode.bundled_vsix()))
            has_mentat = vscode.MENTAT_EXT in vscode.extensions(code)
        (ok if has_mentat else bad)(
            "mentat VS Code extension " + ("installed" if has_mentat else "missing (run: mentat update --ext-only)")
        )
        problems += 0 if has_mentat else 1
    else:
        warn("VS Code command 'code' not found")

    print(f"  [info] offline mode: {'on' if offline.is_on() else 'off'}")
    _doctor_mcp(Path.cwd())
    print("\nAll good." if problems == 0 else f"\n{problems} problem(s) found.")
    return 0 if problems == 0 else 1


# ---------- update ----------

def _installed_commit() -> str | None:
    return daemons.installed_commit()


def _warn_stale_daemons(*, write_stamp: bool) -> None:
    build = daemons.current_build()
    if write_stamp:
        daemons.write_installed_stamp(build)
    stale = daemons.stale_daemons(build)
    if stale:
        warn(daemons.format_stale_warning(stale))


def _remote_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "ls-remote", "https://github.com/mentat-hq/mentat.git", "HEAD"],
            capture_output=True, text=True, timeout=8,
        ).stdout.strip()
        return out.split()[0] if out else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _models_after_update(r: Runner) -> None:
    """A release can change the default models or the engine. A failure here doesn't fail the update."""
    if ensure_defaults(r) == 0 and sys.stdin.isatty() and ollama_removal.offered():
        remove_ollama(r, offer=True)


def cmd_update(args: argparse.Namespace) -> int:
    """Update the mentat CLI from GitHub and reinstall the bundled VS Code extension."""
    import shutil
    r = Runner(dry_run=args.dry_run)
    if Path(sys.prefix).resolve().is_relative_to(devchannel.dev_dir().resolve()):
        # This is the dev channel's CLI: Update means "back to main" there, never touching prod.
        print("  dev channel: installing latest main into the 'mentat dev' profile")
        if r.dry_run:
            return 0
        try:
            st = devchannel.install("main", os_name=detect().os)
        except devchannel.Offline as e:
            bad(str(e))
            return 1
        ok(f"dev profile now runs main ({st['sha'][:7]}). Reload the window.")
        return 0
    if not args.ext_only:
        if not r.dry_run:
            cur, latest = _installed_commit(), _remote_commit()
            if cur and latest and cur == latest:
                ok("mentat is already up to date.")
                _warn_stale_daemons(write_stamp=False)
                if _engine_up():
                    _models_after_update(r)
                return 0
        if not shutil.which("uv"):
            bad("uv not found; install uv first")
            return 1
        r.run(["uv", "tool", "install", "--force", "--no-cache", "--link-mode=copy", demo.SOURCE])
        # Re-exec the newly installed mentat binary so it installs the newly bundled .vsix
        if not r.dry_run:
            mentat_bin = shutil.which("mentat") or "mentat"
            return subprocess.run([mentat_bin, "update", "--ext-only"]).returncode
    os_name = detect().os
    code = vscode.find_code(os_name)
    vsix = vscode.bundled_vsix()
    if not vsix.is_file():
        bad(f"bundled extension not found at {vsix}")
        return 1
    if not code:
        warn("VS Code not found; updated CLI only")
        if not r.dry_run:
            _warn_stale_daemons(write_stamp=True)
            if _engine_up():
                _models_after_update(r)  # terminal-only machines get the default models too
        return 0
    vscode.install_extension(r, code, str(vsix))
    settings = vscode.user_settings_path(os_name)
    if settings:
        vscode.merge_json_file(settings, vscode.PRIVACY_SETTINGS, r)
    ok("Mentat updated (CLI + VS Code extension). Reload VS Code: Ctrl+Shift+P > Developer: Reload Window.")
    if not r.dry_run:
        _warn_stale_daemons(write_stamp=True)
        if _engine_up():
            _models_after_update(r)
    return 0


# ---------- try (dev channel) ----------

def cmd_try(args: argparse.Namespace) -> int:
    """Try an open PR, or main, in the "mentat dev" VS Code profile. Prod stays as it is."""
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
                print(f"dev: {st.get('label')} {st.get('sha', '')[:7]} {st.get('title', '')}" if st else "dev: not installed")
            return 0
        log = (lambda m: None) if emit else (lambda m: print(f"  {m}"))
        st = devchannel.install(args.ref, open_dir=args.open, os_name=detect().os, log=log)
    except Exception as e:  # noqa: BLE001 - reported to the panel as one line
        detail = getattr(e, "stderr", None) or str(e)
        if emit:
            emit({"error": str(detail).strip()[-400:], **({"offline": True} if isinstance(e, devchannel.Offline) else {})})
        else:
            bad(str(detail).strip()[-400:])
        return 1
    if emit:
        emit({"current": st})
    else:
        ok(f"dev profile now runs {st['label']} ({st['sha'][:7]}). Open it: code --profile \"{devchannel.PROFILE}\"")
    return 0


# ---------- agent ----------

def _dropin_context() -> int:
    if llamacpp.on():
        return hardware.detect().context  # what engine.preset() starts the worker with
    dropin = ollama.read_dropin() or ""
    if "OLLAMA_CONTEXT_LENGTH=" in dropin:
        try:
            return int(dropin.split("OLLAMA_CONTEXT_LENGTH=")[1].split('"')[0])
        except ValueError:
            pass
    return 32768


def cmd_agent(args: argparse.Namespace) -> int:
    if getattr(args, "working_memory", False):
        os.environ["MENTAT_WORKING_MEMORY"] = "1"  # env, so workers the orchestrator spawns get it too
    if getattr(args, "code_map", False):
        os.environ["MENTAT_CODE_MAP"] = "1"
    if getattr(args, "temperature", None) is not None:  # env, so workers and the reviewer get it too
        os.environ["MENTAT_TEMPERATURE"] = str(args.temperature)
    if getattr(args, "seed", None) is not None:
        os.environ["MENTAT_SEED"] = str(args.seed)
    if getattr(args, "hardware", "auto") != "auto":
        os.environ["MENTAT_HW"] = args.hardware
    hw = hardware.detect()
    hardware.apply_env(hw, simulated=bool(os.environ.get("MENTAT_HW") or os.environ.get("MENTAT_VRAM_GB")))
    if hw.reviewer == "off" and getattr(args, "reviewer", "auto") == "auto":
        args.reviewer = "off"
    root = Path(args.dir).expanduser().resolve()
    if not root.is_dir():
        bad(f"not a folder: {root}")
        return 1
    profile = "sysops" if getattr(args, "sysops", False) else getattr(args, "profile", "coder")
    sysops = profile == "sysops"
    plan = bool(args.plan or sysops)
    model = args.model or hw.model
    chat = not args.json
    if chat and banner.is_tty() and sys.stdin.isatty():
        from . import tui
        if not tui.trust_check(root):
            return 0
        print("\033[2J\033[H", end="", flush=True)  # the chat starts on a clean screen, like `claude`
    # piped stdout carries only the answer (#375): the banner goes to stderr
    intro = banner.Intro(__version__, stream=None if sys.stdout.isatty() else sys.stderr) if chat else None
    rev = None
    try:
        if chat:
            intro.step("connecting to " + ("llama.cpp" if llamacpp.on() else "Ollama"))
        if llamacpp.on():  # starts it when needed, and refuses a stranger on its port
            try:
                engine.start()
                up = True
            except (OSError, RuntimeError) as e:
                up, why = False, str(e)
        else:
            up = ollama.running()
        installed = llm.local_models() if up and chat else []
        if up and chat:
            from . import reviewer as reviewer_mod
            rev = reviewer_mod.pick(model, installed, getattr(args, "reviewer", "auto"))
            intro.show(model, llamacpp.api() if llamacpp.on() else ollama.API, root, plan=plan, reviewer=rev)
    except BaseException:
        if intro:
            intro.done()
        raise
    if not up:
        if intro:
            intro.done()
        bad(f"{why} (to go back to Ollama: mentat engine use ollama)" if llamacpp.on() else
            f"Ollama isn't answering on {ollama.API} (try: sudo systemctl restart ollama)")
        return 1
    ctx = hardware.max_ctx(args.context or _dropin_context())
    allow = agent.split_allow(args.allow, sysops=sysops)
    for extra in agent.split_allow(getattr(args, "allow_add", None) or "", sysops=sysops):
        if extra not in allow:
            allow.append(extra)
    sfile = agent.session_path(root)
    if args.json:
        ui = agent.JsonUI(allow=allow, auto_edit=args.auto_edit)
        a = agent.Agent(root=root, model=model, ui=ui, context=ctx, plan=plan, profile=profile, session_file=sfile,
                        read_dirs=getattr(args, 'read_dir', None), incognito=getattr(args, "incognito", False),
                        attribution=getattr(args, "attribution", True),
                        auto_checks=getattr(args, "checks", True),
                        reviewer=getattr(args, "reviewer", "auto"))
        a.hardware = {**hw.to_dict(), "model": model}
        a.history_days = max(0, int(getattr(args, "history_days", 0) or 0))
        a.prune_history()
        _start_mode(a, args)
        orch = None
        if getattr(args, "orchestrator", False):
            from .orchestrator import Orchestrator
            orch = Orchestrator(root=root, model=model, ui=ui, plan_only=plan, profile=profile,
                                attribution=getattr(args, "attribution", True),
                                transcript_dir=None if getattr(args, "incognito", False) else agent.worker_log_dir(sfile),
                                auto_checks=getattr(args, "checks", True),
                                reviewer=getattr(args, "reviewer", "auto"),
                                worktrees=getattr(args, "worktrees", False))
        return agent.json_repl(a, orchestrator=orch)
    ui = WorkingUI(allow=allow, auto_edit=args.auto_edit)
    if getattr(args, "orchestrator", False):
        intro.done()
        from .orchestrator import Orchestrator
        orch = Orchestrator(root=root, model=model, ui=ui, plan_only=plan, profile=profile,
                            attribution=getattr(args, "attribution", True),
                            transcript_dir=None if getattr(args, "incognito", False) else agent.worker_log_dir(sfile),
                            auto_checks=getattr(args, "checks", True),
                            reviewer=getattr(args, "reviewer", "auto"),
                            worktrees=getattr(args, "worktrees", False))
        if args.task:
            print(orch.run(args.task))
            if args.once or not sys.stdin.isatty():
                return 0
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
        intro.step("reading project")
        a = agent.Agent(root=root, model=model, ui=ui, context=ctx, plan=plan, profile=profile, session_file=sfile,
                        read_dirs=getattr(args, 'read_dir', None), incognito=getattr(args, "incognito", False),
                        attribution=getattr(args, "attribution", True),
                        auto_checks=getattr(args, "checks", True),
                        reviewer=getattr(args, "reviewer", "auto"))
    finally:
        intro.done()
    a.reviewer_label = rev or "off"
    _start_mode(a, args)
    if getattr(args, "resume", False):
        n = a.load_session()
        if n:
            ui.info(f"resumed previous session ({n} messages)")
    return agent.repl(a, first_task=args.task, once=args.once or bool(args.task and not sys.stdin.isatty()))


def _start_mode(a, args: argparse.Namespace) -> str | None:
    """--shai-hulud / --auto-preset: the panel's mode switch from the command line. None when neither is given."""
    from . import modes as modes_mod
    folders, preset = getattr(args, "shai_hulud", None) or [], getattr(args, "auto_preset", None)
    if not folders and not preset:
        return None
    m, zones, refused, _p = modes_mod.apply_mode(a, "shai-hulud" if folders else "auto", folders, preset)
    for r in refused:
        print(f"Shai-Hulud won't take {r}", file=sys.stderr)
    if folders and not zones:
        print("No Shai-Hulud folder left: starting in edit mode", file=sys.stderr)
    return m


# ---------- offline / uninstall ----------

def cmd_offline(args: argparse.Namespace) -> int:
    if detect().os not in ("linux", "wsl"):
        bad("offline mode runs inside Linux/WSL")
        return 1
    r = Runner(dry_run=args.dry_run)
    if args.state == "status":
        print("offline mode is", "on" if offline.is_on() else "off")
        return 0
    if args.state == "on":
        offline.turn_on(r)
        print("Offline mode on: " + ("mentat downloads no models." if llamacpp.on() else "Ollama can only talk over localhost.") +
              " 'mentat offline off' to download again.")
    else:
        offline.turn_off(r)
        print("Offline mode off.")
    return 0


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
    r = Runner(dry_run=args.dry_run)
    if args.ollama:
        return remove_ollama(r, args.yes)
    if not confirm(("Remove llama.cpp, its settings" if llamacpp.on() else "Remove mentat's Ollama settings") + " and offline mode" +
                   (" and the downloaded models" if args.models else "") + "?", args.yes):
        return 1
    offline.turn_off(r)
    if llamacpp.on() or engine.DIR.exists():  # also when Ollama was chosen again since
        for m in engine.models() if args.models else []:
            print("  would remove " + m["name"] if r.dry_run else "  " + engine.remove(m["name"]))
        only = llamacpp.on() and not ollama.installed()
        if not r.dry_run:
            engine.uninstall()
        if only:
            print("Done. VS Code stays installed" + ("." if args.models else f", and so do the models in {engine.MODELS}."))
            return 0
    ollama.remove_config(r)
    if args.models:
        have = set(ollama.own_models())
        for t in TIERS.values():
            if t.model in have:
                r.run(["ollama", "rm", t.model], check=False)
    print("Done. Ollama and VS Code stay installed; remove them with your package manager if wanted.")
    return 0


def confirm_fresh(model: str, dry_run: bool) -> bool:
    """--fresh deletes the downloaded model, so it needs the word typed in a terminal. --yes does not cover it."""
    if dry_run:
        print(f"\n(dry run) Fresh start would remove the offline rule and the downloaded model {model}, then set up again.")
        return True
    print(f"\nFresh start: mentat's offline rule and the downloaded model {model} are removed, then setup runs again.")
    print(f"{llm.engine_name()}, VS Code, WSL, your projects, your Linux user and every other model stay as they are.")
    if not sys.stdin.isatty():
        print("  Not a terminal: --fresh needs you to type the word, so run it in a terminal window.")
        return False
    return input("Type 'fresh' to go ahead: ").strip().lower() == "fresh"


def fresh_reset(r: Runner, model: str) -> bool:
    """Remove the offline rule and this run's model so setup downloads it again. True if offline mode was on."""
    was_on = offline.is_on()
    if was_on:
        offline.turn_off(r)  # downloads need the network
    if llamacpp.on():
        if r.dry_run or model not in llm.local_models():
            print(f"  would remove {model}" if r.dry_run else f"  no downloaded {model} to remove")
        else:
            print("  " + engine.remove(model))
    elif ollama.installed() and (r.dry_run or model in ollama.local_models()):
        if r.run(["ollama", "rm", model], check=False).returncode == 0:
            print(f"  removed {model}")
        else:
            warn(f"could not remove {model}")
    else:
        print(f"  no downloaded {model} to remove")
    return was_on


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


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mentat",
                                description="Private local-only AI coding: llama.cpp + open model + VS Code extension.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    s = sub.add_parser("setup", help="install and configure everything")
    s.add_argument("--tier", default="auto", choices=["auto", *ORDER], help="model size (default: auto)")
    s.add_argument("--model", help="use this model instead of the tier's (e.g. qwen3:4b)")
    s.add_argument("--yes", "-y", action="store_true", help="don't ask before starting")
    s.add_argument("--dry-run", action="store_true", help="show what would run, change nothing")
    s.add_argument("--vision", action="store_true", help="use a model that can also read images")
    s.add_argument("--from-hf", action="store_true", help=argparse.SUPPRESS)
    s.add_argument("--models-from", dest="source_models", default="auto", choices=["auto", "ollama", "docker", "hf"],
                   help="where to download the model (default auto: Docker Hub, then ollama.com, then Hugging Face)")
    s.add_argument("--skip-vscode", action="store_true", help="only the engine and the model")
    s.add_argument("--keep-copilot", action="store_true", help="leave VS Code Copilot / built-in AI features enabled")
    s.add_argument("--update-vscode", action="store_true",
                   help="update VS Code without asking if it's too old for the extensions")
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
    mo.add_argument("--reviewer", help="with ensure: auto (default), off, or a reviewer model")
    mo.add_argument("--dry-run", action="store_true")
    mo.set_defaults(func=cmd_models)
    gq = sub.add_parser("gpu", help="show the GPU queue: running job, waiting jobs, loaded model, VRAM")
    gq.add_argument("--json", action="store_true", help="print JSON instead of text")
    gq.set_defaults(func=lambda a: gpuqueue.main(["--json"] if a.json else []))

    en = sub.add_parser("engine", help="llama.cpp's server and its models")
    en.add_argument("what", nargs="?", default="status", choices=["status", "start", "stop", "use", "install", "models", "get", "unload", "remove"])
    en.add_argument("name", nargs="?", help="with use: llamacpp or ollama; with get, unload or remove: a model")
    en.add_argument("--json", action="store_true", help="with models: print JSON")
    en.set_defaults(func=cmd_engine)

    lp = sub.add_parser("loops", help="show open loops: launched jobs and promises not yet collected")
    lp.add_argument("what", nargs="*", metavar="done TARGET",
                    help="`done <thread-or-PR>`: exit 0 only if its PRs are merged and its loops are closed")
    lp.add_argument("--collect", metavar="ID", help="mark a finished loop as read")
    lp.add_argument("--dismiss", metavar="ID", help="give up on a loop")
    lp.set_defaults(func=cmd_loops)

    us = sub.add_parser("use", help="download a model if needed")
    us.add_argument("model", help="model name, e.g. qwen3.5:9b (`mentat models` lists them)")
    us.add_argument("--from-hf", action="store_true", help=argparse.SUPPRESS)
    us.add_argument("--models-from", dest="source_models", default="auto", choices=["auto", "ollama", "docker", "hf"],
                    help="where to download tier models from (default auto)")
    us.add_argument("--dry-run", action="store_true")
    us.set_defaults(func=cmd_use)

    so = sub.add_parser("sources", help="show or turn on/off where models download from (docker, ollama, hf)")
    so.add_argument("action", nargs="?", choices=["on", "off"])
    so.add_argument("source", nargs="?", choices=list(sources.SOURCES))
    so.set_defaults(func=cmd_sources)

    de = sub.add_parser("demo", help="open a small project with bugs to try the agent on")
    de.add_argument("--reset", action="store_true", help="put the demo files back to the start")
    de.add_argument("--no-open", action="store_true", help="don't open VS Code")
    de.add_argument("--check", action="store_true", help="tell which of the demo's three bugs are fixed")
    de.add_argument("--test", action="store_true",
                    help="let mentat fix a fresh copy alone, then check it (exit code 0 = all fixed)")
    de.add_argument("--model", help="with --test: use this model")
    de.set_defaults(func=cmd_demo)

    d = sub.add_parser("doctor", help="check that everything works")
    d.add_argument("--speed", action="store_true", help="also load the model and measure speed")
    d.add_argument("--fix", action="store_true", help="reinstall the mentat extension if it is missing")
    d.set_defaults(func=cmd_doctor)

    up = sub.add_parser("update", help="update mentat CLI and reinstall the bundled VS Code extension")
    up.add_argument("--ext-only", action="store_true", help="only reinstall the bundled VS Code extension")
    up.add_argument("--dry-run", action="store_true")
    up.set_defaults(func=cmd_update)

    tr = sub.add_parser("try", help="try an open PR (or main) in the 'mentat dev' VS Code profile")
    tr.add_argument("ref", nargs="?", help="PR number, or main to go back to main")
    tr.add_argument("--list", action="store_true", help="list open PRs with green CI")
    tr.add_argument("--all", action="store_true", help="with --list, include PRs whose CI isn't green")
    tr.add_argument("--status", action="store_true", help="show what the dev profile runs")
    tr.add_argument("--open", metavar="DIR", nargs="?", const="",
                    help="open a 'mentat dev' window afterwards, on DIR or a demo project")
    tr.add_argument("--json", action="store_true", help="one JSON line (for the VS Code panel)")
    tr.set_defaults(func=cmd_try)

    # The chat: plain `mentat [options] [TASK]`. main() routes it here; "agent" is its old name, kept hidden
    # so extensions and scripts from before Dec 18 2026 still start.
    ag = sub.add_parser(CHAT, prog="mentat", usage="mentat [options] [TASK]", help=argparse.SUPPRESS,
                        description="Chat with the local-only coding agent in this folder (talks only to the model server on 127.0.0.1).")
    p.chat = ag
    ag.add_argument("task", nargs="?", help="optional first task to run")
    ag.add_argument("--dir", "-C", default=".", help="project folder (default: current directory)")
    ag.add_argument("--model", "-m", help="model name (default: tier default)")
    ag.add_argument("--context", type=int, help="context window in tokens (default: this computer's tier)")
    ag.add_argument("--plan", action="store_true", help="start in PLAN mode (read-only)")
    ag.add_argument("--profile", default="coder", choices=list(agent.PROFILES),
                    help="specialist profile: coder, sysops, ux, stats (default: coder)")
    ag.add_argument("--sysops", action="store_true", help="shorthand for --profile sysops (PLAN mode + read-only Linux allowlist)")
    ag.add_argument("--incognito", action="store_true", help="do not save session or history")
    ag.add_argument("--history-days", type=int, default=0, metavar="N",
                    help="auto-delete past chats older than N days (0 keeps them)")
    ag.add_argument("--allow", help="comma-separated command prefixes allowed without asking (empty to ask for all)")
    ag.add_argument("--allow-add", metavar="PREFIXES",
                    help="comma-separated command prefixes added to the default allowlist (the panel's mentat.allowCommands)")
    ag.add_argument("--read-dir", action="append", default=[], metavar="PATH",
                    help="extra folder mentat may read without asking (repeatable), e.g. a sibling ETL repo")
    ag.add_argument("--auto-edit", action="store_true", help="apply file edits without asking")
    ag.add_argument("--shai-hulud", action="append", default=[], metavar="PATH",
                    help="start in Shai-Hulud mode, free to edit and delete inside PATH (repeatable)")
    ag.add_argument("--auto-preset", choices=["default", "aggressive"],
                    help="start in auto mode with this preset")
    ag.add_argument("--no-attribution", dest="attribution", action="store_false",
                    help="don't add the mentat Co-Authored-By trailer to commits or the PR footer")
    # On by default since Dec 18 (the person's choice, to try it while stage two of the eval runs): auto picks
    # nemotron-3-nano:4b, which caught 13 of 22 planted bugs and flagged 2 of 15 good diffs. It only advises:
    # its points go to the worker for one fix-up run. Small-GPU and CPU tiers still run without a reviewer.
    ag.add_argument("--reviewer", default="auto", metavar="MODEL",
                    help="model from another family that reviews the diff once per task: auto (default), off, or a name")
    ag.add_argument("--worktrees", action="store_true",
                    help="workers change files in their own git worktree and branch, with a checkpoint per step")
    ag.add_argument("--working-memory", action="store_true",
                    help="experimental: distil old tool output into facts and rebuild the prompt instead of trimming it "
                         "(same as MENTAT_WORKING_MEMORY=1)")
    ag.add_argument("--code-map", action="store_true",
                    help="experimental: give the worker a find_symbol tool backed by a symbol index (same as MENTAT_CODE_MAP=1)")
    ag.add_argument("--no-checks", dest="checks", action="store_false",
                    help="don't run the project's checks (tests, syntax) after edits or repair failures")
    ag.add_argument("--once", action="store_true", help="exit after finishing the first task")
    ag.add_argument("--temperature", type=_sampling(float), metavar="T",
                    help="sampling temperature for every model call, e.g. 0 for repeatable scripted runs "
                         "(same as MENTAT_TEMPERATURE=T)")
    ag.add_argument("--seed", type=_sampling(int), metavar="N", help="fixed sampling seed (same as MENTAT_SEED=N)")
    ag.add_argument("--resume", action="store_true", help="resume the last saved conversation for this folder")
    ag.add_argument("--orchestrator", action="store_true",
                    help="run in orchestrator + disposable worker mode (same model, two contexts)")
    ag.add_argument("--hardware", default="auto", choices=["auto", "full", "small", "cpu"],
                    help="hardware tier: model, reviewer and limits for this machine (default: auto, from VRAM; "
                         "MENTAT_VRAM_GB=N simulates a smaller GPU)")
    ag.add_argument("--json", action="store_true", help="line-delimited JSON protocol on stdin/stdout (for the VS Code panel)")
    ag.set_defaults(func=cmd_agent)

    o = sub.add_parser("offline", help="download no models or engine; blocks an Ollama service too (on/off/status)")
    o.add_argument("state", choices=["on", "off", "status"])
    o.add_argument("--dry-run", action="store_true")
    o.set_defaults(func=cmd_offline)

    u = sub.add_parser("uninstall", help="remove mentat's settings")
    u.add_argument("--models", action="store_true", help="also delete the tier models")
    u.add_argument("--yes", "-y", action="store_true")
    u.add_argument("--dry-run", action="store_true")
    u.add_argument("--ollama", action="store_true", help="remove Ollama itself and its models from this computer; mentat stays")
    u.set_defaults(func=cmd_uninstall)
    return p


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


class _Terminated(BaseException):
    pass


def _on_sigterm(_signum, _frame):
    raise _Terminated()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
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
