#!/usr/bin/env python3
"""Held-out calibration of the bandwidth-only tile-model structure on Stories260K (see
docs/QWEN38_CALIBRATION_PREREG.md, committed before this script). Theory vs measured cycles; nothing new is run.

Model M0: cycles(c) = k * (W_bytes + KV_bytes(c)); k fitted on ctx1 only; ctx128 / ctx512 predicted blind.
Pass line (pre-registered, fixed): both |pred-meas|/meas <= 10%.
Also prints the stage decomposition (from prof/ddr_full_d2/summary.json) that explains where the miss sits.
usage: python3 -I qwen38_calibration.py [--repo-root DIR] [--check]
  --check  : pin the numbers against hand-derived values and prove the check fails under faults.
"""
import argparse
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MEASURED_HANDOFF = {1: 184546, 128: 502958, 512: 1474429}   # handoff values; asserted against summary.json
PASS_REL = 0.10
FP_BYTES = 4


def read_header(path):
    with open(path, "rb") as f:
        dim, hid, nl, nh, nkv, vocab, seq = struct.unpack("7i", f.read(28))
    return dict(dim=dim, hidden=hid, layers=nl, heads=nh, kv_heads=nkv, vocab=abs(vocab), seq=seq,
                shared_cls=vocab > 0)


def weight_bytes(h, wbytes=FP_BYTES):
    hs = h["dim"] // h["heads"]
    kv = h["dim"] * h["kv_heads"] // h["heads"]
    per_layer = (h["dim"] * h["heads"] * hs + 2 * h["dim"] * kv + h["heads"] * hs * h["dim"]
                 + 3 * h["dim"] * h["hidden"])
    cls = h["vocab"] * h["dim"]                      # shared classifier counted once as the lm_head matmul
    return (h["layers"] * per_layer + cls) * wbytes


def kv_bytes(h, ctx, kvbytes=FP_BYTES):
    kv = h["dim"] * h["kv_heads"] // h["heads"]
    return ctx * 2 * h["layers"] * kv * kvbytes


def load_measured(root):
    with open(os.path.join(root, "prof", "ddr_full_d2", "summary.json"), encoding="utf-8") as f:
        d = json.load(f)
    meas = {int(c): d[c]["fw_measured_cycles"] for c in ("1", "128", "512")}
    assert meas == MEASURED_HANDOFF, f"summary.json {meas} != handoff {MEASURED_HANDOFF}"
    return meas, d


def predict(h, meas, fit_ctx=1, wbytes=FP_BYTES, kvbytes=FP_BYTES):
    W = weight_bytes(h, wbytes)
    k = meas[fit_ctx] / (W + kv_bytes(h, fit_ctx, kvbytes))
    return {c: k * (W + kv_bytes(h, c, kvbytes)) for c in (1, 128, 512)}, k


def verdict(pred, meas):
    errs = {c: (pred[c] - meas[c]) / meas[c] for c in (128, 512)}
    return errs, all(abs(e) <= PASS_REL for e in errs.values())


def decomposition(d, c):
    r = d[str(c)]["regions"]
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-root", default=ROOT)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    h = read_header(os.path.join(a.repo_root, "stories260K.bin"))
    meas, summ = load_measured(a.repo_root)
    print("header:", h)
    W = weight_bytes(h)
    print(f"W_bytes (fp32 matmul weights) = {W:,} B; KV_bytes(c) = {kv_bytes(h, 1):,} B x c")
    pred, k = predict(h, meas)
    errs, ok = verdict(pred, meas)
    print(f"k = {k:.6f} cycles/byte (fitted on ctx1 only)")
    for c in (1, 128, 512):
        e = "" if c == 1 else f"  err {100*errs[c]:+.1f}%"
        print(f"ctx{c:<4d} measured {meas[c]:>10,}  M0 {pred[c]:>12,.0f}{e}")
    print("PRE-REGISTERED VERDICT:", "PASS" if ok else "FAIL (|err| > 10% on at least one held-out point)")
    print("\nunexplained cycles vs M0 and stage split (measured, ddr_full_d2):")
    for c in (128, 512):
        un = meas[c] - pred[c]
        reg = decomposition(summ, c)
        r1 = decomposition(summ, 1)
        grow = {n: reg[n]["cycles"] - r1[n]["cycles"] for n in reg if isinstance(reg[n], dict) and "cycles" in reg[n]}
        top = sorted(grow.items(), key=lambda kv: -kv[1])[:4]
        tot = sum(v for _, v in grow.items())
        print(f"ctx{c}: unexplained {un:,.0f}; growth vs ctx1 by region: " +
              ", ".join(f"{n} +{v:,} ({100*v/tot:.0f}%)" for n, v in top))
    if a.check:
        return self_check(a.repo_root, h, meas)
    return 0


def self_check(root, h, meas):
    # Hand-derived anchors (independent arithmetic, see PREREG): W=1,037,312 B (259,328 params x 4), KV=1280 B x c
    assert h == dict(dim=64, hidden=172, layers=5, heads=8, kv_heads=4, vocab=512, seq=512, shared_cls=True)
    assert weight_bytes(h) == 259328 * 4
    assert kv_bytes(h, 7) == 7 * 1280
    pred, _ = predict(h, meas)
    assert round(pred[128]) == 213431 and round(pred[512]) == 300769, (pred[128], pred[512])
    assert not verdict(pred, meas)[1]
    print("\nself-check OK: header, W, KV, predictions pinned; verdict FAIL as pinned")

    def must_differ(name, fn):
        try:
            fn()
        except AssertionError:
            print(f"  mutation DETECTED  {name}")
            return True
        print(f"  mutation MISSED    {name}")
        return False
    res = [
        must_differ("dim 64 -> 288 (the old unverified value)",
                    lambda: _assert_pinned(dict(h, dim=288), meas)),
        must_differ("weight dtype fp32 -> int8",
                    lambda: _assert_pinned(h, meas, wbytes=1)),
        must_differ("KV dtype fp32 -> fp16",
                    lambda: _assert_pinned(h, meas, kvbytes=2)),
        must_differ("fit on ctx128 instead of ctx1 (leak)",
                    lambda: _assert_pinned(h, meas, fit_ctx=128)),
    ]
    print(f"mutations detected {sum(res)}/{len(res)}")
    return 0 if all(res) else 1


def _assert_pinned(h, meas, **kw):
    pred, _ = predict(h, meas, **kw)
    assert round(pred[128]) == 213431 and round(pred[512]) == 300769, "pinned prediction changed"


if __name__ == "__main__":
    sys.exit(main())
