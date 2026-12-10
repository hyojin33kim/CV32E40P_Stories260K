#!/usr/bin/env python3
"""Qwen3.8 numeric reference v0.1 (software model, SYNTHETIC data only: no checkpoint weights were read).

What is fixed here (policy, not measured on the checkpoint):
 N1  FP8(E4M3) activation x FP4(E2M1) weight, block 32 along K, E8M0 (power-of-two) scales, GEMV row.
     Inside a block every product is an exact integer (E4M3 * 2^9 and E2M1 * 2 are integers), so the block dot is an exact
     integer sum; the only rounding is how the block terms are accumulated. Policies: exact (rational, rounded once to
     FP32) and seq32 (FP32 term, FP32 sequential add in ascending block order). Output is rounded to BF16 (RNE).
     Two independent implementations (arithmetic R, table/Fraction X) must agree bit for bit.
 N1b (v0.2) weight scale = E4M3 block scale (block 32) + one FP32 per-tensor scale st = amax_tensor / (6*448) (owner decision
     2026-12-10, E64). Block term = I * Mnt * 2^(ea + pw - 10), Mnt = E4M3 significand (1..15), still an exact integer (< 2^31, checked);
     the tensor scale st multiplies the accumulated sum once. The E8M0 weight scale of N1 stays available (`gemv_row`).
 N2  gated delta rule step exactly as transformers `torch_recurrent_gated_delta_rule` (read from the source, not run):
       S = S*exp(g); kv = S^T k; d = (v - kv)*beta; S = S + k d^T; o = S^T q  (q,k l2-normalised, q / sqrt(dk)),
     beta = sigmoid(b), g = -exp(A_log) * softplus(a + dt_bias). Reference R is FP32 with a FIXED sequential order over
     the key index; X is an independent float64 matrix form S' = (I - beta k k^T) decay S + beta k v^T.
     Compares the state storage format (FP32 / FP16 / BF16) after T tokens.
 N3  router: softmax(fp32) -> top-10 by (prob desc, index asc) -> renormalise.
 N4  exp candidate: 2^x with a 256-entry table and linear interpolation; max relative error and its effect on N2/N3.
 N5  synthetic weight-format comparison (FP4 E2M1 / INT4, scale E8M0-ceil / BF16): NOT a model-accuracy result.
usage: python3 -I qwen38_numeric_ref.py [--check]
"""
import argparse
import math
import os
import random
import struct
import sys
from fractions import Fraction

import numpy as np

M = {}                       # mutation switches, all off in the normal run
BLK = 32
E4M3_MAX = 448
E2M1_VALS = [Fraction(0), Fraction(1, 2), Fraction(1), Fraction(3, 2), Fraction(2), Fraction(3), Fraction(4), Fraction(6)]
SEED = 1


# ------------------------------------------------------------------ formats
def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def bf16_round_np(a):
    a = np.asarray(a, dtype=np.float32)
    u = np.atleast_1d(a).view(np.uint32).astype(np.uint64)
    r = (u + np.uint64(0x7FFF) + ((u >> np.uint64(16)) & np.uint64(1))) & np.uint64(0xFFFF0000)
    return r.astype(np.uint32).view(np.float32).reshape(a.shape)


def bf16_round(x):
    return float(bf16_round_np(np.float32(x)))


def decode_e4m3(code):
    s = -1 if code & 0x80 else 1
    e, m = (code >> 3) & 15, code & 7
    if e == 15 and m == 7:
        raise ValueError("NaN")
    if e == 0:
        return s * Fraction(m, 8) * Fraction(1, 64)
    return s * (1 + Fraction(m, 8)) * Fraction(2) ** (e - 7)


def decode_e2m1(code):
    return (-1 if code & 8 else 1) * E2M1_VALS[code & 7]


def _floor_log2(a):
    return a.numerator.bit_length() - a.denominator.bit_length() - (1 if a < Fraction(2) ** (a.numerator.bit_length() - a.denominator.bit_length()) else 0)


def _rne(q):
    n = q.numerator // q.denominator
    r = q - n
    if r > Fraction(1, 2) or (r == Fraction(1, 2) and n % 2 == 1):
        n += 1
    return n


def encode_e4m3_R(v):
    """arithmetic RNE with saturation to +-448."""
    v = Fraction(v)
    sign = 0x80 if v < 0 or (v == 0 and math.copysign(1, float(v)) < 0) else 0
    a = abs(v)
    if a == 0:
        return sign
    e = max(_floor_log2(a), -6)
    quantum = Fraction(2) ** (e - 3)
    n = _rne(a / quantum)
    val = n * quantum
    if val > E4M3_MAX:
        if M.get("no_saturate"):
            return sign | 0x7F
        val = Fraction(E4M3_MAX)
    # value -> code
    if val < Fraction(1, 64):
        return sign | int(val / Fraction(1, 512))
    ee = _floor_log2(val)
    mant = int((val / Fraction(2) ** ee - 1) * 8)
    return sign | ((ee + 7) << 3) | mant


