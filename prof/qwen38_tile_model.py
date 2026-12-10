#!/usr/bin/env python3
"""Theory-level decode tile model for Qwen3.8-2.4T-A95B (NOT measured, NOT calibrated: label "미보정").

Same equations as prof/qwen38_reference_calc.py (the regression target); model constants are read from
config.json and the opmap instead of being hard-coded (lesson R15). Per decode token, batch 1:
  BW_tile     = ports * PORT_BW                         (PORT_BW = 7 Gbps x 64 b = 56 GB/s per port)
  t_expert    = max_tile_load * expert_bytes / BW_tile  (expert parallel: expert id // (E/tiles) -> tile;
                                                         max_tile_load = max #selected experts on one tile)
  t_nonexpert = non_expert_active_bytes_per_layer / (tiles * BW_tile)   (sharded over all tiles)
  t_head      = lm_head_bytes / (tiles * BW_tile)       (once per token)
  t_weights   = L * (t_expert + t_nonexpert) + t_head   (sequential, no overlap: conservative)
  t_comm      = 2 * L * (tiles/2) * t_rs                (dispatch + combine per layer, ring worst case)
  tok/s       = 1 / (t_weights / dram_eff + t_comm)     (DRAM efficiency applies to weight reads only)
Assumptions (all unverified): uniform routing (K of E without replacement), shared expert sharded like
non-expert, payload 16 KB (latency-bound, so no payload term), no compute limit, ideal sharding of every
non-expert tensor over all tiles (open item: GDN key heads 16 / KV heads 4 over 32 tiles).
Optional --state-kv adds the GDN state R/W + KV read bytes listed in the opmap (ideal sharding); they are
NOT in the regression base. MTP is a separate column: a multiplier (1.5-1.8x for accepted length ~2.3),
an ASSUMPTION; the cost of the MTP layer itself is not modelled.
Max-load statistics: Monte Carlo (seeded, as specified) and an exact polynomial-coefficient value
used to cross-check the Monte Carlo error.
usage: python3 -I qwen38_tile_model.py --opmap qwen38_opmap.csv --config qwen38_config.json [--out sweep.csv]
"""
import argparse
import csv
import json
import random
import sys
from math import comb

PORT_BW = 56e9          # bytes/s per weight port
T_RS = 1e-6             # s, ring step latency (planning value)
MTP_MULT = (1.5, 1.8)   # assumed speed-up range from multi-token prediction
PAYLOAD_BYTES = 16 * 1024


