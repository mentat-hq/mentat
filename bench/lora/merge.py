"""Merge a GGUF LoRA adapter into a GGUF base model, for Ollama versions that refuse ADAPTER (0.34.1+).

  merge.py BASE.gguf ADAPTER.gguf OUT.gguf [--scale 1.0]   merge
  merge.py --restore BASE.gguf ADAPTER.gguf QUANT.gguf OUT.gguf   after llama-quantize: untouched tensors from BASE
  merge.py --verify BASE.gguf ADAPTER.gguf FINAL.gguf       untouched tensors byte-identical to BASE?
  merge.py --selftest                                       synthetic check of the maths and the file writing

Only the 2-D tensors the adapter touches change: each is dequantized, gets W += scale * (alpha / r) * B @ A, and
is written as Q8_0 (F16 when its width isn't a multiple of 32). Every other tensor is copied byte for byte.
Requantize afterwards with the llama-quantize Ollama ships (`--allow-requantize MIX QUANT Q4_K_M`). It re-picks
every tensor's type and, for nemotron_h, re-quantized 21 untouched ssm_out tensors (Dec 19), so --restore takes
the merged tensors from QUANT and every other tensor from BASE, and --verify checks the result.
Refused up front: adapters on token_embd / output (llama.cpp stores those transposed; tied embeddings), 3-D
tensors, missing A/B halves, architecture or shape mismatches. Output goes to OUT.part, renamed when complete.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile

import numpy as np

import gguf
from gguf.quants import dequantize, quantize

Q8 = gguf.GGMLQuantizationType.Q8_0
F16 = gguf.GGMLQuantizationType.F16
# llama.cpp's LoRA converter labels some adapters with a sibling architecture; names and shapes are still checked.
ALIASES = {"nemotron_h_moe": "nemotron_h"}
UNSUPPORTED = ("token_embd.", "output.")


def _field(r: gguf.GGUFReader, key: str):
    f = r.fields.get(key)
    return None if f is None else f.contents()


def _plan(base: gguf.GGUFReader, ad: gguf.GGUFReader) -> tuple[float, dict]:
    """Validate everything before any byte is written; returns alpha and {tensor: (A, B)}."""
    if _field(ad, "general.type") != "adapter" or _field(ad, "adapter.type") != "lora":
        raise SystemExit("not a LoRA adapter GGUF")
    arch_b, arch_a = _field(base, "general.architecture"), _field(ad, "general.architecture")
    if arch_a != arch_b and ALIASES.get(arch_a) != arch_b:
        raise SystemExit(f"adapter is for {arch_a}, base is {arch_b}")
    alpha = _field(ad, "adapter.lora.alpha")
    if alpha is None:
        raise SystemExit("adapter has no adapter.lora.alpha")
    halves: dict[str, dict[str, np.ndarray]] = {}
    for t in ad.tensors:
        name, _, part = t.name.rpartition(".")
        if part not in ("lora_a", "lora_b"):
            raise SystemExit(f"unexpected adapter tensor {t.name}")
        halves.setdefault(name, {})[part] = np.asarray(t.data, dtype=np.float32)
    by_name = {t.name: t for t in base.tensors}
    pairs = {}
    for name, h in halves.items():
        if name.startswith(UNSUPPORTED):
            raise SystemExit(f"{name}: adapters on embeddings / output are not supported")
        if set(h) != {"lora_a", "lora_b"}:
            raise SystemExit(f"{name}: needs both lora_a and lora_b")
        t = by_name.get(name)
        if t is None:
            raise SystemExit(f"{name}: no such tensor in the base")
        if len(t.shape) != 2:
            raise SystemExit(f"{name}: only 2-D tensors can be merged")
        a, b = h["lora_a"], h["lora_b"]  # A: (r, in), B: (out, r)
        n_in, n_out = (int(x) for x in t.shape)  # GGUF ne order
        if a.ndim != 2 or b.ndim != 2 or a.shape[0] != b.shape[1] or a.shape[1] != n_in or b.shape[0] != n_out:
            raise SystemExit(f"{name}: A {a.shape} / B {b.shape} don't fit base ({n_out}, {n_in})")
        pairs[name] = (a, b)
    return float(alpha), pairs


def merge(base_path: str, adapter_path: str, out_path: str, scale: float = 1.0) -> dict:
    base, ad = gguf.GGUFReader(base_path), gguf.GGUFReader(adapter_path)
    alpha, pairs = _plan(base, ad)
    stats = {"merged": 0, "max_rel_delta": 0.0}

    def out_type(t) -> gguf.GGMLQuantizationType:
        return Q8 if int(t.shape[0]) % 32 == 0 else F16

    def merged(t) -> np.ndarray:
        """One tensor at a time, so peak RAM is about one dequantized tensor, not the model."""
        a, b = pairs[t.name]
        wt = dequantize(t.data, t.tensor_type).astype(np.float32).reshape(b.shape[0], a.shape[1])
        delta = (scale * alpha / a.shape[0]) * (b @ a)
        stats["max_rel_delta"] = max(stats["max_rel_delta"],
                                     float(np.linalg.norm(delta) / (np.linalg.norm(wt) + 1e-9)))
        wt += delta
        stats["merged"] += 1
        return quantize(wt, Q8) if out_type(t) == Q8 else wt.astype(np.float16)

    part = out_path + ".part"
    w = gguf.GGUFWriter(part, arch=_field(base, "general.architecture"), endianess=base.endianess)
    for f in base.fields.values():
        if f.name == gguf.Keys.General.ARCHITECTURE or f.name.startswith("GGUF."):
            continue
        vt = f.types[0]
        w.add_key_value(f.name, f.contents(), vt, sub_type=f.types[-1] if vt == gguf.GGUFValueType.ARRAY else None)
    for t in base.tensors:
        if t.name in pairs:
            n_in, n_out = (int(x) for x in t.shape)
            if out_type(t) == Q8:
                w.add_tensor_info(t.name, (n_out, n_in // 32 * 34), np.dtype(np.uint8), n_out * n_in // 32 * 34, Q8)
            else:
                w.add_tensor_info(t.name, (n_out, n_in), np.dtype(np.float16), n_out * n_in * 2)
        else:
            w.add_tensor_info(t.name, t.data.shape, t.data.dtype, t.data.nbytes, t.tensor_type)
    try:
        w.write_header_to_file()
        w.write_kv_data_to_file()
        w.write_ti_data_to_file()
        for t in base.tensors:
            w.write_tensor_data(merged(t) if t.name in pairs else t.data)
        w.close()
    except BaseException:
        w.close()
        os.remove(part)
        raise
    os.replace(part, out_path)
    return stats


def restore(base_path: str, adapter_path: str, quant_path: str, out_path: str) -> int:
    """OUT = QUANT's metadata and merged tensors + BASE's bytes for every tensor the adapter doesn't touch."""
    base, ad, q = gguf.GGUFReader(base_path), gguf.GGUFReader(adapter_path), gguf.GGUFReader(quant_path)
    _, pairs = _plan(base, ad)
    qt = {t.name: t for t in q.tensors}
    src = [qt[t.name] if t.name in pairs else t for t in base.tensors]
    part = out_path + ".part"
    w = gguf.GGUFWriter(part, arch=_field(q, "general.architecture"), endianess=q.endianess)
    for f in q.fields.values():
        if f.name == gguf.Keys.General.ARCHITECTURE or f.name.startswith("GGUF."):
            continue
        vt = f.types[0]
        w.add_key_value(f.name, f.contents(), vt, sub_type=f.types[-1] if vt == gguf.GGUFValueType.ARRAY else None)
    for t in src:
        w.add_tensor_info(t.name, t.data.shape, t.data.dtype, t.data.nbytes, t.tensor_type)
    try:
        w.write_header_to_file()
        w.write_kv_data_to_file()
        w.write_ti_data_to_file()
        for t in src:
            w.write_tensor_data(t.data)
        w.close()
    except BaseException:
        w.close()
        os.remove(part)
        raise
    os.replace(part, out_path)
    return sum(1 for t in base.tensors if t.name not in pairs and qt[t.name].tensor_type != t.tensor_type)


