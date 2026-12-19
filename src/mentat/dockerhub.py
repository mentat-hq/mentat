"""Get a model from Docker Hub's official `ai/` models, mentat's first model source (see sources.py).

Docker Hub stores each model as GGUF files (weights, and a vision projector for models that read images) inside
an OCI artifact. We download them with the registry's own checksums, from a manifest pinned by digest in
model_sources.json, then `ollama create` them with Ollama's settings for the same model (src/mentat/modelfiles),
so it behaves like the ollama.com version, tool calling included. DOCKERHUB_USERNAME + DOCKERHUB_TOKEN (a
read-only access token), when set, lift the anonymous pull limit that shared rental IPs hit.
"""

from __future__ import annotations

import hashlib
import base64
import json
import os
import shutil
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from importlib import resources
from pathlib import Path

from .system import Runner

REGISTRY = "https://registry-1.docker.io"
AUTH = "https://auth.docker.io/token?service=registry.docker.io&scope=repository:{repo}:pull"
PROBE = "https://registry-1.docker.io/v2/"
CACHE = Path.home() / ".cache" / "mentat"


class _DropAuthOnHostChange(urllib.request.HTTPRedirectHandler):
    """Blob downloads redirect to a CDN: don't send the registry token there."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).netloc != urllib.parse.urlsplit(req.full_url).netloc:
            new.remove_header("Authorization")
        return new


_opener = urllib.request.build_opener(_DropAuthOnHostChange)


def _get(url: str, token: str | None = None, accept: str | None = None, timeout: float = 30):
    headers = {"User-Agent": "mentat"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if accept:
        headers["Accept"] = accept
    return _opener.open(urllib.request.Request(url, headers=headers), timeout=timeout)


def reachable() -> bool:
    try:
        _get(PROBE, timeout=15)
        return True
    except urllib.error.HTTPError as e:
        return e.code == 401  # the registry answers 401 without a token: reachable
    except (urllib.error.URLError, OSError):
        return False


def token(repo: str) -> str:
    headers = {"User-Agent": "mentat"}
    user, secret = os.environ.get("DOCKERHUB_USERNAME", ""), os.environ.get("DOCKERHUB_TOKEN", "")
    if user and secret:
        headers["Authorization"] = "Basic " + base64.b64encode(f"{user}:{secret}".encode()).decode()
    req = urllib.request.Request(AUTH.format(repo=repo), headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())["token"]


def parse_ref(ref: str) -> tuple[str, str, str]:
    """'ai/x:tag@sha256:...' -> (repo, tag, digest); the digest is optional."""
    ref, _, digest = ref.partition("@")
    repo, _, tag = ref.partition(":")
    return repo, tag or "latest", digest


MANIFEST = "application/vnd.oci.image.manifest.v1+json"


def manifest(repo: str, ref: str, tok: str) -> tuple[dict, str]:
    """The manifest at a tag or digest, and the sha256 of its exact bytes (its digest)."""
    with _get(f"{REGISTRY}/v2/{repo}/manifests/{ref}", tok, MANIFEST) as resp:
        raw = resp.read()
    return json.loads(raw), "sha256:" + hashlib.sha256(raw).hexdigest()


def gguf_layers(manifest: dict) -> list[dict]:
    """The GGUF layers of a Docker model manifest: the weights first, then a vision projector (mmproj) if any."""
    layers = []
    for layer in manifest.get("layers", []):
        path = (layer.get("annotations") or {}).get("org.cncf.model.filepath", "")
        if "weight" in layer.get("mediaType", "") or path.endswith(".gguf"):
            layers.append(layer)
    if not layers:
        raise RuntimeError("no GGUF weights in this Docker model")
    return sorted(layers, key=lambda l: "mmproj" in (l.get("annotations") or {}).get("org.cncf.model.filepath", ""))


def gguf_layer(manifest: dict) -> dict:
    """The model-weights layer (a .gguf file) of a Docker model manifest."""
    return gguf_layers(manifest)[0]


def download_layer(repo: str, layer: dict, tok: str, dest: Path) -> Path:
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
        raise RuntimeError(f"checksum mismatch for {repo} layer {digest[:19]}; download again")
    return dest


def modelfile_text(family: str) -> str:
    return resources.files("mentat").joinpath("modelfiles", f"{family}.Modelfile").read_text()


def modelfile(family: str, *ggufs: Path) -> str:
    """FROM lines (weights, then projector) plus Ollama's settings for the model family. The files sit beside
    the Modelfile (create() writes it in CACHE), so FROM names are bare: no path with spaces to quote."""
    text = modelfile_text(family) if family else ""
    return "".join(f"FROM ./{Path(g).name}\n" for g in ggufs) + text


def create(r: Runner, name: str, text: str) -> None:
    """`ollama create` from a Modelfile written in CACHE, beside any GGUF files it names."""
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".Modelfile", dir=CACHE, delete=False) as f:
        f.write(text)
    try:
        r.run(["ollama", "create", name, "-f", f.name])
    finally:
        Path(f.name).unlink(missing_ok=True)


def install(r: Runner, ref: str, family: str, name: str) -> bool:
    """ref is 'ai/<model>:<tag>[@sha256:...]'; installs it into Ollama as `name` with the family's Modelfile.
    With a pin, the manifest is fetched by that digest and its bytes are hashed to match, so a re-pushed tag
    can't change the model. Returns True if it came with a vision projector."""
    repo, tag, pinned = parse_ref(ref)
    print(f"  Downloading {repo}:{tag} from Docker Hub")
    if r.dry_run:
        r.run(["ollama", "create", name, "-f", "<Modelfile>"])
        return False
    tok = token(repo)
    man, digest = manifest(repo, pinned or tag, tok)
    if pinned and digest != pinned:
        raise RuntimeError(f"{repo}:{tag} manifest digest {digest[:19]} is not the pinned {pinned[:19]}")
    layers = gguf_layers(man)
    need = sum(l["size"] for l in layers)
    if shutil.disk_usage(Path.home()).free < 2.2 * need:
        print(f"  [warn] less than {2.2 * need / 1e9:.0f} GB free; the download and Ollama's copy need about twice the model size")
    files = []
    try:
        for i, layer in enumerate(layers):
            files.append(download_layer(repo, layer, tok, CACHE / f"{repo.replace('/', '_')}-{tag}-{i}.gguf"))
        create(r, name, modelfile(family, *files))
    finally:
        for f in files:
            f.unlink(missing_ok=True)  # Ollama keeps its own copy
    return len(layers) > 1