def load_model(config_path, opmap_path):
    with open(config_path, encoding="utf-8") as f:
        c = json.load(f)
    m = dict(H=c["hidden_size"], I=c["moe_intermediate_size"], E=c["num_experts"],
             K=c["num_experts_per_tok"], L=c["num_hidden_layers"])
    non_exp = head = state_kv = 0.0
    layers = set()
    with open(opmap_path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            lay = r["layer"]
            if lay.isdigit():
                layers.add(int(lay))
                state_kv += float(r["state_rw_bytes"]) + float(r["kv_read_bytes"])
                if "experts" not in r["op"]:
                    non_exp += float(r["bytes_active"])
            elif lay == "head" and r["op"] == "lm_head":
                head += float(r["bytes_active"])
    assert len(layers) == m["L"], f"opmap has {len(layers)} layers, config {m['L']}"
    m.update(non_exp_layer=non_exp / m["L"], head_bytes=head, state_kv_bytes=state_kv)
    return m


def mc_max_load(E, K, tiles, trials, rng):
    """Monte Carlo: mean over trials of (max experts on one tile), and P(max >= 2).
    One shared RNG is used for tiles 32 then 64 (same draw order as qwen38_reference_calc.py)."""
    per = E // tiles
    tot = collide = 0
    for _ in range(trials):
        cnt = {}
        for e in rng.sample(range(E), K):
            t = e // per
            cnt[t] = cnt.get(t, 0) + 1
        mx = max(cnt.values())
        tot += mx
        collide += mx > 1
    return tot / trials, collide / trials


def exact_max_load(E, K, tiles):
    """Exact: P(max <= m) = [x^K] (sum_{j<=m} C(per,j) x^j)^tiles / C(E,K)."""
    per = E // tiles

    def p_le(m):
        poly = [1] + [0] * K
        base = [comb(per, j) if j <= m else 0 for j in range(K + 1)]
        for _ in range(tiles):
            new = [0] * (K + 1)
            for a, pa in enumerate(poly):
                if pa:
                    for b, pb in enumerate(base):
                        if pb and a + b <= K:
                            new[a + b] += pa * pb
            poly = new
        return poly[K] / comb(E, K)

    cdf = [p_le(m) for m in range(0, K + 1)]
    mean = sum(m * (cdf[m] - (cdf[m - 1] if m else 0)) for m in range(1, K + 1))
    return mean, 1 - cdf[1]


def tok_s(m, tiles, ports, eff, exp_bits, maxload, t_rs=None, state_kv=False):
    t_rs = T_RS if t_rs is None else t_rs
    bw = ports * PORT_BW
    expert_bytes = 3 * m["H"] * m["I"] * exp_bits / 8
    t_exp = maxload * expert_bytes / bw
    t_non = m["non_exp_layer"] / (tiles * bw)
    t_head = m["head_bytes"] / (tiles * bw)
    t_w = m["L"] * (t_exp + t_non) + t_head
    if state_kv:
        t_w += m["state_kv_bytes"] / (tiles * bw)
    t_comm = 2 * m["L"] * (tiles / 2) * t_rs
    return 1.0 / (t_w / eff + t_comm), t_w, t_comm


CASES = [  # (label, tiles, ports, expert_bits)
    ("4-bit 32T 3p (decision)", 32, 3, 4), ("4-bit 32T 2p (fallback)", 32, 2, 4),
    ("4-bit 64T 3p", 64, 3, 4), ("4-bit 64T 2p", 64, 2, 4), ("FP8 64T 2p", 64, 2, 8),
    ("FP8 32T 3p", 32, 3, 8), ("FP8 32T 2p", 32, 2, 8),
]
EFFS = (1.0, 0.75, 0.70)


def sweep(m, trials, seed, state_kv=False, t_rs=None):
    rng = random.Random(seed)
    stats = {t: mc_max_load(m["E"], m["K"], t, trials, rng) for t in (32, 64)}
    rows = []
    for label, tiles, ports, bits in CASES:
        for eff in EFFS:
            v, tw, tc = tok_s(m, tiles, ports, eff, bits, stats[tiles][0], t_rs, state_kv)
            rows.append(dict(case=label, tiles=tiles, ports=ports, expert_bits=bits, dram_eff=eff,
                             t_rs_us=(T_RS if t_rs is None else t_rs) * 1e6, state_kv=int(state_kv),
                             max_load=round(stats[tiles][0], 4), t_weights_ms=round(tw * 1e3, 3),
                             t_comm_ms=round(tc * 1e3, 3), tok_s=round(v, 4),
                             tok_s_mtp_1p5x=round(v * MTP_MULT[0], 4), tok_s_mtp_1p8x=round(v * MTP_MULT[1], 4)))
    return stats, rows


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--opmap", required=True)
    p.add_argument("--config", required=True)
    p.add_argument("--trials", type=int, default=40000)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--out", default=None)
    a = p.parse_args()
    m = load_model(a.config, a.opmap)
    print(f"non-expert active/layer {m['non_exp_layer']/1e6:,.1f} MB, lm_head {m['head_bytes']/1e9:.3f} GB, "
          f"GDN state+KV read/write (ctx in opmap) {m['state_kv_bytes']/1e9:.3f} GB/token (not in base)")
    allrows = []
    stats, rows = sweep(m, a.trials, a.seed)
    allrows += rows
    for t in (32, 64):
        ex = exact_max_load(m["E"], m["K"], t)
        print(f"tiles={t}: MC mean max load {stats[t][0]:.3f} (exact {ex[0]:.4f}), "
              f"P(collision) MC {stats[t][1]:.3f} (exact {ex[1]:.4f})")
    print("\nlabel UNCALIBRATED theory. tok/s @ eff 100/75/70 | MTP 1.5-1.8x (assumed) @70%")
    for label, tiles, ports, bits in CASES:
        r = [x for x in rows if x["case"] == label]
        print(f"{label:26s} {r[0]['tok_s']:6.1f} /{r[1]['tok_s']:6.1f} /{r[2]['tok_s']:6.1f} | "
              f"{r[2]['tok_s_mtp_1p5x']:5.1f}-{r[2]['tok_s_mtp_1p8x']:5.1f}   comm {r[0]['t_comm_ms']:.2f} ms")
    _, rows_s = sweep(m, a.trials, a.seed, state_kv=True)
    allrows += rows_s
    print("\n+GDN state/KV traffic (ideal sharding) @70%:")
    for label, tiles, ports, bits in CASES[:2]:
        r = [x for x in rows_s if x["case"] == label][2]
        print(f"  {label:26s} {r['tok_s']:6.1f} tok/s")
    print("\nt_rs sweep, 4-bit 32T 3p @70% / @100%:")
    for t_rs in (0.5e-6, 1e-6, 2e-6):
        _, rr = sweep(m, a.trials, a.seed, t_rs=t_rs)
        rs = [x for x in rr if x["case"] == CASES[0][0]]
        allrows += [x for x in rr if x["t_rs_us"] != 1.0]
        print(f"  t_rs {t_rs*1e6:.1f} us: {rs[2]['tok_s']:5.1f} / {rs[0]['tok_s']:5.1f} tok/s  (comm {rs[0]['t_comm_ms']:.2f} ms)")
    if a.out:
        with open(a.out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(allrows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(allrows)
        print(f"\nwrote {len(allrows)} rows -> {a.out}")


if __name__ == "__main__":
    sys.exit(main())
