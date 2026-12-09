#!/usr/bin/env python3
"""Reference calculation for the Qwen3.8-2.4T-A95B tile model (regression target for prof/qwen38_tile_model.py).

Theory-level estimate (NOT measured, NOT calibrated). Inputs come from opmap.csv (config2opmap.py).
Model, per decode token, batch 1:
  BW_tile      = weight_ports * 56 GB/s                      (7 Gbps x 64 b per port)
  t_expert     = max_tile_load * expert_bytes / BW_tile       (EP: expert id // (512/tiles) -> tile;
                                                               max_tile_load = max #selected experts on one tile)
  t_nonexpert  = non_expert_active_bytes_per_layer / (tiles * BW_tile)   (sharded over all tiles)
  t_head       = lm_head_bytes / (tiles * BW_tile)            (once per token)
  t_weights    = L * (t_expert + t_nonexpert) + t_head        (sequential: conservative, no overlap)
  t_comm       = 2 * L * (tiles/2) * t_rs                     (dispatch+combine per layer, ring worst case)
  tok/s        = 1 / (t_weights / dram_eff + t_comm)          (DRAM efficiency applies to weight reads only)
Assumptions: uniform routing (10 of 512 without replacement), shared expert sharded like non-expert,
payload 16 KB (latency-bound), no compute limit, MTP not included.
usage: python3 -I reference_calc.py --opmap opmap.csv [--trials 40000] [--seed 1]
"""
import argparse
import csv
import random
import sys

H, I, E, K, L = 8192, 2048, 512, 10, 92
EXPERT_PARAMS = 3 * H * I
PORT_BW = 56e9
T_RS = 1e-6


def load_opmap(path):
    non_exp, head = 0.0, 0.0
    layers = set()
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            lay = r["layer"]
            if lay.isdigit():
                layers.add(int(lay))
                if "experts" not in r["op"]:
                    non_exp += float(r["bytes_active"])
            elif lay == "head" and r["op"] == "lm_head":
                head += float(r["bytes_active"])
    assert len(layers) == L, f"expected {L} layers, got {len(layers)}"
    return non_exp / L, head


def mean_max_load(tiles, trials, rng):
    per = E // tiles
    tot, collide = 0, 0
    for _ in range(trials):
        cnt = {}
        for e in rng.sample(range(E), K):
            t = e // per
            cnt[t] = cnt.get(t, 0) + 1
        m = max(cnt.values())
        tot += m
        collide += m > 1
    return tot / trials, collide / trials


def toks(tiles, ports, eff, exp_bits, nonexp_layer, head_bytes, maxload):
    bw = ports * PORT_BW
    t_exp = maxload * (EXPERT_PARAMS * exp_bits / 8) / bw
    t_non = nonexp_layer / (tiles * bw)
    t_head = head_bytes / (tiles * bw)
    t_w = L * (t_exp + t_non) + t_head
    t_comm = 2 * L * (tiles / 2) * T_RS
    return 1.0 / (t_w / eff + t_comm), t_w, t_comm


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--opmap", required=True)
    p.add_argument("--trials", type=int, default=40000)
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args()
    rng = random.Random(a.seed)
    non_layer, head = load_opmap(a.opmap)
    print(f"non-expert active bytes/layer (opmap bits_other) = {non_layer/1e6:,.1f} MB, lm_head = {head/1e9:,.3f} GB")
    ml = {t: mean_max_load(t, a.trials, rng) for t in (32, 64)}
    for t, (m, c) in ml.items():
        print(f"tiles={t}: mean max tile load = {m:.3f}, P(any tile >=2 experts) = {c:.3f}")
    cases = [
        ("FP8 expert, 64 tiles, 2 ports", 64, 2, 8),
        ("4-bit expert, 64 tiles, 2 ports", 64, 2, 4),
        ("4-bit expert, 64 tiles, 3 ports", 64, 3, 4),
        ("4-bit expert, 32 tiles, 2 ports", 32, 2, 4),
        ("4-bit expert, 32 tiles, 3 ports (decision)", 32, 3, 4),
    ]
    print("\nconfig | tok/s @eff 100% / 75% / 70%  | comm ms")
    for name, tiles, ports, bits in cases:
        row = []
        for eff in (1.0, 0.75, 0.70):
            v, _, tc = toks(tiles, ports, eff, bits, non_layer, head, ml[tiles][0])
            row.append(v)
        print(f"{name:45s} | {row[0]:5.1f} / {row[1]:5.1f} / {row[2]:5.1f} | {tc*1e3:.2f}")


if __name__ == "__main__":
    sys.exit(main())