def encode_e2m1_R(v):
    v = Fraction(v)
    sign = 8 if v < 0 else 0
    a = abs(v)
    if a == 0:
        return sign
    e = max(_floor_log2(a), 0)
    quantum = Fraction(2) ** (e - 1)
    q = a / quantum
    if M.get("half_up"):
        n = (q.numerator * 2 + q.denominator) // (2 * q.denominator)
    else:
        n = _rne(q)
    val = min(n * quantum, Fraction(6))
    return sign | E2M1_VALS.index(val)


def _table(decode, ncodes):
    pairs = []
    for c in range(ncodes):
        try:
            pairs.append((decode(c), c))
        except ValueError:
            pass
    return [(v, c) for v, c in pairs if v >= 0 and not (v == 0 and c & 0x80)]


_T8 = _table(decode_e4m3, 128)
_T4 = _table(decode_e2m1, 8)


def _enc_table(tab, v, signbit):
    v = Fraction(v)
    sign = signbit if v < 0 else 0
    a = abs(v)
    best = None
    for val, c in tab:
        d = abs(a - val)
        if best is None or d < best[0] or (d == best[0] and c % 2 == 0 and best[1] % 2 == 1):
            best = (d, c)
    return sign | best[1]


def encode_e4m3_X(v):
    return _enc_table(_T8, v, 0x80)


def encode_e2m1_X(v):
    return _enc_table(_T4, v, 8)


# ------------------------------------------------------------------ N1 quant + GEMV
def ceil_log2_ratio(amax, denom):
    """smallest integer e with 2^e >= amax/denom (exact, Fraction)."""
    r = Fraction(amax) / denom
    e = _floor_log2(r)
    return e if Fraction(2) ** e == r else e + 1


def quant_block(xs, fmt):
    """xs: 32 values (Fractions). returns (scale exponent, codes). fmt 'e4m3' (amax floor 1e-4) or 'e2m1' (floor 6*2^-126)."""
    if fmt == "e4m3":
        top, floor, enc = E4M3_MAX, Fraction(1, 10000), encode_e4m3_R
    else:
        top, floor, enc = 6, 6 * Fraction(1, 2 ** 126), encode_e2m1_R
    amax = max(max(abs(x) for x in xs), Fraction(0) if M.get("no_floor") else floor)
    if amax == 0:
        return 0, [enc(0)] * len(xs)
    e = ceil_log2_ratio(amax, top)
    if M.get("floor_scale"):
        e -= 1                                   # clipping instead of covering the range
    s = Fraction(2) ** e
    return e, [enc(x / s) for x in xs]


def dot_block_int(acode, wcode):
    """exact integer block dot: sum (E4M3*2^9) * (E2M1*2) over the block."""
    tot = 0
    for ac, wc in zip(acode, wcode):
        ai = int(decode_e4m3(ac) * 512)
        wi = int(decode_e2m1(wc) * 2)
        tot += ai * wi
    return tot


def gemv_row(x, w, policy, rnd=True):
    """x, w: lists of Fractions (length K multiple of 32). returns BF16-rounded output (python float)."""
    K = len(x)
    terms = []
    for b in range(0, K, BLK):
        ea, ac = quant_block(x[b:b + BLK], "e4m3")
        ew, wc = quant_block(w[b:b + BLK], "e2m1")
        if M.get("swap_blocks_scale"):
            ea, ew = ew, ea
        I = dot_block_int(ac, wc)
        sc = ea + (0 if M.get("no_wscale") else ew) - 10
        terms.append(Fraction(I) * Fraction(2) ** sc)
    if policy == "exact":
        tot = sum(terms, Fraction(0))
        return (bf16_round if rnd else float)(f32(float(tot)))  # one rounding to fp32 (float() of a Fraction is correctly rounded to fp64; fp32 double rounding is checked separately)
    acc = np.float32(0)
    for t in terms:
        acc = np.float32(acc + np.float32(float(t)))
    return bf16_round(float(acc)) if rnd else float(acc)


def gemv_row_X(x, w):
    """independent implementation: decodes the dequantised vectors and sums in Fractions (no integer trick)."""
    tot = Fraction(0)
    for b in range(0, len(x), BLK):
        xs, ws = x[b:b + BLK], w[b:b + BLK]
        amax_a, amax_w = max(max(abs(v) for v in xs), Fraction(1, 10000)), max(max(abs(v) for v in ws), 6 * Fraction(1, 2 ** 126))
        sa = Fraction(2) ** ceil_log2_ratio(amax_a, 448)
        sw = Fraction(2) ** ceil_log2_ratio(amax_w, 6)
        da = [decode_e4m3(encode_e4m3_X(v / sa)) * sa for v in xs]
        dw = [decode_e2m1(encode_e2m1_X(v / sw)) * sw for v in ws]
        tot += sum(a * b2 for a, b2 in zip(da, dw))
    return bf16_round(f32(float(tot)))


