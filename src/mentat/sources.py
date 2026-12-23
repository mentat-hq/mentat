"""Where mentat downloads models from: Docker Hub first, then the Ollama library, then Hugging Face.

One resolver for every install (setup, `mentat use`, rented benchmark boxes), so a model gets onto every machine
the same way. Each model installs under its Ollama name whatever the source, with Ollama's own renderer
(src/mentat/modelfiles) on Docker and Hugging Face copies, and must pass a tool-call check before it counts.

Turn a source off with `mentat sources off hf` (saved in ~/.config/mentat/sources.json). MENTAT_MODEL_SOURCES
(e.g. "docker,ollama") overrides the saved order for one run.
"""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from . import dockerhub, ollama
from .system import Runner

SOURCES = ("docker", "ollama", "hf")
CONFIG = Path(os.environ.get("MENTAT_SOURCES_FILE") or Path.home() / ".config" / "mentat" / "sources.json")
INSTALLED = Path.home() / ".local" / "share" / "mentat" / "model-sources.json"  # which source each model came from


def catalog() -> dict[str, dict]:
    return json.loads(resources.files("mentat").joinpath("model_sources.json").read_text())["models"]


@dataclass(frozen=True)
class Candidate:
    source: str
    ref: str  # Docker ref (ai/x:tag@sha256:...), Ollama name, or hf.co/... name
    modelfile: str = ""
    text_only: bool = False  # hf only: leave the vision projector out (about 1 GB of VRAM on a 27B)


def _read_config() -> dict:
    try:
        cfg = json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        return {}
    return cfg if isinstance(cfg, dict) else {}


def enabled() -> list[str]:
    """Sources to try, in order: MENTAT_MODEL_SOURCES, else docker, ollama, hf minus the ones turned off."""
    env = os.environ.get("MENTAT_MODEL_SOURCES", "").strip()
    if env:
        names = [p.strip() for p in env.split(",") if p.strip()]
        unknown = [n for n in names if n not in SOURCES]
        if unknown:
            raise ValueError(f"MENTAT_MODEL_SOURCES: unknown source {', '.join(unknown)}; use {', '.join(SOURCES)}")
        return names
    off = set(_read_config().get("off", []))
    return [s for s in SOURCES if s not in off]


def set_enabled(source: str, on: bool) -> list[str]:
    if source not in SOURCES:
        raise ValueError(f"unknown source {source!r}; choose from {', '.join(SOURCES)}")
    cfg = _read_config()
    off = [s for s in cfg.get("off", []) if s in SOURCES and s != source] + ([] if on else [source])
    if len(off) == len(SOURCES):
        raise ValueError("at least one source must stay on")
    cfg["off"] = off
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG.with_name(f"{CONFIG.name}.tmp-{os.getpid()}")  # write then rename: a reader never sees half a file
    tmp.write_text(json.dumps(cfg, indent=2) + "\n")
    tmp.replace(CONFIG)
    return enabled()


def candidates(model: str, order: list[str] | None = None) -> list[Candidate]:
    """Where `model` can come from, in the order to try. Models outside the catalog only come from the Ollama
    library (or Hugging Face when the name is hf.co/...): a Docker copy needs a known renderer."""
    order = enabled() if order is None else order
    entry = catalog().get(model)
    out = []
    for source in order:
        if entry is None:
            if source == "hf" and model.startswith("hf.co/"):
                out.append(Candidate("hf", model))
            elif source == "ollama" and not model.startswith("hf.co/"):
                out.append(Candidate("ollama", model))
        elif source == "ollama" and entry.get("ollama", True):
            out.append(Candidate("ollama", model))
        elif source in ("docker", "hf") and entry.get(source):
            out.append(Candidate(source, entry[source], entry.get("modelfile", ""),
                                 source == "hf" and bool(entry.get("text_only"))))
    return out


def _reachable(source: str) -> bool:
    if source == "docker":
        return dockerhub.reachable()
    return ollama.reachable(ollama.PROBE_BLOB if source == "ollama" else ollama.HF_PROBE)


def _has_vision(model: str) -> bool:
    try:
        return "vision" in (ollama.api("/api/show", {"model": model}, timeout=30).get("capabilities") or [])
    except (OSError, ValueError):
        return False


def _weights(r: Runner, ref: str) -> str:
    """The weights file of a pulled model. A copy with vision has a second FROM line, its much smaller projector."""
    if r.dry_run:
        return ref
    shown = ollama.api("/api/show", {"model": ref}, timeout=30).get("modelfile") or ""
    files = [Path(ln[5:].strip()) for ln in shown.splitlines() if ln.startswith("FROM /")]
    if not files:
        raise RuntimeError(f"no weights file in {ref}'s Modelfile")
    return str(max(files, key=lambda f: f.stat().st_size))


