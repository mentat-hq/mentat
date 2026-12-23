#!/usr/bin/env python3
"""Put a Hugging Face GGUF on Docker Hub as a Docker model, for models Docker's own ai/ namespace lacks.

    python3 scripts/publish_docker_model.py \\
        --hf hf.co/bartowski/nvidia_NVIDIA-Nemotron-Nano-9B-v2-GGUF:Q4_K_M --revision <commit> \\
        --to <account>/nemotron-nano-9b-v2:9b-q4_K_M-20261219 \\
        --license LICENSE.txt --notice "Licensed by NVIDIA Corporation under the NVIDIA Open Model License" \\
        --readme README.md --expect-sha256 <sha of the GGUF that passed the smoke test> \\
        [--vision mmproj-F16.gguf --expect-vision-sha256 <its sha>] [--dry-run]

Same layout as Docker's ai/ models (CNCF ModelPack: config, weight layer with org.cncf.model.filepath), plus the
licence, Notice and README as doc layers so they travel with the weights. Pushes with the Docker Hub login in
~/.docker/config.json (`docker login`). Prints the manifest digest to pin in src/mentat/model_sources.json.
Only run it with the person's yes: it publishes. Never push a `latest` tag.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

CACHE = Path.home() / ".cache" / "mentat" / "publish"
REGISTRY = "https://registry-1.docker.io"
UA = {"User-Agent": "mentat-publish"}
CHUNK = 64 << 20


def _req(url: str, method: str = "GET", headers: dict | None = None, data=None, timeout: float = 600):
    return urllib.request.urlopen(urllib.request.Request(url, data=data, method=method,
                                                         headers={**UA, **(headers or {})}), timeout=timeout)


def hf_file(ref: str, revision: str, vision: str = "") -> tuple[str, str, int, str]:
    """(repo, file path, size, sha256) of the quant's .gguf at a pinned revision, or of the vision file named `vision`."""
    repo, _, quant = ref.removeprefix("hf.co/").partition(":")
    with _req(f"https://huggingface.co/api/models/{repo}/tree/{revision}?recursive=1") as r:
        files = json.loads(r.read())
    hit = [f for f in files if f["path"] == vision] if vision else [
        f for f in files if f["path"].endswith(".gguf") and quant.lower() in f["path"].lower()
        and "mmproj" not in f["path"].lower()]
    if len(hit) != 1:
        raise SystemExit(f"expected one {vision or quant + ' .gguf'} in {repo}@{revision}, found {[f['path'] for f in hit]}")
    f = hit[0]
    return repo, f["path"], f["size"], f["lfs"]["oid"]


def download(repo: str, path: str, revision: str, sha: str, size: int) -> Path:
    dest = CACHE / f"{sha}.gguf"
    if dest.exists() and dest.stat().st_size == size:
        return dest
    CACHE.mkdir(parents=True, exist_ok=True)
    h, done = hashlib.sha256(), 0
    with _req(f"https://huggingface.co/{repo}/resolve/{revision}/{path}", timeout=120) as r, open(dest, "wb") as out:
        while chunk := r.read(8 << 20):
            out.write(chunk)
            h.update(chunk)
            done += len(chunk)
            print(f"\r  {done / 1e9:5.2f} / {size / 1e9:.2f} GB", end="", flush=True)
    print()
    if h.hexdigest() != sha:
        dest.unlink()
        raise SystemExit("downloaded GGUF does not match Hugging Face's sha256")
    return dest


def login() -> tuple[str, str]:
    if os.environ.get("DOCKERHUB_USERNAME") and os.environ.get("DOCKERHUB_TOKEN"):
        return os.environ["DOCKERHUB_USERNAME"], os.environ["DOCKERHUB_TOKEN"]
    auths = json.loads((Path.home() / ".docker" / "config.json").read_text()).get("auths", {})
    entry = auths.get("https://index.docker.io/v1/", {}).get("auth")
    if not entry:
        raise SystemExit("not logged in to Docker Hub: run `docker login` (or set DOCKERHUB_USERNAME/DOCKERHUB_TOKEN)")
    user, _, secret = base64.b64decode(entry).decode().partition(":")
    return user, secret


def token(repo: str, user: str, secret: str) -> str:
    basic = base64.b64encode(f"{user}:{secret}".encode()).decode()
    url = f"https://auth.docker.io/token?service=registry.docker.io&scope=repository:{repo}:pull,push"
    with _req(url, headers={"Authorization": f"Basic {basic}"}) as r:
        return json.loads(r.read())["token"]