def rand_bf16(rng, n, scale=1.0, heavy=False):
    out = []
    for _ in range(n):
        v = rng.gauss(0, 1) * scale
        if heavy and rng.random() < 0.02:
            v *= 30
        out.append(Fraction(bf16_round(v)))
    return out


# ------------------------------------------------------------------ N1b E4M3 weight scale (v0.2)
def tensor_scale(amax):
    """per-tensor FP32 scale st = amax / (6*448), stored as FP32 (python float holding an fp32 value)."""
    return f32(float(Fraction(amax) / (6 * E4M3_MAX)))


def e4m3_parts(code):
    """significand integer and power of two: value = Mnt * 2^pw (Mnt 1..7 subnormal, 8..15 normal)."""
    e, m = (code >> 3) & 15, code & 7
    return (m, -9) if e == 0 else (8 + m, e - 10)


def quant_block_w_e4m3(ws, st):
    """returns (E4M3 scale code, E2M1 codes) for one 32-block of weights and the tensor scale st."""
    amax = max(abs(x) for x in ws)
    if amax == 0:
        return 1, [0] * len(ws)
    target = Fraction(amax) / 6 / Fraction(st)
    code = encode_e4m3_R(target)
    if M.get("e4m3_floor_code"):
        code = max(0, code - 1) if (code & 7) else code            # truncating instead of rounding (wrong)
    if (code & 0x7F) == 0 and not M.get("no_min_clamp"):
        code = 1                                                    # smallest subnormal instead of a zero scale
    scale = decode_e4m3(code & 0x7F) * Fraction(st)
    assert scale != 0, "N1b zero block scale"
    return code, [encode_e2m1_R(x / scale) for x in ws]


def gemv_row_e4m3(x, w, st, policy, rnd=True):
    terms = []
    imax = 0
    for b in range(0, len(x), BLK):
        ea, ac = quant_block(x[b:b + BLK], "e4m3")
        cw, wc = quant_block_w_e4m3(w[b:b + BLK], st)
        I = dot_block_int(ac, wc)
        mnt, pw = e4m3_parts(cw & 0x7F)
        if M.get("wrong_mantissa"):
            mnt = 8
        prod = I * mnt
        imax = max(imax, abs(prod))
        assert abs(prod) < 2 ** 31, "block term overflows int32"
        terms.append(Fraction(prod) * Fraction(2) ** (ea + pw - 10))
    sstate = Fraction(st) if not M.get("no_tensor_scale") else Fraction(1)
    if policy == "exact":
        tot = sum(terms, Fraction(0)) * sstate
        return (bf16_round if rnd else float)(f32(float(tot))), imax
    acc = np.float32(0)
    for tm in terms:
        acc = np.float32(acc + np.float32(float(tm)))
    out = np.float32(acc * np.float32(float(sstate)))
    return (bf16_round(float(out)) if rnd else float(out)), imax


def gemv_row_e4m3_X(x, w, st):
    """independent: dequantise with the table encoders and sum in Fractions."""
    tot = Fraction(0)
    for b in range(0, len(x), BLK):
        xs, ws = x[b:b + BLK], w[b:b + BLK]
        sa = Fraction(2) ** ceil_log2_ratio(max(max(abs(v) for v in xs), Fraction(1, 10000)), 448)
        da = [decode_e4m3(encode_e4m3_X(v / sa)) * sa for v in xs]
        amax = max(abs(v) for v in ws)
        if amax == 0:
            continue
        code = encode_e4m3_X(amax / 6 / Fraction(st))
        if (code & 0x7F) == 0:
            code = 1
        sc = decode_e4m3(code & 0x7F) * Fraction(st)
        dw = [decode_e2m1(encode_e2m1_X(v / sc)) * sc for v in ws]
        tot += sum(a * c for a, c in zip(da, dw))
    return bf16_round(f32(float(tot)))


def e4m3_int_bound():
    """largest |sum of 32 products| * significand over every code combination (analytic worst case)."""
    amax_prod = max(abs(int(decode_e4m3(c) * 512)) for c in range(0x7F)) * max(abs(int(decode_e2m1(c) * 2)) for c in range(16))
    return amax_prod * 32 * 15


def rows_tensor_scale(rows):
    return tensor_scale(max(abs(v) for r in rows for v in r))


# ------------------------------------------------------------------ N2 gated delta rule
def sigmoid64(x):
    return 1.0 / (1.0 + math.exp(-x))


