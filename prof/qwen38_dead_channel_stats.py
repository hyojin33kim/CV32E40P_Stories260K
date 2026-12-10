#!/usr/bin/env python3
"""Statistics of almost-zero ("dead") intermediate channels of Qwen3.8 experts from sampled row maxima (see fetch_qwen38_rowmax.py).

A channel j is dead when BOTH its gate row (j) and its up row (2048 + j) have a maximum below THR (default 1e-6). The sampled rows are 8 runs of 8
consecutive channels per expert (64 channels), 4 experts for each of 20 layers. Dead channels were scattered, not clustered, in the three fully
downloaded experts of E66 (lag-1 autocorrelation about 0), so runs of 8 are treated as nearly independent samples.
Reported: per layer fraction (mean of its experts), distribution over experts, overall mean with a standard error over experts, gate/up agreement,
threshold sensitivity, and an UPPER BOUND on the fraction of expert bytes that would be skipped if down_proj columns of dead channels were skipped too
(the down_proj columns were checked only for 6 experts in E66 and are NOT sampled here).
usage: python3 -I qwen38_dead_channel_stats.py ROWMAX.json [--thr 1e-6]      report
       python3 -I qwen38_dead_channel_stats.py --check                        synthetic fixtures + mutations (no data needed)
"""
import argparse
import json
import math
import os
import sys

M = {}
THR = 1e-6


def dead_flags(e, thr):
    """list of (channel, dead) for the sampled channels of one expert record."""
    out = []
    for k in sorted(e["gate"], key=int):
        g = e["gate"][k]
        u = e["up"][k]                               # the up row of channel j is stored under the same key j (rows 2048 + j in the tensor)
        if M.get("or_rule"):
            d = g < thr or u < thr
        elif M.get("gate_only"):
            d = g < thr
        else:
            d = g < thr and u < thr
        out.append((int(k), d))
    return out


def per_expert(data, thr):
    res = []
    for e in data["experts"]:
        fl = dead_flags(e, thr)
        n = len(fl)
        xor = sum((e["gate"][str(k)] < thr) != (e["up"][str(k)] < thr) for k, _ in fl)
        res.append(dict(layer=e["layer"], expert=e["expert"], n=n, dead=sum(d for _, d in fl) / n, xor=xor))
    return res


def mean(x):
    return sum(x) / len(x)


def summarise(data, thr=THR, quiet=False):
    rows = per_expert(data, thr)
    layers = sorted({r["layer"] for r in rows})
    per_layer = {L: mean([r["dead"] for r in rows if r["layer"] == L]) for L in layers}
    fr = [r["dead"] for r in rows]
    m = mean(fr)
    sd = math.sqrt(sum((x - m) ** 2 for x in fr) / (len(fr) - 1))
    se = sd / math.sqrt(len(fr))
    bins = [(0, 0.0), (0.0, 0.05), (0.05, 0.25), (0.25, 0.5), (0.5, 0.75), (0.75, 1.01)]
    hist = []
    for lo, hi in bins:
        if lo == 0 and hi == 0.0:
            hist.append(("exactly 0", sum(x == 0 for x in fr)))
        else:
            hist.append((f"[{lo:.2f},{min(hi, 1):.2f})", sum(lo < x < hi or (x == lo and lo > 0) for x in fr)))
    out = dict(rows=rows, per_layer=per_layer, mean=m, sd=sd, se=se, hist=hist, n_experts=len(rows),
               xor=sum(r["xor"] for r in rows), n_channels=sum(r["n"] for r in rows))
    if not quiet:
        print(f"== dead channel statistics (threshold {thr:g}; {out['n_experts']} experts, {out['n_channels']} sampled channels)")
        print("   per layer (mean of the sampled experts): " + ", ".join(f"L{L}:{v:.0%}" for L, v in per_layer.items()))
        print(f"   over experts: mean {m:.1%}, sd {sd:.1%}, standard error {se:.1%} (experts treated as independent), min {min(fr):.1%}, max {max(fr):.1%}")
        print("   distribution of the per-expert fraction: " + ", ".join(f"{k}: {v}" for k, v in hist))
        full = [(r["layer"], r["expert"]) for r in rows if r["dead"] >= 0.999]
        heavy = [(r["layer"], r["expert"], round(r["dead"], 2)) for r in rows if 0.5 <= r["dead"] < 0.999]
        print(f"   experts with ALL sampled channels dead ({len(full)}): {full}")
        print(f"   experts with 50% to <100% dead ({len(heavy)}): {heavy}")
        print(f"   gate/up disagreement: {out['xor']} of {out['n_channels']} sampled channels have exactly one of the two rows below the threshold")
        print(f"   UPPER BOUND on skipped expert bytes if dead channels are skipped in gate, up AND down_proj: {m:.1%} (mean over sampled experts, uniform weight; down_proj not sampled)")
    return out


