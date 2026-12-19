"""Pull or push model artifacts on Docker Hub without Docker (OCI registry API, CNCF model layout like ai/).

  oci.py pull REPO REF DIR          REF is a tag or sha256:... digest; files land under their filepath names
  oci.py push REPO TAG DIR --base REF   pushes DIR/adapter.gguf + LICENSE/NOTICE/README.md as a LoRA artifact

Pull is anonymous (public repos) and verifies every digest; pin REF by digest outside of testing. Push reads the login `docker login` saved in ~/.docker/config.json and never
prints it, so run it on the machine that is logged in, never on a rental box. Docker Hub creates a new repo
with the account's default visibility (public on a free account): make a private repo first when that matters.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

REG = "https://registry-1.docker.io"
ACCEPT = ("application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json,"
          "application/vnd.oci.image.index.v1+json")
DOC = "application/vnd.cncf.model.doc.v1.raw"


class _NoAuthOffHost(urllib.request.HTTPRedirectHandler):
    """Blobs redirect to a CDN, which rejects (400) a request that still carries the registry's Bearer token."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).netloc != urllib.parse.urlsplit(req.full_url).netloc:
            new.remove_header("Authorization")
        return new


urllib.request.install_opener(urllib.request.build_opener(_NoAuthOffHost))


def token(repo: str, scope: str, basic: str | None = None) -> str:
    url = f"https://auth.docker.io/token?service=registry.docker.io&scope=repository:{repo}:{scope}"
    req = urllib.request.Request(url, headers={"Authorization": "Basic " + basic} if basic else {})
    return json.load(urllib.request.urlopen(req, timeout=60))["token"]


def pull(repo: str, ref: str, out: str) -> str:
    """Download every layer of REPO@REF into OUT; returns the manifest digest. A digest REF is verified."""
    os.makedirs(out, exist_ok=True)
    hdr = {"Authorization": "Bearer " + token(repo, "pull")}
    r = urllib.request.urlopen(urllib.request.Request(f"{REG}/v2/{repo}/manifests/{ref}",
                                                      headers={**hdr, "Accept": ACCEPT}), timeout=60)
    raw = r.read()
    digest = "sha256:" + hashlib.sha256(raw).hexdigest()
    if ref.startswith("sha256:") and digest != ref:
        raise SystemExit(f"manifest digest {digest} does not match {ref}")
    m = json.loads(raw)
    if "manifests" in m:
        raise SystemExit(f"{repo}:{ref} is an index; pin a single-platform manifest digest")
    names = [os.path.basename((lay.get("annotations") or {}).get("org.cncf.model.filepath") or "") for lay in m["layers"]]
    if any(n in ("", ".", "..") for n in names) or len(set(names)) != len(names):
        raise SystemExit(f"layer file names are missing, unsafe or repeated: {names}")
    cfg = m["config"]
    with urllib.request.urlopen(urllib.request.Request(f"{REG}/v2/{repo}/blobs/{cfg['digest']}", headers=hdr),
                                timeout=60) as b:
        data = b.read()
    if "sha256:" + hashlib.sha256(data).hexdigest() != cfg["digest"]:
        raise SystemExit("config does not match its digest")
    open(os.path.join(out, "oci-config.json"), "wb").write(data)  # e2e.sh reads the adapter's pinned base here
    for layer, name in zip(m["layers"], names):
        dst = os.path.join(out, name)
        h = hashlib.sha256()
        # The token lasts minutes and a base model takes longer, so ask for a fresh one per layer.
        hdr = {"Authorization": "Bearer " + token(repo, "pull")}
        with urllib.request.urlopen(urllib.request.Request(f"{REG}/v2/{repo}/blobs/{layer['digest']}", headers=hdr),
                                    timeout=120) as b, open(dst + ".part", "wb") as f:
            while chunk := b.read(1 << 20):
                h.update(chunk)
                f.write(chunk)
        if "sha256:" + h.hexdigest() != layer["digest"] or os.path.getsize(dst + ".part") != layer["size"]:
            raise SystemExit(f"{name}: content does not match its digest")
        os.replace(dst + ".part", dst)
        print(f"got {name} ({layer['size']} bytes)", flush=True)
    return digest


