#!/usr/bin/env python3
"""4-bit weight format comparison on REAL Qwen3.8 expert weights (3 experts of layer 0, BF16, owner-approved 302 MB Range download).

The weights are NOT in the repository: pass --data DIR containing layer0_{gate_up,down}_expert{E}.bf16 (+ .json).
Compared (block along K, all weights quantised then dequantised; nothing is stored back):
  fp4_e8m0_c32   E2M1, block 32, E8M0 scale = ceil power of two of amax/6   (the v0.1 numeric-reference policy)
  fp4_e8m0_n32   E2M1, block 32, E8M0 scale = nearest power of two, values above 6*scale clip
  fp4_bf16_32    E2M1, block 32, scale = BF16(amax/6)
  int4_bf16_32   INT4 [-7,7], block 32, scale = BF16(amax/7)
  fp4_e8m0_c16   E2M1, block 16, E8M0 ceil scale
  fp4_e4m3_32    E2M1, block 32, block scale = E4M3(amax/6 / s_t) with one FP32 per-tensor scale s_t = amax_tensor/(6*448)
                 (same 8 bits per block as E8M0; the per-tensor scale is needed because weights are ~1e-3, below the E4M3 range)
Metrics: relative RMSE of the weights, and relative RMSE of y = W x for 64 random N(0,1) activation vectors (a proxy, NOT task
accuracy: real activations are not white). Weight statistics (kurtosis, amax/std) are printed so the result can be related to the
synthetic comparison of qwen38_numeric_ref.py (N5).
usage: python3 -I qwen38_weight_format_real.py --data DIR      report
       python3 -I qwen38_weight_format_real.py --check         quantiser checks + mutations (no data needed)
"""
import argparse
import hashlib
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import qwen38_numeric_ref as nr  # noqa: E402  (reference encoder used for the cross-check)

M = {}
GRID = np.array([0, 0.5, 1, 1.5, 2, 3, 4, 6], dtype=np.float64)
MIDS = np.array([0.25, 0.75, 1.25, 1.75, 2.5, 3.5, 5.0])
TIE_UP = np.array([False, True, False, True, False, True, False])      # tie goes to the upper neighbour when the lower code is odd
FORMATS = ("fp4_e8m0_c32", "fp4_e8m0_n32", "fp4_bf16_32", "int4_bf16_32", "fp4_e8m0_c16", "fp4_e4m3_32")
BITS = {"fp4_e8m0_c32": 4.25, "fp4_e8m0_n32": 4.25, "fp4_bf16_32": 4.5, "int4_bf16_32": 4.5, "fp4_e8m0_c16": 4.5, "fp4_e4m3_32": 4.25}


def bf16(a):
    return nr.bf16_round_np(np.asarray(a, dtype=np.float32)).astype(np.float64)


def e2m1_quant(r):
    """round normalised values to the E2M1 grid, RNE on the code, saturate at 6 (vectorised)."""
    a = np.abs(r)
    idx = np.zeros(a.shape, dtype=np.int64)
    for m, up in zip(MIDS, TIE_UP):
        if M.get("half_up"):
            up = True
        idx += (a >= m) if up else (a > m)
    return np.sign(r) * GRID[idx]


def e4m3_round(v):
    """round positive values to E4M3 (RNE, saturate at 448), vectorised; v == 0 stays 0."""
    e = np.maximum(np.floor(np.log2(np.where(v > 0, v, 1.0))), -6)
    q = 2.0 ** (e - 3)
    if M.get("e4m3_trunc"):
        return np.minimum(np.floor(v / q) * q, 448.0)
    return np.minimum(np.rint(v / q) * q, 448.0)