def softplus64(x):
    return math.log1p(math.exp(x)) if x < 30 else x


def l2n32(x):
    s = np.float32(0)
    for v in x:
        s = np.float32(s + np.float32(v * v))
    r = np.float32(1.0 / math.sqrt(float(s + np.float32(1e-6))))
    return (x * r).astype(np.float32)


def state_cast(S, fmt):
    if fmt == "fp32":
        return S
    if fmt == "fp16":
        return S.astype(np.float16).astype(np.float32)
    if fmt == "bf16":
        return bf16_round_np(S)
    raise ValueError(fmt)


def gdn_R(q, k, v, g, beta, fmt="fp32", exp_fn=None):
    """FP32 reference. q,k: [T,dk], v: [T,dv], g, beta: [T]. sequential order over the key index."""
    T, dk = q.shape
    dv = v.shape[1]
    S = np.zeros((dk, dv), dtype=np.float32)
    outs = []
    ef = exp_fn or (lambda z: math.exp(z))
    for t in range(T):
        qt = l2n32(q[t]) if not M.get("no_l2") else q[t].astype(np.float32)
        kt = l2n32(k[t]) if not M.get("no_l2") else k[t].astype(np.float32)
        qt = (qt / np.float32(math.sqrt(dk))).astype(np.float32) if not M.get("no_qscale") else qt
        dec = np.float32(ef(float(g[t])))
        bt = np.float32(beta[t]) if not M.get("no_beta") else np.float32(1.0)
        if M.get("decay_after"):
            kv = np.zeros(dv, dtype=np.float32)
            for i in range(dk):
                kv = (kv + S[i] * kt[i]).astype(np.float32)
            S = (S * dec).astype(np.float32)
        else:
            S = (S * dec).astype(np.float32)
            kv = np.zeros(dv, dtype=np.float32)
            for i in range(dk):
                kv = (kv + S[i] * kt[i]).astype(np.float32)
        d = ((v[t].astype(np.float32) - kv) * bt).astype(np.float32)
        S = (S + np.outer(kt, d).astype(np.float32)).astype(np.float32)
        S = state_cast(S, fmt)
        o = np.zeros(dv, dtype=np.float32)
        for i in range(dk):
            o = (o + S[i] * qt[i]).astype(np.float32)
        outs.append(o)
    return np.array(outs), S


def gdn_X(q, k, v, g, beta):
    """independent float64 matrix form."""
    T, dk = q.shape
    dv = v.shape[1]
    S = np.zeros((dk, dv))
    outs = []
    for t in range(T):
        kt = k[t].astype(np.float64)
        kt = kt / math.sqrt(float(kt @ kt) + 1e-6)
        qt = q[t].astype(np.float64)
        qt = qt / math.sqrt(float(qt @ qt) + 1e-6) / math.sqrt(dk)
        dec = math.exp(float(g[t]))
        A = (np.eye(dk) - float(beta[t]) * np.outer(kt, kt)) * dec
        S = A @ S + float(beta[t]) * np.outer(kt, v[t].astype(np.float64))
        outs.append(S.T @ qt)
    return np.array(outs), S


def gdn_inputs(T, dk=128, dv=128, seed=SEED):
    rs = np.random.RandomState(seed)
    q = rs.randn(T, dk).astype(np.float32)
    k = rs.randn(T, dk).astype(np.float32)
    v = rs.randn(T, dv).astype(np.float32)
    A = np.exp(rs.uniform(math.log(0.01), math.log(16), size=1))[0]          # init range of A_log in the modelling code
    a = rs.randn(T)
    g = -A * np.array([softplus64(float(x) + 1.0) for x in a])               # dt_bias init 1
    beta = np.array([sigmoid64(float(x)) for x in rs.randn(T)])
    return q, k, v, g.astype(np.float32), beta.astype(np.float32), A


def rel_err(a, b):
    return float(np.max(np.abs(a - b)) / (np.max(np.abs(b)) + 1e-30))


# ------------------------------------------------------------------ N3 router
def softmax32(logits):
    mx = np.float32(max(logits))
    e = [np.float32(math.exp(float(np.float32(x) - mx))) if not M.get("exp_fn") else np.float32(M["exp_fn"](float(np.float32(x) - mx))) for x in logits]
    s = np.float32(0)
    for x in e:
        s = np.float32(s + x)
    return [np.float32(x / s) for x in e]


def route(logits, k=10):
    p = softmax32(logits)
    if M.get("tie_high"):
        order = sorted(range(len(p)), key=lambda i: (-float(p[i]), -i))
    else:
        order = sorted(range(len(p)), key=lambda i: (-float(p[i]), i))
    top = order[:k]
    s = np.float32(0)
    for i in top:
        s = np.float32(s + p[i])
    w = [np.float32(p[i] / s) for i in top] if not M.get("no_renorm") else [p[i] for i in top]
    return top, w