def report(path, thr):
    data = json.load(open(path))
    print(f"input: {os.path.basename(path)}; repo commit recorded: {data['meta'].get('repo_commit')}; bytes downloaded: {data['meta'].get('bytes'):,}")
    s = summarise(data, thr)
    print("== threshold sensitivity (overall mean of the per-expert fractions)")
    for t in (1e-8, 1e-7, 1e-6, 1e-5, 1e-4, 1e-3):
        print(f"   threshold {t:g}: {summarise(data, t, quiet=True)['mean']:.1%}")
    # by depth: first / middle / last third of the sampled layers
    layers = sorted(s["per_layer"])
    thirds = [layers[:7], layers[7:14], layers[14:]]
    print("== by depth: " + ", ".join(f"layers {t[0]}-{t[-1]}: {mean([s['per_layer'][L] for L in t]):.1%}" for t in thirds if t))
    return s


def verify_fetch(path, full_dir):
    """compare sampled row maxima with the same rows of a fully downloaded gate_up_proj tensor (layer{L}_gate_up_expert{E}.bf16 in full_dir)."""
    import numpy as np
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import qwen38_weight_format_real as wf
    data = json.load(open(path))
    bad = n = 0
    for e in data["experts"]:
        full = wf.load_bf16(f"{full_dir}/layer{e['layer']}_gate_up_expert{e['expert']}.bf16", (4096, 8192))
        ra = np.abs(full).max(axis=1)
        for half, off in (("gate", 0), ("up", 2048)):
            for k, v in e[half].items():
                n += 1
                bad += float(ra[off + int(k)]) != v
        print(f"   layer {e['layer']} expert {e['expert']}: compared against the full tensor")
    print(f"== fetch verification: {n} sampled rows compared, {bad} mismatches")
    assert bad == 0, "sampled row maxima differ from the full tensor"


def fixture(frac_dead, gate_only=0, up_only=0, n=64, layer=1, expert=0):
    gate, up = {}, {}
    nd, ng, nu = round(frac_dead * n), gate_only, up_only
    for j in range(n):
        if j < nd:
            gate[str(j)], up[str(j)] = 1e-9, 1e-9
        elif j < nd + ng:
            gate[str(j)], up[str(j)] = 1e-9, 1e-2
        elif j < nd + ng + nu:
            gate[str(j)], up[str(j)] = 1e-2, 1e-9
        else:
            gate[str(j)], up[str(j)] = 1e-2, 1e-2
    return dict(layer=layer, expert=expert, gate=gate, up=up)


def run_checks(**mut):
    M.clear()
    M.update(mut)
    # S1 known fractions: 25% dead, plus 8 gate-only and 8 up-only channels that are NOT dead
    d = dict(meta={}, experts=[fixture(0.25, 8, 8), fixture(0.5, 0, 0, layer=1, expert=1), fixture(0.0, 4, 4, layer=2, expert=0), fixture(1.0, 0, 0, layer=2, expert=1)])
    s = summarise(d, quiet=True)
    got = [r["dead"] for r in s["rows"]]
    assert got == [0.25, 0.5, 0.0, 1.0], f"S1 per-expert fractions {got}"
    assert abs(s["mean"] - 0.4375) < 1e-12, f"S1 mean {s['mean']}"
    assert s["per_layer"] == {1: 0.375, 2: 0.5}, f"S2 per layer {s['per_layer']}"
    assert s["xor"] == 8 + 8 + 4 + 4, f"S3 gate/up disagreement {s['xor']}"
    # S4 threshold semantics: a value exactly at the threshold is not dead; below is
    e = fixture(0.0)
    e["gate"]["0"], e["up"]["0"] = 1e-6, 1e-9
    assert dead_flags(e, 1e-6)[0] == (0, False), "S4 value equal to the threshold must not count as dead"
    e["gate"]["0"] = 9.99e-7
    assert dead_flags(e, 1e-6)[0] == (0, True), "S4 below the threshold is dead"
    # S5 standard error on a hand-computed case: fractions 0.25 and 0.5 -> mean 0.375, sample sd = sqrt(2 * 0.125^2 / 1) = 0.176777, se = sd / sqrt(2) = 0.125
    d2 = dict(meta={}, experts=[fixture(0.25, layer=1, expert=0, n=64), fixture(0.5, layer=1, expert=1, n=64)])
    s2 = summarise(d2, quiet=True)
    assert abs(s2["sd"] - math.sqrt(2 * 0.125 ** 2)) < 1e-12 and abs(s2["se"] - 0.125) < 1e-12, f"S5 sd/se {s2['sd']} {s2['se']}"
    return s


def self_check():
    run_checks()
    print("regression checks S1-S5 OK")
    muts = [("dead if EITHER row is small (OR rule)", dict(or_rule=True)), ("only the gate row is used", dict(gate_only=True))]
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
    ap.add_argument("path", nargs="?")
    ap.add_argument("--thr", type=float, default=THR)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--verify-full-dir", help="directory with fully downloaded layer{L}_gate_up_expert{E}.bf16 files to compare the sample against")
    a = ap.parse_args()
    if a.verify_full_dir:
        verify_fetch(a.path, a.verify_full_dir)
    elif a.check:
        self_check()
    elif a.path:
        report(a.path, a.thr)
    else:
        ap.error("give ROWMAX.json or --check")


if __name__ == "__main__":
    sys.exit(main())