def blocks(w, blk):
    assert w.shape[-1] % blk == 0
    return w.reshape(w.shape[:-1] + (w.shape[-1] // blk, blk))


def dequant(w, fmt, st_fp32=False):
    blk = 16 if fmt.endswith("16") else 32
    b = blocks(w.astype(np.float64), blk)
    amax = np.max(np.abs(b), axis=-1, keepdims=True)
    amax = np.where(amax == 0, 1e-30, amax)
    if fmt.startswith("fp4_e8m0_c"):
        s = 2.0 ** (np.floor if M.get("floor_scale") else np.ceil)(np.log2(amax / 6.0))
        q = e2m1_quant(b / s) * s
    elif fmt.startswith("fp4_e8m0_n"):
        s = 2.0 ** np.round(np.log2(amax / 6.0))
        q = e2m1_quant(b / s) * s
    elif fmt.startswith("fp4_bf16"):
        s = bf16(amax / 6.0)
        q = e2m1_quant(b / s) * s
    elif fmt.startswith("fp4_e4m3"):
        st = np.max(np.abs(w.astype(np.float64))) / (6.0 * 448.0)
        if st_fp32:
            st = float(np.float32(st))              # the tensor scale is stored as FP32 (numeric reference policy)
        s = np.maximum(e4m3_round(amax / 6.0 / st), 2.0 ** -9) * st
        q = e2m1_quant(b / s) * s
    elif fmt.startswith("int4_bf16"):
        s = bf16(amax / (8.0 if M.get("int4_div8") else 7.0))
        q = np.clip(np.rint(b / s), -7, 7) * s
    else:
        raise ValueError(fmt)
    return q.reshape(w.shape)


def load_bf16(path, shape):
    u = np.fromfile(path, dtype=np.uint16).astype(np.uint32) << 16
    return u.view(np.float32).reshape(shape)


def stats(w):
    x = w.astype(np.float64).ravel()
    sd = x.std()
    return dict(std=sd, kurt=float(np.mean(((x - x.mean()) / sd) ** 4)), amax_over_std=float(np.abs(x).max() / sd),
                zero_frac=float(np.mean(x == 0)))


def rel_rmse(a, b):
    return float(np.sqrt(np.sum((a - b) ** 2) / np.sum(b ** 2)))


def evaluate(w, rs):
    X = rs.randn(w.shape[1], 64).astype(np.float64)
    y = w.astype(np.float64) @ X
    out = {}
    for f in FORMATS:
        d = dequant(w, f)
        out[f] = (rel_rmse(d, w.astype(np.float64)), rel_rmse(d @ X, y))
    return out


def parse_spec(spec):
    """'0:0,256,511' or '45:0,256;91:0' -> [(layer, [experts])]"""
    return [(int(a.split(":")[0]), [int(e) for e in a.split(":")[1].split(",")]) for a in spec.split(";")]


def channel_check(data, layer, e, thr=1e-6):
    """are the almost-zero gate_up rows the same intermediate channels in the gate half and the up half, and are the
    matching down_proj columns almost zero too? (fused gate_up rows 0-2047 = first half, 2048-4095 = second half)"""
    gu = load_bf16(f"{data}/layer{layer}_gate_up_expert{e}.bf16", (4096, 8192))
    dn = load_bf16(f"{data}/layer{layer}_down_expert{e}.bf16", (8192, 2048))
    ra = np.abs(gu).max(axis=1)
    d1, d2 = ra[:2048] < thr, ra[2048:] < thr
    cols = np.abs(dn).max(axis=0)
    dead = d1 & d2
    return dict(n1=int(d1.sum()), n2=int(d2.sum()), both=int(dead.sum()), identical=bool(np.array_equal(d1, d2)),
                down_dead_cols_amax_max=float(cols[dead].max()) if dead.any() else 0.0,
                down_alive_cols_amax_min=float(cols[~dead].min()) if (~dead).any() else 0.0)


def report(data, spec="0:0,256,511"):
    rs = np.random.RandomState(1)
    rows = []
    for tag, shape in (("gate_up", (4096, 8192)), ("down", (8192, 2048))):
        for layer, experts in parse_spec(spec):
            for e in experts:
                p = f"{data}/layer{layer}_{tag}_expert{e}.bf16"
                sha = hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]
                w = load_bf16(p, shape)
                st = stats(w)
                ra = np.abs(w).max(axis=1)
                print(f"== layer{layer} {tag} expert {e} shape {shape} sha256[:16]={sha} std={st['std']:.4e} kurtosis={st['kurt']:.2f} "
                      f"amax/std={st['amax_over_std']:.1f} zero_frac={st['zero_frac']:.4f} rows amax<1e-6: {int((ra < 1e-6).sum())}/{shape[0]}"
                      + (f" (rows 0-2047: {int((ra[:2048] < 1e-6).sum())}, rows 2048-4095: {int((ra[2048:] < 1e-6).sum())})" if tag == "gate_up" else ""))
                ev = evaluate(w, rs)
                print("   " + "  ".join(f"{f}: w={ev[f][0]:.4f} y={ev[f][1]:.4f}" for f in FORMATS))
                rows.append((f"L{layer}.{tag}", e, ev))
    for layer, experts in parse_spec(spec):
        for e in experts:
            c = channel_check(data, layer, e)
            print(f"== channels layer{layer} expert {e}: dead gate rows {c['n1']}, dead up rows {c['n2']}, dead in both {c['both']}, same index set: {c['identical']}; "
                  f"down_proj columns of the dead channels: max amax {c['down_dead_cols_amax_max']:.2e}; alive channels: min column amax {c['down_alive_cols_amax_min']:.2e}")
    print(f"== mean over the {len(rows)} tensors (weight RMSE / output RMSE)")
    base = {f: np.mean([r[2][f][1] for r in rows]) for f in FORMATS}
    for f in FORMATS:
        wm = np.mean([r[2][f][0] for r in rows])
        print(f"   {f:<14} {BITS[f]:.2f} bit/weight  w={wm:.4f}  y={base[f]:.4f}  y vs fp4_bf16_32 x{base[f] / base['fp4_bf16_32']:.3f}")
    return rows


def run_checks(**mut):
    M.clear()
    M.update(mut)
    rs = np.random.RandomState(1)
    # Q1 vectorised E2M1 quantiser equals the scalar reference encoder (random values, all midpoints, ties, saturation)
    pts = list(rs.uniform(-9, 9, 4000)) + [s * m for m in MIDS for s in (1, -1)] + [6.0, 7.0, -7.0, 100.0, 0.0]
    got = e2m1_quant(np.array(pts))
    for p, g in zip(pts, got):
        ref = float(nr.decode_e2m1(nr.encode_e2m1_R(nr.Fraction(float(p)))))
        assert ref == g or (ref == 0 and g == 0), f"Q1 e2m1 quantiser differs at {p}: {g} vs {ref}"
    # Q6 vectorised E4M3 rounding equals the scalar reference encoder
    vs = np.concatenate([rs.uniform(1e-3, 500, 3000), 2.0 ** rs.uniform(-9, 8.8, 2000)])
    for v, g in zip(vs, e4m3_round(vs)):
        ref = float(nr.decode_e4m3(nr.encode_e4m3_R(nr.Fraction(float(v)))))
        assert ref == g, f"Q6 e4m3 rounding differs at {v}: {g} vs {ref}"
    # Q2 error bounds on random Gaussian weights: FP4 error per element <= scale (half of the largest gap 2), INT4 <= scale/2
    w = (rs.randn(64, 256) * 0.02).astype(np.float32)
    for f in FORMATS:
        d = dequant(w, f)
        b = blocks(w.astype(np.float64), 16 if f.endswith("16") else 32)
        amax = np.max(np.abs(b), axis=-1, keepdims=True)
        err = np.abs(blocks(d, 16 if f.endswith("16") else 32) - b)
        if f.startswith("int4"):
            assert np.all(err <= bf16(amax / 7) / 2 * (1 + 1e-6) + 1e-12), f"Q2 {f} int4 bound"
        elif f.startswith("fp4_e4m3"):
            assert np.all(err <= 1.5 * 1.0625 * np.max(np.abs(b), axis=-1, keepdims=True) / 6 + 1e-12), f"Q2 {f} fp4 bound"   # E4M3 scale rounds by at most 1/16; clipped values add <= 0.4 scale
        elif f.startswith("fp4_bf16"):
            assert np.all(err <= bf16(amax / 6) * (1 + 1e-6) + 1e-12), f"Q2 {f} fp4 bound"
        else:
            tol = 2.0 ** np.ceil(np.log2(amax / 6)) if "_c" in f else 2.5 * 2.0 ** np.round(np.log2(amax / 6))
            assert np.all(err <= tol * (1 + 1e-6) + 1e-12), f"Q2 {f} fp4 bound"
    # Q3 exact grids reproduce exactly (a block made of grid values times a power of two quantises without error)
    g = np.tile(np.concatenate([GRID, -GRID[1:], [6.0]])[:16], 2).astype(np.float32) * 0.25
    g = np.concatenate([g, g])[:32].reshape(1, 32)
    assert np.array_equal(dequant(g, "fp4_e8m0_c32"), g.astype(np.float64)), "Q3 grid values must round-trip"
    # Q4 ordering on a heavy-tailed block set: BF16 scale is not worse than the coarse E8M0 ceil scale
    ht = (rs.randn(128, 256) / np.sqrt(np.maximum(rs.gamma(2, 0.5, (128, 256)), 1e-3))).astype(np.float32)
    e_ceil = rel_rmse(dequant(ht, "fp4_e8m0_c32"), ht.astype(np.float64))
    e_bf = rel_rmse(dequant(ht, "fp4_bf16_32"), ht.astype(np.float64))
    assert e_bf < e_ceil, f"Q4 bf16 scale {e_bf:.4f} vs e8m0 ceil {e_ceil:.4f}"
    # Q5 the largest INT4 element lands on +-7 steps of the BF16 scale
    big = np.zeros((1, 32), dtype=np.float32)
    big[0, 0] = 10.0
    big[0, 1] = 1.0
    dq = dequant(big, "int4_bf16_32")
    steps = dq[0, 0] / float(bf16(np.array(10.0 / 7)))
    assert abs(steps - 7) < 1e-6, f"Q5 int4 top value is 7 steps ({steps})"
    return e_ceil, e_bf


def self_check():
    e = run_checks()
    print(f"regression checks Q1-Q5 OK (heavy-tail synthetic: e8m0 ceil {e[0]:.4f}, bf16 scale {e[1]:.4f})")
    muts = [("E2M1 ties rounded up", dict(half_up=True)), ("E4M3 rounding truncates", dict(e4m3_trunc=True)), ("INT4 scale amax/8 (clipping)", dict(int4_div8=True)),
            ("E8M0 scale floor instead of ceil (clipping)", dict(floor_scale=True))]
    bad = 0
    for label, kw in muts:
        try:
            run_checks(**kw)
        except AssertionError as ex:
            print(f"  mutation DETECTED  {label}: {str(ex)[:70]}")
        else:
            print(f"  mutation MISSED    {label}")
            bad += 1
    M.clear()
    assert bad == 0
    print(f"mutations detected all ({len(muts)})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data")
    ap.add_argument("--spec", default="0:0,256,511", help="layer:experts, e.g. 0:0,256,511 or 45:0,256;91:0")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        self_check()
    elif a.data:
        report(a.data, a.spec)
    else:
        ap.error("give --data DIR or --check")


if __name__ == "__main__":
    sys.exit(main())