# ------------------------------------------------------------------ N4 exp LUT
_LUT = None


def exp_lut(x, bits=8, linear=True):
    global _LUT
    n = 1 << bits
    if _LUT is None or len(_LUT) != n + 1:
        _LUT = [np.float32(2.0 ** (i / n)) for i in range(n + 1)]
    y = float(np.float32(x) * np.float32(1.4426950408889634))
    fl = math.floor(y)
    f = y - fl
    i = int(f * n)
    fr = np.float32(f * n - i)
    if not linear or M.get("lut_nearest"):
        v = _LUT[i]
    else:
        v = np.float32(_LUT[i] + np.float32(_LUT[i + 1] - _LUT[i]) * fr)
    return float(v) * 2.0 ** fl


def lut_err(lo, hi, npts, seed=SEED):
    rng = random.Random(seed)
    worst = 0.0
    for _ in range(npts):
        x = rng.uniform(lo, hi)
        ex = math.exp(x)
        worst = max(worst, abs(exp_lut(x) - ex) / ex)
    return worst


# ------------------------------------------------------------------ N5 synthetic weight formats
def fmt_error(vals, kind):
    """relative RMSE of block-32 quantisation. kind: fp4_e8m0, fp4_bf16, int4_bf16."""
    num = den = 0.0
    for b in range(0, len(vals), BLK):
        blk = vals[b:b + BLK]
        amax = max(abs(x) for x in blk)
        if amax == 0:
            continue
        if kind == "fp4_e8m0":
            s = 2.0 ** ceil_log2_ratio(Fraction(amax), 6)
            deq = [float(decode_e2m1(encode_e2m1_R(Fraction(x / s)))) * s for x in blk]
        elif kind == "fp4_bf16":
            s = bf16_round(amax / 6)
            deq = [float(decode_e2m1(encode_e2m1_R(Fraction(x / s)))) * s for x in blk]
        else:
            s = bf16_round(amax / 7)
            deq = [max(-7, min(7, round(x / s))) * s for x in blk]
        num += sum((a - c) ** 2 for a, c in zip(blk, deq))
        den += sum(a * a for a in blk)
    return math.sqrt(num / den)


# ------------------------------------------------------------------ report / checks
def gemv_cases(nrow=6, K=512):
    rng = random.Random(SEED)
    return [(rand_bf16(rng, K, heavy=(r % 2 == 1)), rand_bf16(rng, K, scale=0.05, heavy=(r % 3 == 0))) for r in range(nrow)]


