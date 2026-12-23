"""Which engine a bench run used, written into summary.json so scores from different engines never mix.

mentat moves from Ollama to llama.cpp's server (docs/plans/llama-server.md). A score on one engine starts its own
series: the same model can differ in renderer, sampler defaults and quantization, so a llama.cpp run is never compared
with an Ollama one, and `run.py --summary` refuses to merge them.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

ENGINES = ("ollama", "llamacpp")


def default(harness: Path) -> str:
    """MENTAT_ENGINE when set, else llama.cpp, mentat's default engine since PR 754. `harness` is kept for callers."""
    name = os.environ.get("MENTAT_ENGINE", "").strip().lower()
    return name if name in ENGINES else "llamacpp"


def of(meta: dict) -> str:
    """A summary's engine; summaries from before this file are all Ollama."""
    e = meta.get("engine")
    return (e.get("name") if isinstance(e, dict) else e) or "ollama"


def sha256(path: Path) -> str:
    """A GGUF's checksum, kept beside it (`<file>.sha256`) so a 7 GB file is read once, not once per run."""
    side = path.with_name(path.name + ".sha256")
    st = path.stat()
    stamp = f"{st.st_size} {int(st.st_mtime)}"
    try:
        digest, seen = side.read_text().split(None, 1)
        if seen.strip() == stamp:
            return digest
    except (OSError, ValueError):
        pass
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    try:
        side.write_text(f"{h.hexdigest()} {stamp}\n")
    except OSError:
        pass
    return h.hexdigest()


def _out(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def facts(name: str, model: str, harness: Path) -> dict:
    """What pins the run: llama.cpp's build and the model's files with checksums, or Ollama's version and digest.
    Raises SystemExit with what to do when llama.cpp can't run the model here."""
    out: dict = {"name": name}
    if name == "ollama":
        llm = harness / "src" / "mentat" / "llm.py"
        if llm.exists() and "def behind_gate" not in llm.read_text():
            raise SystemExit("this mentat has no Ollama engine any more: use --engine llamacpp, or an older --harness")
        ver = _out(["ollama", "-v"]).strip().splitlines()
        row = [ln for ln in _out(["ollama", "list"]).splitlines() if ln.split()[:1] == [model]]
        out.update(version=ver[-1] if ver else "", digest=row[0].split()[1] if row else "")
        return out
    sys.path.insert(0, str(harness / "src"))
    try:
        from mentat import engine
    except ImportError:
        raise SystemExit(f"harness {harness} has no llama.cpp engine (src/mentat/engine.py): use --engine ollama")
    server = engine.binary()
    if not server:
        raise SystemExit("no llama-server found: set MENTAT_LLAMA_SERVER or install mentat's pinned build")
    files = engine.files(model) if model else {}
    if model and not files:
        raise SystemExit(f"no GGUF files for {model} in {engine.MODELS}: fetch the model first")
    ver = subprocess.run([server, "--version"], check=False, capture_output=True, text=True)
    version = next((ln for ln in (ver.stdout + ver.stderr).splitlines() if "version" in ln.lower()), "")
    out.update(server=os.path.realpath(server), version=version.strip(),
               files={kind: {"name": p.name, "bytes": p.stat().st_size, "sha256": sha256(p)} for kind, p in files.items()})
    return out


def check_one_series(metas: list[dict], names: list[str]) -> None:
    """--summary merges folders per task: only ever within one engine."""
    seen = {of(m) for m in metas}
    if len(seen) > 1:
        rows = ", ".join(f"{n}: {of(m)}" for n, m in zip(names, metas))
        raise SystemExit(f"these runs used different engines ({rows}); scores from different engines are separate series")
