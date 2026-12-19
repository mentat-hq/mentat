#!/usr/bin/env python3
"""Which of mentat's models are available where: Docker Hub, the Ollama library, Hugging Face.

    python3 scripts/model_sources.py              # markdown matrix for src/mentat/model_sources.json
    python3 scripts/model_sources.py --json out.json --strict   # exit 1 if a model is missing from Docker Hub
                                                                # or its pinned digest no longer matches

Reads only public registry metadata (manifests and file lists), downloads no weights. Run weekly and on catalog
changes by .github/workflows/model-sources.yml; the install smoke test there checks the models really work.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "src" / "mentat" / "model_sources.json"
UA = {"User-Agent": "mentat-model-sources"}
OCI = "application/vnd.oci.image.manifest.v1+json"
OLLAMA_MANIFEST = "application/vnd.docker.distribution.manifest.v2+json"


def _get(url: str, headers: dict | None = None, timeout: float = 30):
    return urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **(headers or {})}), timeout=timeout)


def _json(url: str, headers: dict | None = None):
    with _get(url, headers) as r:
        return json.loads(r.read()), r.headers


def docker(ref: str) -> dict:
    ref, _, pinned = ref.partition("@")
    repo, _, tag = ref.partition(":")
    try:
        tok, _ = _json(f"https://auth.docker.io/token?service=registry.docker.io&scope=repository:{repo}:pull")
        man, headers = _json(f"https://registry-1.docker.io/v2/{repo}/manifests/{tag}",
                             {"Authorization": f"Bearer {tok['token']}", "Accept": OCI})
    except urllib.error.HTTPError as e:
        return {"ok": False, "why": f"HTTP {e.code}"}
    except (urllib.error.URLError, OSError) as e:
        return {"ok": False, "why": str(e)}
    digest = headers.get("Docker-Content-Digest", "")
    layers = man.get("layers", [])
    files = [(l.get("annotations") or {}).get("org.cncf.model.filepath", "") for l in layers]
    out = {"ok": True, "tag": f"{repo}:{tag}", "gb": round(sum(l["size"] for l in layers) / 1e9, 2), "digest": digest,
           "vision": any("mmproj" in f for f in files),
           "license": any("license" in l.get("mediaType", "") or f.startswith("LICENSE") for l, f in zip(layers, files))}
    if pinned and digest != pinned:
        out["drift"] = f"tag now {digest[:19]}, pinned {pinned[:19]}"
    return out


def ollama(name: str) -> dict:
    repo, _, tag = name.partition(":")
    repo = repo if "/" in repo else f"library/{repo}"
    try:
        man, _ = _json(f"https://registry.ollama.ai/v2/{repo}/manifests/{tag or 'latest'}", {"Accept": OLLAMA_MANIFEST})
        cfg, _ = _json(f"https://registry.ollama.ai/v2/{repo}/blobs/{man['config']['digest']}")
    except urllib.error.HTTPError as e:
        return {"ok": False, "why": f"HTTP {e.code}"}
    except (urllib.error.URLError, OSError, KeyError, ValueError) as e:
        return {"ok": False, "why": str(e)}
    layers = man.get("layers", [])
    return {"ok": True, "tag": name, "gb": round(sum(l["size"] for l in layers) / 1e9, 2),
            "renderer": cfg.get("renderer", ""), "quant": cfg.get("file_type", ""),
            "vision": any(l.get("mediaType", "").endswith("projector") for l in layers)}


def hf(ref: str) -> dict:
    """hf.co/<org>/<repo>:<quant> -> the matching .gguf file and its size."""
    path, _, quant = ref.removeprefix("hf.co/").partition(":")
    try:
        files, _ = _json(f"https://huggingface.co/api/models/{path}/tree/main?recursive=1")
    except urllib.error.HTTPError as e:
        return {"ok": False, "why": f"HTTP {e.code}"}
    except (urllib.error.URLError, OSError, ValueError) as e:
        return {"ok": False, "why": str(e)}
    ggufs = [f for f in files if f.get("path", "").endswith(".gguf")]
    hit = [f for f in ggufs if quant.lower() in f["path"].lower() and "mmproj" not in f["path"].lower()]
    if not hit:
        return {"ok": False, "why": f"no {quant} .gguf"}
    f = hit[0]
    return {"ok": True, "tag": f"{path}/{f['path']}", "gb": round(f.get("size", 0) / 1e9, 2),
            "sha256": (f.get("lfs") or {}).get("oid", ""), "vision": any("mmproj" in g["path"].lower() for g in ggufs)}


def check(catalog: dict) -> dict:
    rows = {}
    for name, e in catalog.items():
        rows[name] = {
            "uses": e.get("uses", ""),
            "docker": docker(e["docker"]) if e.get("docker") else
            {"ok": False, "why": "re-host pending" if e.get("docker_pending") else "none listed",
             "pending": bool(e.get("docker_pending"))},
            "ollama": ollama(name) if e.get("ollama", True) else {"ok": False, "why": "not in library"},
            "hf": hf(e["hf"]) if e.get("hf") else {"ok": False, "why": "none listed"},
        }
    return rows


def _cell(c: dict) -> str:
    if not c["ok"]:
        return f"no ({c['why']})"
    extra = [x for x in (c.get("renderer") and f"renderer {c['renderer']}", c.get("vision") and "vision",
                         c.get("drift") and f"DRIFT: {c['drift']}") if x]
    return f"yes `{c['tag']}` {c['gb']} GB" + (f" ({', '.join(extra)})" if extra else "")


def problems(rows: dict) -> list[str]:
    """What fails --strict: a model missing from Docker Hub (unless its re-host is pending) or a moved tag."""
    out = []
    for name, r in rows.items():
        if not r["docker"]["ok"] and not r["docker"].get("pending"):
            out.append(f"{name}: missing from Docker Hub ({r['docker']['why']})")
        elif r["docker"].get("drift"):
            out.append(f"{name}: Docker tag moved ({r['docker']['drift']}); re-test, then update the pin")
    return out


def markdown(rows: dict) -> str:
    lines = ["| Model | Used for | Docker Hub | Ollama library | Hugging Face |", "|---|---|---|---|---|"]
    for name, r in rows.items():
        lines.append(f"| `{name}` | {r['uses']} | {_cell(r['docker'])} | {_cell(r['ollama'])} | {_cell(r['hf'])} |")
    bad = problems(rows)
    pending = [n for n, r in rows.items() if r["docker"].get("pending")]
    lines += ["", "**Needs attention:**" if bad else "Every listed Docker Hub copy is there at its pinned digest."]
    lines += [f"- {p}" for p in bad]
    lines += [f"- {n}: not on Docker Hub yet, re-host pending (scripts/publish_docker_model.py)" for n in pending]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--catalog", type=Path, default=CATALOG)
    p.add_argument("--json", type=Path, help="also write the full results here")
    p.add_argument("--strict", action="store_true", help="exit 1 if a model is missing from Docker Hub or drifted")
    a = p.parse_args(argv)
    rows = check(json.loads(a.catalog.read_text())["models"])
    print(markdown(rows))
    if a.json:
        a.json.write_text(json.dumps(rows, indent=2) + "\n")
    return 1 if a.strict and problems(rows) else 0


if __name__ == "__main__":
    sys.exit(main())