def report():
    print("== N1 format cross-check and GEMV (K=512, 6 rows; independent R vs X)")
    cases = gemv_cases()
    bad = sum(gemv_row(x, w, "exact") != gemv_row_X(x, w) for x, w in cases)
    print(f"  R(exact) vs X: mismatches {bad}/{len(cases)}")
    K = 8192
    rng = random.Random(SEED + 1)
    mism = 0
    worst = worst32 = 0.0
    nrow = 24
    for _ in range(nrow):
        x, w = rand_bf16(rng, K), rand_bf16(rng, K, scale=0.05)
        a, b = gemv_row(x, w, "exact"), gemv_row(x, w, "seq32")
        mism += a != b
        worst = max(worst, abs(a - b) / (abs(a) + 1e-30))
        a32, b32 = gemv_row(x, w, "exact", rnd=False), gemv_row(x, w, "seq32", rnd=False)
        worst32 = max(worst32, abs(a32 - b32) / (abs(a32) + 1e-30))
    print(f"  K=8192, {nrow} rows: seq32 vs exact differ in BF16 for {mism} rows (worst rel diff {worst:.2e}); before the BF16 rounding the worst rel diff is {worst32:.2e} (256 blocks, 2^-24 = 6.0e-08)")
    print("== N1b E4M3 weight scale + tensor FP32 scale (v0.2)")
    print(f"  integer bound: 32 * max|E4M3*2^9| * max|E2M1*2| * 15 = {e4m3_int_bound():,} < 2^31 = {2 ** 31:,}")
    rng = random.Random(SEED + 2)
    Kb = 512
    rows_w = [rand_bf16(rng, Kb, scale=0.002, heavy=True) for _ in range(6)]
    xs_ = [rand_bf16(rng, Kb) for _ in range(6)]
    st = rows_tensor_scale(rows_w)
    mism = sum(gemv_row_e4m3(x_, w_, st, "exact")[0] != gemv_row_e4m3_X(x_, w_, st) for x_, w_ in zip(xs_, rows_w))
    print(f"  R(exact) vs independent X: mismatches {mism}/6")
    print("== N2 gated delta rule, T=256, dk=dv=128 (synthetic q,k,v; A from the init range, dt_bias=1)")
    q, k, v, g, beta, A = gdn_inputs(256)
    oX, SX = gdn_X(q, k, v, g, beta)
    print(f"  A={A:.3f}")
    for fmt in ("fp32", "fp16", "bf16"):
        oR, SR = gdn_R(q, k, v, g, beta, fmt)
        print(f"  state {fmt}: max rel output error vs float64 {rel_err(oR, oX):.3e}, state {rel_err(SR, SX):.3e}")
    oL, _ = gdn_R(q, k, v, g, beta, "fp32", exp_fn=exp_lut)
    print(f"  fp32 state with the LUT exp for the decay: max rel output error vs float64 {rel_err(oL, oX):.3e}")
    print("== N3 router")
    rng = random.Random(SEED)
    lg = [rng.gauss(0, 2) for _ in range(512)]
    top, w = route(lg)
    print(f"  top10 {top}, weights sum {float(sum(w)):.7f}")
    M["exp_fn"] = exp_lut
    topL, _ = route(lg)
    M.clear()
    print(f"  top10 with the LUT exp in the softmax is identical: {topL == top}")
    print("== N4 exp LUT (256 entries, linear interpolation)")
    for lo, hi in ((-30, 0), (-1, 1), (0, 10)):
        print(f"  x in [{lo},{hi}]: max rel error {lut_err(lo, hi, 4000):.3e}")
    print("== N5 synthetic weight formats (block 32, relative RMSE; NOT model accuracy)")
    rng = random.Random(SEED)
    gauss = [rng.gauss(0, 1) for _ in range(32 * 400)]
    heavy = [rng.gauss(0, 1) / math.sqrt(max(rng.gammavariate(2, 0.5), 1e-3)) for _ in range(32 * 400)]
    for name, vals in (("gaussian", gauss), ("heavy tail (student-t df=4)", heavy)):
        print(f"  {name}: " + ", ".join(f"{kd}={fmt_error(vals, kd):.4f}" for kd in ("fp4_e8m0", "fp4_bf16", "int4_bf16")))


PIN = {}