def push(repo: str, tag: str, src: str, base: str, licence: str) -> str:
    if "@sha256:" not in base:
        raise SystemExit("--base must be pinned by digest (...@sha256:...)")
    auths = json.load(open(os.path.expanduser("~/.docker/config.json"))).get("auths", {})
    basic = (auths.get("https://index.docker.io/v1/") or {}).get("auth")
    if not basic:
        raise SystemExit("no Docker Hub login with an inline auth in ~/.docker/config.json (credsStore isn't read)")
    hdr = {"Authorization": "Bearer " + token(repo, "pull,push", basic)}

    def blob(data: bytes) -> str:
        d = "sha256:" + hashlib.sha256(data).hexdigest()
        try:
            urllib.request.urlopen(urllib.request.Request(f"{REG}/v2/{repo}/blobs/{d}", method="HEAD", headers=hdr))
            return d
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
        loc = urllib.request.urlopen(urllib.request.Request(f"{REG}/v2/{repo}/blobs/uploads/", method="POST",
                                                            headers=hdr)).headers["Location"]
        loc = loc if loc.startswith("http") else REG + loc
        if not loc.startswith(REG + "/"):
            raise SystemExit(f"registry sent the upload elsewhere ({loc.split('/')[2]}); not sending the token there")
        put = urllib.request.Request(f"{loc}{'&' if '?' in loc else '?'}digest={d}", data=data, method="PUT",
                                     headers={**hdr, "Content-Type": "application/octet-stream"})
        urllib.request.urlopen(put)
        return d

    layers = []
    for name, mt in [("adapter.gguf", "application/vnd.cncf.model.weight.v1.raw"), ("LICENSE", DOC), ("NOTICE", DOC),
                     ("README.md", DOC)]:
        p = os.path.join(src, name)
        if os.path.exists(p):
            data = open(p, "rb").read()
            layers.append({"mediaType": mt, "digest": blob(data), "size": len(data),
                           "annotations": {"org.cncf.model.filepath": name}})
    have = {lay["annotations"]["org.cncf.model.filepath"] for lay in layers}
    if not {"adapter.gguf", "LICENSE", "NOTICE"} <= have:
        raise SystemExit("refusing to push without adapter.gguf, LICENSE and NOTICE")
    config = json.dumps({"descriptor": {"licenses": [licence]},
                         "config": {"format": "gguf", "kind": "lora-adapter", "base": base},
                         "modelfs": {"type": "layers", "diffIds": [lay["digest"] for lay in layers]}},
                        sort_keys=True).encode()
    manifest = {"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "artifactType": "application/vnd.cncf.model.manifest.v1+json",
                "config": {"mediaType": "application/vnd.cncf.model.config.v1+json", "digest": blob(config),
                           "size": len(config)},
                "layers": layers,
                "annotations": {"org.opencontainers.image.source": "https://github.com/mentat-hq/mentat",
                                "io.mentat.lora.base": base}}
    r = urllib.request.urlopen(urllib.request.Request(f"{REG}/v2/{repo}/manifests/{tag}", method="PUT",
                                                      data=json.dumps(manifest).encode(),
                                                      headers={**hdr, "Content-Type": manifest["mediaType"]}))
    return r.headers["Docker-Content-Digest"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pull")
    p.add_argument("repo")
    p.add_argument("ref")
    p.add_argument("out")
    q = sub.add_parser("push")
    q.add_argument("repo")
    q.add_argument("tag")
    q.add_argument("src")
    q.add_argument("--base", required=True, help="pinned base, e.g. docker.io/ai/qwen3:0.6b@sha256:...")
    q.add_argument("--license", default="Apache-2.0")
    a = ap.parse_args()
    if a.cmd == "pull":
        print("pulled", f"{a.repo}@{pull(a.repo, a.ref, a.out)}")
    else:
        print("pushed", f"docker.io/{a.repo}:{a.tag}@{push(a.repo, a.tag, a.src, a.base, a.license)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
