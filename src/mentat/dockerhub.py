"""Download models from Docker Hub, the only place mentat gets them from (engine.get).

Docker Hub stores each model as GGUF files (weights, and a vision projector for models that read images) inside
an OCI artifact. They are downloaded with the registry's own checksums, from a manifest pinned by digest in
model_sources.json. DOCKERHUB_USERNAME + DOCKERHUB_TOKEN (a read-only access token), when set, lift the anonymous
pull limit that shared rental IPs hit.
"""

from __future__ import annotations

import hashlib
import base64
import contextlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from importlib import resources
from pathlib import Path

from . import trust

LATER = "Try again later. If it stays, report it: https://github.com/mentat-hq/mentat/issues"
REGISTRY = "https://registry-1.docker.io"
AUTH = "https://auth.docker.io/token?service=registry.docker.io&scope=repository:{repo}:pull"


class _DropAuthOnHostChange(urllib.request.HTTPRedirectHandler):
    """Blob downloads redirect to a CDN: don't send the registry token there, nor the account's to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).netloc != urllib.parse.urlsplit(req.full_url).netloc:
            new.remove_header("Authorization")
        return new


_opener = urllib.request.build_opener(_DropAuthOnHostChange, urllib.request.HTTPSHandler(context=trust.web()))


@contextlib.contextmanager
def _says_busy():
    """Docker Hub's limit in plain words. The error stays what it was."""
    try:
        yield
    except urllib.error.HTTPError as e:
        if e.code == 429:
            signed_in = os.environ.get("DOCKERHUB_USERNAME") and os.environ.get("DOCKERHUB_TOKEN")
            e.msg = "Docker Hub limits how much can be downloaded, and that limit is reached. Try again later" + (
                "" if signed_in else ", or set DOCKERHUB_USERNAME and DOCKERHUB_TOKEN to use a Docker account's own limit")
        raise


def _get(url: str, token: str | None = None, accept: str | None = None, timeout: float = 30):
    headers = {"User-Agent": "mentat"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if accept:
        headers["Accept"] = accept
    with _says_busy():
        return _opener.open(urllib.request.Request(url, headers=headers), timeout=timeout)


def token(repo: str) -> str:
    headers = {"User-Agent": "mentat"}
    user, secret = os.environ.get("DOCKERHUB_USERNAME", ""), os.environ.get("DOCKERHUB_TOKEN", "")
    if user and secret:
        headers["Authorization"] = "Basic " + base64.b64encode(f"{user}:{secret}".encode()).decode()
    req = urllib.request.Request(AUTH.format(repo=repo), headers=headers)
    with _says_busy(), _opener.open(req, timeout=30) as resp:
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
        raise RuntimeError(f"Docker Hub's package has no model file (GGUF) in it. {LATER}")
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
        raise RuntimeError(f"the download of {repo} doesn't match its checksum ({digest[:19]}), so mentat deleted it. Download it again. "
                           "If that happens again, report it: https://github.com/mentat-hq/mentat/issues")
    return dest


def modelfile_text(family: str) -> str:
    return resources.files("mentat").joinpath("modelfiles", f"{family}.Modelfile").read_text()