def run_checks(**mut):
    M.clear()
    M.update(mut)
    rng = random.Random(SEED)
    # N1 formats: R vs X on random, midpoints and ties, plus saturation
    pts = [Fraction(rng.uniform(-600, 600)) for _ in range(300)]
    for c in range(0x7F):
        a, b = decode_e4m3(c), decode_e4m3(c + 1) if c + 1 < 0x7F else decode_e4m3(c)
        pts += [(a + b) / 2, a, a + (b - a) / 3]
    for p in pts:
        assert encode_e4m3_R(p) == encode_e4m3_X(p), f"N1 e4m3 R!=X at {float(p)}: {encode_e4m3_R(p)} vs {encode_e4m3_X(p)}"
    pts4 = [Fraction(rng.uniform(-8, 8)) for _ in range(300)]
    for c in range(7):
        a, b = E2M1_VALS[c], E2M1_VALS[c + 1]
        pts4 += [(a + b) / 2, -(a + b) / 2]
    pts4 += [Fraction(6), Fraction(7), Fraction(100), Fraction(-100)]
    for p in pts4:
        assert encode_e2m1_R(p) == encode_e2m1_X(p), f"N1 e2m1 R!=X at {float(p)}"
    assert decode_e4m3(encode_e4m3_R(Fraction(1000))) == 448, "N1 saturation to 448"
    # N1 block quant: zero block, floor, no clipping
    e, codes = quant_block([Fraction(0)] * 32, "e4m3")
    assert all(c == 0 for c in codes), "N1 zero block"
    big = [Fraction(448 * 2 ** 5)] + [Fraction(1)] * 31
    e, codes = quant_block(big, "e4m3")
    assert decode_e4m3(codes[0]) * Fraction(2) ** e == big[0], "N1 scale covers the range without clipping"
    # N1 GEMV: R(exact) must equal independent X
    for x, w in gemv_cases(4):
        assert gemv_row(x, w, "exact") == gemv_row_X(x, w), "N1 gemv R != X"
    # N1 integer exactness bound
    assert 229376 * 12 * 32 < 2 ** 31, "N1 block dot fits int32"
    # N1b E4M3 weight scale
    assert e4m3_int_bound() < 2 ** 31, "N1b integer bound"
    rng2 = random.Random(SEED + 2)
    rows_w = [rand_bf16(rng2, 256, scale=0.002, heavy=(r % 2 == 0)) for r in range(4)]
    rows_x = [rand_bf16(rng2, 256) for _ in range(4)]
    rows_w[3] = rows_w[3][:32] + [Fraction(0)] * 32 + rows_w[3][64:]       # an all-zero block
    rows_w[1] = rows_w[1][:32] + [Fraction(bf16_round(1e-8 * (1 + i % 3))) for i in range(32)] + rows_w[1][64:]   # block far below the tensor maximum: scale code 0 without the clamp
    st = rows_tensor_scale(rows_w)
    ref_dots = [float(sum(a * b for a, b in zip(x_, w_))) for x_, w_ in zip(rows_x, rows_w)]
    for x_, w_, rd in zip(rows_x, rows_w, ref_dots):
        o, im = gemv_row_e4m3(x_, w_, st, "exact")
        assert o == gemv_row_e4m3_X(x_, w_, st), "N1b gemv R != X"
        nrm = math.sqrt(float(sum((a * b) ** 2 for a, b in zip(x_, w_)))) + 1e-30
        assert abs(o - rd) / nrm < 0.3, f"N1b output far from the unquantised dot: {o} vs {rd}"
        o2, _ = gemv_row_e4m3(x_, w_, st, "seq32")
        assert abs(o2 - o) / (abs(o) + 1e-30) < 1e-2, "N1b seq32 vs exact"
    # scalar policy dequantisation equals the vectorised quantiser of qwen38_weight_format_real (same scale rule, fp32 tensor scale)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # python -I does not add the script folder
    import qwen38_weight_format_real as wf
    wmat = np.array([[float(v) for v in r] for r in rows_w[:3]], dtype=np.float32)
    vec = wf.dequant(wmat, "fp4_e4m3_32", st_fp32=True)
    st3 = rows_tensor_scale(rows_w[:3])
    for ri in range(3):
        for b in range(0, 256, BLK):
            cw, wc = quant_block_w_e4m3(rows_w[ri][b:b + BLK], st3)
            sc = decode_e4m3(cw & 0x7F) * Fraction(st3)
            got = [float(decode_e2m1(c) * sc) for c in wc]
            assert got == list(vec[ri, b:b + BLK]), f"N1b scalar vs vectorised dequantisation, row {ri} block {b}"
    # N2
    q, k, v, g, beta, A = gdn_inputs(24)
    oX, SX = gdn_X(q, k, v, g, beta)
    oR, SR = gdn_R(q, k, v, g, beta, "fp32")
    e32 = rel_err(oR, oX)
    assert e32 < 2e-5, f"N2 fp32 reference vs float64 matrix form: {e32:.2e}"
    q2, k2, v2, g2, b2, _ = gdn_inputs(256)
    oX2, _ = gdn_X(q2, k2, v2, g2, b2)
    errs = {f: rel_err(gdn_R(q2, k2, v2, g2, b2, f)[0], oX2) for f in ("fp32", "fp16", "bf16")}
    assert errs["fp32"] < 2e-5, f"N2 drift fp32 {errs['fp32']:.2e}"
    assert errs["bf16"] > 20 * errs["fp32"] and errs["fp16"] > 4 * errs["fp32"], f"N2 state format ordering {errs}"
    # N3
    lg = [0.0] * 512
    lg[7] = lg[3] = lg[300] = 5.0                         # exact ties
    for i in range(20, 27):
        lg[i] = 4.0
    top, w = route(lg)
    assert top[:3] == [3, 7, 300] and top[3:] == list(range(20, 27)), f"N3 tie order {top}"
    assert abs(float(sum(w)) - 1.0) < 2e-7, f"N3 renormalised sum {float(sum(w))}"
    # N4
    le = lut_err(-30, 10, 3000)
    assert le < 5e-6, f"N4 LUT error {le:.2e}"             # dominated by the FP32 rounding of x*log2(e) at large |x|, interpolation alone is ~1e-6
    oL, _ = gdn_R(q2, k2, v2, g2, b2, "fp32", exp_fn=exp_lut)
    assert rel_err(oL, oX2) < 3e-5, f"N4 LUT decay effect on the GDN output {rel_err(oL, oX2):.2e}"
    return dict(errs=errs, lut=le)