def push_blob(repo: str, tok, data: bytes | Path, digest: str, size: int) -> None:
    """tok() gives a fresh registry token: Docker Hub's last 5 minutes and a big upload takes longer."""
    auth = {"Authorization": f"Bearer {tok()}"}
    try:
        _req(f"{REGISTRY}/v2/{repo}/blobs/{digest}", "HEAD", auth)
        print(f"  have {digest[:19]}")
        return
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    with _req(f"{REGISTRY}/v2/{repo}/blobs/uploads/", "POST", auth, b"") as r:
        loc = r.headers["Location"]
    if isinstance(data, bytes):
        sep = "&" if "?" in loc else "?"
        _req(f"{loc}{sep}digest={digest}", "PUT", {**auth, "Content-Type": "application/octet-stream"}, data)
        return
    sent = 0
    with open(data, "rb") as f:
        while chunk := f.read(CHUNK):
            auth = {"Authorization": f"Bearer {tok()}"}
            with _req(loc, "PATCH", {**auth, "Content-Type": "application/octet-stream",
                                     "Content-Range": f"{sent}-{sent + len(chunk) - 1}"}, chunk) as r:
                loc = r.headers["Location"]
            sent += len(chunk)
            print(f"\r  uploaded {sent / 1e9:5.2f} / {size / 1e9:.2f} GB", end="", flush=True)
    print()
    sep = "&" if "?" in loc else "?"
    _req(f"{loc}{sep}digest={digest}", "PUT", auth, b"")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--hf", required=True)
    p.add_argument("--revision", required=True, help="Hugging Face commit to pin")
    p.add_argument("--to", required=True, help="<account>/<repo>:<tag>, a dated quant tag, never latest")
    p.add_argument("--license", type=Path, required=True)
    p.add_argument("--notice", default="", help="text of the NOTICE file the licence requires, if any")
    p.add_argument("--readme", type=Path, required=True)
    p.add_argument("--expect-sha256", required=True, help="sha256 of the GGUF that passed the smoke test")
    p.add_argument("--vision", default="", help="the model's vision file in the same repo (mmproj-*.gguf), if it sees pictures")
    p.add_argument("--expect-vision-sha256", default="", help="sha256 of the vision file that passed the smoke test")
    p.add_argument("--dry-run", action="store_true", help="download and build, push nothing")
    a = p.parse_args(argv)
    repo_to, _, tag = a.to.partition(":")
    if not tag or tag == "latest":
        raise SystemExit("give a dated tag, never latest")
    if not re.fullmatch(r"[0-9a-f]{40}", a.revision):
        raise SystemExit("--revision must be a full 40-character Hugging Face commit, not a branch")
    if a.vision and not Path(a.vision).name.startswith("mmproj"):
        raise SystemExit("--vision must be an mmproj-*.gguf: mentat knows a vision file by that name")
    weights = []  # the model first, then its vision file
    for vision, expect in [("", a.expect_sha256)] + ([(a.vision, a.expect_vision_sha256)] if a.vision else []):
        hf_repo, path, size, sha = hf_file(a.hf, a.revision, vision)
        if expect != sha:
            raise SystemExit(f"{path} sha256 {sha} is not the tested {expect or '(none given)'}")
        weights.append((path, size, sha))
    files = [download(hf_repo, path, a.revision, sha, size) for path, size, sha in weights]
    docs = [("LICENSE", a.license.read_bytes()), ("README.md", a.readme.read_bytes())]
    if a.notice:
        docs.append(("NOTICE", (a.notice.strip() + "\n").encode()))
    layers = [{"mediaType": "application/vnd.cncf.model.weight.v1.raw", "digest": f"sha256:{sha}", "size": size,
               "annotations": {"org.cncf.model.filepath": Path(path).name}} for path, size, sha in weights]
    blobs: list[tuple[bytes | Path, str, int]] = [(f, f"sha256:{sha}", size)
                                                  for f, (_, size, sha) in zip(files, weights, strict=True)]
    for name, data in docs:
        d = "sha256:" + hashlib.sha256(data).hexdigest()
        layers.append({"mediaType": "application/vnd.cncf.model.doc.v1.raw", "digest": d, "size": len(data),
                       "annotations": {"org.cncf.model.filepath": name}})
        blobs.append((data, d, len(data)))
    config = json.dumps({"descriptor": {}, "modelfs": {"type": "layers", "diffIds": [f"sha256:{sha}" for _, _, sha in weights]},
                         "config": {"format": "gguf"}}, separators=(",", ":")).encode()
    cdig = "sha256:" + hashlib.sha256(config).hexdigest()
    blobs.append((config, cdig, len(config)))
    manifest = json.dumps({
        "schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
        "artifactType": "application/vnd.cncf.model.manifest.v1+json",
        "config": {"mediaType": "application/vnd.cncf.model.config.v1+json", "digest": cdig, "size": len(config)},
        "layers": layers,
        "annotations": {"ai.model.repo": hf_repo, "ai.model.revision": a.revision,
                        "org.cncf.model.filepath": Path(weights[0][0]).name},
    }, separators=(",", ":")).encode()
    mdig = "sha256:" + hashlib.sha256(manifest).hexdigest()
    for path, size, sha in weights:
        print(f"GGUF {path} sha256 {sha} ({size / 1e9:.2f} GB) from {hf_repo}@{a.revision}")
    print(f"manifest {mdig}")
    if a.dry_run:
        print("dry run: nothing pushed")
        return 0
    user, secret = login()
    cached = {"tok": "", "at": 0.0}

    def tok() -> str:  # registry tokens last 5 minutes: renew at 4
        if time.time() - cached["at"] > 240:
            cached["tok"], cached["at"] = token(repo_to, user, secret), time.time()
        return cached["tok"]
    try:
        _req(f"{REGISTRY}/v2/{repo_to}/manifests/{tag}", "HEAD",
             {"Authorization": f"Bearer {tok()}", "Accept": "application/vnd.oci.image.manifest.v1+json"})
        raise SystemExit(f"{a.to} already exists: tags are never overwritten, pick a new dated tag")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    for data, d, n in blobs:
        push_blob(repo_to, tok, data, d, n)
    with _req(f"{REGISTRY}/v2/{repo_to}/manifests/{tag}", "PUT",
              {"Authorization": f"Bearer {tok()}", "Content-Type": "application/vnd.oci.image.manifest.v1+json"},
              manifest) as r:
        got = r.headers.get("Docker-Content-Digest", mdig)
    print(f"pushed {repo_to}:{tag}@{got}")
    print(f'pin in model_sources.json: "docker": "{repo_to}:{tag}@{got}"')
    return 0


if __name__ == "__main__":
    sys.exit(main())