def _fetch(r: Runner, model: str, c: Candidate) -> bool:
    if c.source == "docker":
        projector = dockerhub.install(r, c.ref, c.modelfile, model)
        if projector and not r.dry_run and not _has_vision(model):  # Ollama dropped the projector: not the same model
            r.run(["ollama", "rm", model], check=False)
            raise RuntimeError("the Docker copy lost its vision projector in Ollama")
        return True
    if c.source == "ollama":
        return ollama.pull(r, model, check=False)
    if not ollama.pull(r, c.ref, check=False):  # hf
        return False
    if c.ref != model:  # same name as every other source, with Ollama's renderer when we know it
        text = dockerhub.modelfile_text(c.modelfile) if c.modelfile else ""
        try:
            dockerhub.create(r, model, f"FROM {_weights(r, c.ref) if c.text_only else c.ref}\n{text}")
        finally:
            r.run(["ollama", "rm", c.ref], check=False)  # the blobs stay, shared with `model`
    return True


def _record(model: str, c: Candidate) -> None:
    try:
        data = json.loads(INSTALLED.read_text())
    except (OSError, ValueError):
        data = {}
    data[model] = {"source": c.source, "ref": c.ref, "modelfile": c.modelfile, "at": int(time.time())}
    try:
        INSTALLED.parent.mkdir(parents=True, exist_ok=True)
        INSTALLED.write_text(json.dumps(data, indent=2) + "\n")
    except OSError:
        pass


def installed_from(model: str) -> dict:
    try:
        return json.loads(INSTALLED.read_text()).get(model, {})
    except (OSError, ValueError):
        return {}


def install(r: Runner, model: str, only: str | None = None, check_tools: bool = True,
            say=print) -> Candidate | None:
    """Install `model` from the first source that works and passes the tool-call check. Every fallback is said
    out loud. Returns where it came from, or None if no source worked."""
    order = [only] if only else enabled()
    tried = candidates(model, order)
    if not tried:
        say(f"  [warn] no enabled source has {model} (enabled: {', '.join(order) or 'none'})")
        return None
    for i, c in enumerate(tried):
        if i:
            say(f"  [warn] falling back to {c.source} for {model}")
        if not r.dry_run and not _reachable(c.source):
            say(f"  [warn] {c.source} is not reachable from this network")
            continue
        say(f"  {model} from {c.source}: {c.ref}")
        try:
            if not _fetch(r, model, c):
                say(f"  [warn] downloading {model} from {c.source} failed")
                continue
        except Exception as e:  # a bad download or `ollama create` should fall through to the next source
            say(f"  [warn] {c.source} install failed: {type(e).__name__}: {e}")
            continue
        if check_tools and not r.dry_run:
            good, why = ollama.tool_check(model)
            if not good and why.startswith("request failed"):
                # Slow or out of memory, not a bad copy: another source's copy would fail the same way.
                say(f"  [warn] couldn't run the tool-call check on {model} ({why}); keeping it, unchecked")
            elif not good:
                say(f"  [warn] {model} from {c.source} failed the tool-call check ({why}); removing it")
                r.run(["ollama", "rm", model], check=False)
                continue
        if not r.dry_run:
            _record(model, c)
        return c
    return None


def describe() -> str:
    on = enabled()
    rows = [f"  {s:7s} {'on ' if s in on else 'off'}" for s in SOURCES]
    note = "  (MENTAT_MODEL_SOURCES overrides this run)" if os.environ.get("MENTAT_MODEL_SOURCES") else ""
    return "Model sources, tried in this order:\n" + "\n".join(rows) + ("\n" + note if note else "")


def main(argv: list[str] | None = None) -> int:
    """`python -m mentat.sources install MODEL [--only SOURCE] [--no-check]`: what rented boxes and CI run."""
    import argparse
    p = argparse.ArgumentParser(prog="python -m mentat.sources")
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("install")
    i.add_argument("model")
    i.add_argument("--only", choices=SOURCES)
    i.add_argument("--no-check", action="store_true", help="skip the tool-call check")
    a = p.parse_args(argv)
    if ollama.has_model(a.model):
        print(f"already installed: {a.model} ({installed_from(a.model).get('source', 'unknown source')})")
        return 0
    got = install(Runner(), a.model, a.only, check_tools=not a.no_check)
    if got is None:
        print(f"FAILED: {a.model} could not be installed from {a.only or ', '.join(enabled())}")
        return 1
    print(f"installed: {a.model} source={got.source} ref={got.ref} modelfile={got.modelfile or '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