def verify(base_path: str, adapter_path: str, final_path: str) -> list[str]:
    """Names of tensors the adapter doesn't touch whose type or bytes differ in FINAL (should be none)."""
    base, ad, fin = gguf.GGUFReader(base_path), gguf.GGUFReader(adapter_path), gguf.GGUFReader(final_path)
    _, pairs = _plan(base, ad)
    got = {t.name: t for t in fin.tensors}
    bad = []
    for t in base.tensors:
        if t.name in pairs:
            continue
        u = got.get(t.name)
        if u is None or u.tensor_type != t.tensor_type or not np.array_equal(np.asarray(u.data), np.asarray(t.data)):
            bad.append(t.name)
    return bad


def selftest() -> None:
    """Tiny synthetic base + adapter: merged values, untouched bytes, refusals, no partial files."""
    rng = np.random.default_rng(0)
    with tempfile.TemporaryDirectory() as d:
        def write(path, arch, kv, tensors):
            w = gguf.GGUFWriter(path, arch=arch)
            for k, v in kv.items():
                w.add_key_value(k, v[0], v[1])
            for name, arr, qt in tensors:
                w.add_tensor(name, arr, raw_dtype=qt)
            w.write_header_to_file()
            w.write_kv_data_to_file()
            w.write_tensors_to_file()
            w.close()

        w1 = rng.standard_normal((8, 64)).astype(np.float32)  # Q8_0 path
        w2 = rng.standard_normal((4, 48)).astype(np.float32)  # width 48: F16 path
        keep = rng.standard_normal((8, 64)).astype(np.float32)
        write(f"{d}/b.gguf", "llama", {}, [("blk.0.attn_q.weight", quantize(w1, Q8), Q8),
                                           ("blk.0.attn_v.weight", w2.astype(np.float16), F16),
                                           ("blk.0.attn_k.weight", quantize(keep, Q8), Q8)])
        a1, b1 = rng.standard_normal((2, 64)) * .1, rng.standard_normal((8, 2)) * .1
        a2, b2 = rng.standard_normal((2, 48)) * .1, rng.standard_normal((4, 2)) * .1
        kv = {"general.type": ("adapter", gguf.GGUFValueType.STRING),
              "adapter.type": ("lora", gguf.GGUFValueType.STRING),
              "adapter.lora.alpha": (16.0, gguf.GGUFValueType.FLOAT32)}
        f32 = lambda x: x.astype(np.float32)  # noqa: E731
        write(f"{d}/a.gguf", "llama", kv, [("blk.0.attn_q.weight.lora_a", f32(a1), None),
                                           ("blk.0.attn_q.weight.lora_b", f32(b1), None),
                                           ("blk.0.attn_v.weight.lora_a", f32(a2), None),
                                           ("blk.0.attn_v.weight.lora_b", f32(b2), None)])
        s = merge(f"{d}/b.gguf", f"{d}/a.gguf", f"{d}/m.gguf")
        assert s["merged"] == 2, s
        m = {t.name: t for t in gguf.GGUFReader(f"{d}/m.gguf").tensors}
        got1 = dequantize(m["blk.0.attn_q.weight"].data, Q8).reshape(8, 64)
        got2 = np.asarray(m["blk.0.attn_v.weight"].data, dtype=np.float32).reshape(4, 48)
        assert np.abs(got1 - (dequantize(quantize(w1, Q8), Q8).reshape(8, 64) + 8 * b1 @ a1)).max() < 0.05
        assert np.abs(got2 - (w2 + 8 * b2 @ a2)).max() < 0.01
        assert verify(f"{d}/b.gguf", f"{d}/a.gguf", f"{d}/m.gguf") == []
        write(f"{d}/bad.gguf", "llama", kv, [("token_embd.weight.lora_a", f32(a1), None),
                                             ("token_embd.weight.lora_b", f32(b1), None)])
        try:
            merge(f"{d}/b.gguf", f"{d}/bad.gguf", f"{d}/x.gguf")
            raise AssertionError("embedding adapter was accepted")
        except SystemExit:
            pass
        assert not any(n.startswith("x.gguf") for n in os.listdir(d)), "partial output left behind"
    print("selftest ok")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--restore", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
        return 0
    if a.restore:
        if len(a.files) != 4:
            ap.error("--restore needs BASE ADAPTER QUANT OUT")
        n = restore(*a.files)
        print(f"restore: put back {n} untouched tensors llama-quantize had changed type")
        return 0
    if len(a.files) != 3:
        ap.error("needs BASE ADAPTER OUT")
    if a.verify:
        bad = verify(*a.files)
        print(f"verify: {len(bad)} untouched tensors changed" + (f": {bad[:5]}" if bad else ""))
        return 1 if bad else 0
    s = merge(*a.files, a.scale)
    print(f"merged {s['merged']} tensors; largest change {s['max_rel_delta']:.4%} of a tensor's norm")
    return 0


if __name__ == "__main__":
    sys.exit(main())