def self_check():
    r = run_checks()
    print(f"regression checks N1-N4 OK (state drift fp32/fp16/bf16 = {r['errs']['fp32']:.2e}/{r['errs']['fp16']:.2e}/{r['errs']['bf16']:.2e}, LUT {r['lut']:.2e})")
    muts = [("N1 E2M1 ties rounded up instead of to even", dict(half_up=True)),
            ("N1 E4M3 saturation removed", dict(no_saturate=True)),
            ("N1 weight scale omitted", dict(no_wscale=True)),
            ("N1 activation scale exponent one too small (clipping)", dict(floor_scale=True)),
            ("N1b E4M3 scale code truncated instead of rounded", dict(e4m3_floor_code=True)),
            ("N1b tensor FP32 scale not applied", dict(no_tensor_scale=True)),
            ("N1b wrong significand in the block term", dict(wrong_mantissa=True)),
            ("N1b zero-scale clamp removed", dict(no_min_clamp=True)),
            ("N2 decay applied after kv read", dict(decay_after=True)),
            ("N2 beta ignored", dict(no_beta=True)),
            ("N2 q scale 1/sqrt(dk) missing", dict(no_qscale=True)),
            ("N2 l2 norm missing", dict(no_l2=True)),
            ("N3 ties go to the highest index", dict(tie_high=True)),
            ("N3 renormalisation skipped", dict(no_renorm=True)),
            ("N4 LUT without interpolation", dict(lut_nearest=True))]
    bad = 0
    for label, kw in muts:
        try:
            run_checks(**kw)
        except AssertionError as e:
            print(f"  mutation DETECTED  {label}: {str(e)[:70]}")
        else:
            print(f"  mutation MISSED    {label}")
            bad += 1
    M.clear()
    assert bad == 0, f"{bad} mutation(s) missed"
    print(f"mutations detected all ({len(muts)})")


def real_rows(data, nrows=3, seed=SEED + 5):
    """E8M0 vs E4M3 weight scale end to end on rows of the REAL layer-0 expert tensors (E64 download, kept outside the repository).
    Rows are drawn from rows with amax > 1e-4: in layer 0 most gate_up rows are almost zero (see the counts printed).
    Only the exact integer bound, R vs the independent X and the accumulation order are reported: the error of a few single dot
    products is dominated by random cancellation, so format accuracy is NOT compared here (see E64, whole tensors)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import qwen38_weight_format_real as wf
    rng = random.Random(seed)
    print("== N1b on real weights (layer 0 expert 0): exact integer bound, R vs independent X, accumulation order")
    for tag, shape in (("gate_up", (4096, 8192)), ("down", (8192, 2048))):
        w = wf.load_bf16(f"{data}/layer0_{tag}_expert0.bf16", shape)
        ra = np.abs(w).max(axis=1)
        alive = [int(i) for i in np.where(ra > 1e-4)[0]]
        st = tensor_scale(Fraction(float(np.abs(w).max())))
        K = shape[1]
        rows = rng.sample(alive, nrows)
        imax_all, mism, mism_seq = 0, 0, 0
        for r in rows:
            wr = [Fraction(float(v)) for v in w[r]]
            x = rand_bf16(rng, K)
            o4, im = gemv_row_e4m3(x, wr, st, "exact")
            o4s, _ = gemv_row_e4m3(x, wr, st, "seq32")
            imax_all = max(imax_all, im)
            mism += o4 != gemv_row_e4m3_X(x, wr, st)
            mism_seq += o4s != o4
        print(f"  {tag} K={K}: rows with amax<1e-4: {int((ra <= 1e-4).sum())}/{shape[0]} (sampled {nrows} of the rest); max |block integer term| {imax_all:,} "
              f"(< 2^31: {imax_all < 2 ** 31}); R vs X mismatches {mism}/{nrows}; seq32 vs exact BF16 differ {mism_seq}/{nrows}")


def real_range_scan(data):
    """dynamic range of the E4M3 block scale + tensor scale on the real tensors, and how many rows are almost zero."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import qwen38_weight_format_real as wf
    print("== N1b dynamic range on the 6 real tensors (layer 0): min E4M3 block scale = 2^-9 * st; blocks whose scale code would be 0 are clamped")
    for tag, shape in (("gate_up", (4096, 8192)), ("down", (8192, 2048))):
        for e in (0, 256, 511):
            w = wf.load_bf16(f"{data}/layer0_{tag}_expert{e}.bf16", shape).astype(np.float64)
            amax_t = np.abs(w).max()
            st = amax_t / (6 * E4M3_MAX)
            ra = np.abs(w).max(axis=1)
            b = w.reshape(shape[0], shape[1] // BLK, BLK)
            ba = np.abs(b).max(axis=2)
            clamp = (ba / 6 / st) < 2.0 ** -10
            en = float(((b ** 2).sum(axis=2)[clamp]).sum() / (w ** 2).sum())
            print(f"  {tag} e{e}: tensor amax {amax_t:.3e}, min block scale {2.0 ** -9 * st:.2e}; rows amax<1e-6: {int((ra < 1e-6).sum())}/{shape[0]}, <1e-8: {int((ra < 1e-8).sum())}; "
                  f"clamped blocks {clamp.mean():.2%}, their share of the weight energy {en:.1e}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--data", help="directory with the real layer-0 expert tensors of E64 (optional)")
    a = ap.parse_args()
    (self_check if a.check else report)()
    if a.data and not a.check:
        real_range_scan(a.data)
        real_rows(a.data)


if __name__ == "__main__":
    sys.exit(main())
