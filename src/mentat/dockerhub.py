"""Get a model from Docker Hub's official `ai/` models when ollama.com is blocked.

Docker Hub stores each model as a GGUF file inside an OCI artifact. We download that file with the
registry's own checksum, then `ollama create` it with Ollama's settings for the same model
(src/mentat/modelfiles), so it behaves like the ollama.com version, tool calling included.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import urllib.error
import urllib.request
from importlib import resources
from pathlib import Path

from .system import Runner

REGISTRY = "https://registry-1.docker.io"
AUTH = "https://auth.docker.io/token?service=registry.docker.io&scope=repository:{repo}:pull"
PROBE = "https://registry-1.docker.io/v2/"
CACHE = Path.home() / ".cache" / "mentat"


def _get(url: str, token: str | None = None, accept: str | None = None, timeout: float = 30):
    headers = {"User-Agent": "mentat"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if accept:
        headers["Accept"] = accept
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout)


def reachable() -> bool:
    try:
        _get(PROBE, timeout=15)
        return True
    except urllib.error.HTTPError as e:
        return e.code == 401  # the registry answers 401 without a token: reachable
    except (urllib.error.URLError, OSError):
        return False


def token(repo: str) -> str:
    with _get(AUTH.format(repo=repo)) as resp:
        return json.loads(resp.read())["token"]


def gguf_layer(manifest: dict) -> dict:
    """The model-weights layer (a .gguf file) of a Docker model manifest."""
    for layer in manifest.get("layers", []):
        path = (layer.get("annotations") or {}).get("org.cncf.model.filepath", "")
        if "weight" in layer.get("mediaType", "") or path.endswith(".gguf"):
            return layer
    raise RuntimeError("no GGUF weights in this Docker model")


def download(repo: str, tag: str, dest: Path) -> Path:
    tok = token(repo)
    with _get(f"{REGISTRY}/v2/{repo}/manifests/{tag}", tok, "application/vnd.oci.image.manifest.v1+json") as resp:
        layer = gguf_layer(json.loads(resp.read()))
    digest, size = layer["digest"], layer["size"]
    want = digest.split(":", 1)[1]
    dest.parent.mkdir(parents=True, exist_ok=True)
    sha, done, shown = hashlib.sha256(), 0, -1
    with _get(f"{REGISTRY}/v2/{repo}/blobs/{digest}", tok, timeout=120) as resp, open(dest, "wb") as out:
        while chunk := resp.read(8 << 20):
            out.write(chunk)
            sha.update(chunk)
            done += len(chunk)
            pct = done * 100 // size
            if pct // 5 != shown:
                shown = pct // 5
                print(f"\r  {done / 1e9:5.1f} / {size / 1e9:.1f} GB ({pct}%)", end="", flush=True)
    print()
    if sha.hexdigest() != want:
        dest.unlink(missing_ok=True)
        raise RuntimeError(f"checksum mismatch for {repo}:{tag}; download again")
    return dest


def modelfile(family: str, gguf: Path) -> str:
    text = resources.files("mentat").joinpath("modelfiles", f"{family}.Modelfile").read_text()
    return f"FROM {gguf}\n{text}"


def install(r: Runner, source: str, name: str) -> None:
    """source is 'ai/<model>:<tag>@<family>'; installs it into Ollama as `name`."""
    ref, family = source.split("@")
    repo, tag = ref.split(":")
    print(f"  Downloading {repo}:{tag} from Docker Hub")
    if r.dry_run:
        r.run(["ollama", "create", name, "-f", "<Modelfile>"])
        return
    if shutil.disk_usage(Path.home()).free < 40e9:
        print("  [warn] less than 40 GB free; the download and Ollama's copy need about twice the model size")
    gguf = download(repo, tag, CACHE / f"{repo.replace('/', '_')}-{tag}.gguf")
    with tempfile.NamedTemporaryFile("w", suffix=".Modelfile", dir=CACHE, delete=False) as f:
        f.write(modelfile(family, gguf))
    try:
        r.run(["ollama", "create", name, "-f", f.name])
    finally:
        Path(f.name).unlink(missing_ok=True)
        gguf.unlink(missing_ok=True)  # Ollama keeps its own copy
