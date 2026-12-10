#!/usr/bin/env python3
"""Link payload serialization and hot-expert replication for the Qwen3.8 tile model (theory, nothing measured).

Part D  link payload: the tile model charges 2 * L * hops * t_rs per token (dispatch + combine, `hops` = hops PER PHASE) and
        ignores the 16 KB payload. Three forwarding models, same hop counts (A/B/D bidirectional ring 16, C 3 weight
        ports + 1 unidirectional link 31):
          lump  phase = hops * t_hop                      (the tile model, t_hop = t_rs)
          cut   phase = hops * t_hop + P / BW_link        (cut-through: payload serialised once)
          saf   phase = hops * (t_hop + P / BW_link)      (store-and-forward at every hop)
        P = 16 KB (x4 for a 4-token MTP verify step), BW_link = 56 GB/s (ASSUMED equal to a weight port).
        Break-even t_hop between case C (3 weight + 1 link) and case A (2 weight + 2 links), closed form.
Part E  hot-expert replication: the top-r experts of every layer are copied to ALL tiles (capacity from the tile's DDR
        spare), and a replicated pick is served by the least-loaded tile (the source tile's router decides).
        Mean max tile load under Zipf(s) popularity for clustered / random (16-permutation mean and worst) /
        balanced home placement, and tok/s (32T, 4-bit, 3 ports).
        Capacity: DDR 64e9 B per tile (decimal), 4-bit experts + FP8 everything else, reserve 4e9 B for KV / state /
        buffers (ASSUMED), copies cost 3*H*I/2 B per expert per expert-layer (main layers + the MTP layer).
usage: python3 -I qwen38_link_repl.py [--check]
"""
import argparse
import importlib.util
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TILES, BITS = 32, 4
ML1 = 1.863                       # uniform MC max load (handoff value, same as qwen38_sensitivity.py)
DDR_BYTES, RESERVE_BYTES = 64e9, 4e9
ZIPF = (0.5, 1.0, 1.5)
TRIALS_E, NPERM_E, SEED = 6000, 8, 1
MODES = ("lump", "cut", "saf")
CASES = (("A 2w+2L ring", 2, TILES // 2), ("B 3w+2L ring", 3, TILES // 2),
         ("C 3w+1L unidirectional", 3, TILES - 1), ("D 2w@1.5x+2L ring", 3, TILES // 2))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def setup():
    sens = load(os.path.join(HERE, "qwen38_sensitivity.py"), "sens_l")
    tm, ct, m, cfg, rows = sens.setup()
    return sens, tm, m, cfg, rows


# ------------------------------------------------------------------ Part D
def phase_time(hops, t_hop, payload, bw, mode):
    ser = payload / bw
    if mode == "lump":
        return hops * t_hop
    if mode == "cut":
        return hops * t_hop + ser
    if mode == "saf":
        return hops * (t_hop + ser)
    raise ValueError(mode)


def link_tok(tm, m, eff, mode, t_hop, payload, hop_c=TILES - 1, bw=None, saf_as_cut=False):
    bw = tm.PORT_BW if bw is None else bw
    mode_eff = "cut" if (saf_as_cut and mode == "saf") else mode
    out = {}
    for lab, ports, hops in CASES:
        h = hop_c if lab.startswith("C") else hops
        tw = tm.tok_s(m, TILES, ports, eff, BITS, ML1)[1]
        out[lab] = 1.0 / (tw / eff + 2 * m["L"] * phase_time(h, t_hop, payload, bw, mode_eff))
    return out


def breakeven(tm, m, eff, mode, payload, hop_c=TILES - 1, bw=None):
    """largest t_hop at which C (3 weight + 1 link) is not slower than A (2 weight + 2 links)."""
    bw = tm.PORT_BW if bw is None else bw
    tw2 = tm.tok_s(m, TILES, 2, eff, BITS, ML1)[1]
    tw3 = tm.tok_s(m, TILES, 3, eff, BITS, ML1)[1]
    k = (tw2 - tw3) / (eff * 2 * m["L"])
    dh = hop_c - TILES // 2
    if dh == 0:
        return float("inf")
    return k / dh - (payload / bw if mode == "saf" else 0.0)


# ------------------------------------------------------------------ Part E
def capacity(tm, m, rows, reserve=RESERVE_BYTES):
    exp_params = non_params = 0.0
    n_exp_layers = 0
    for r in rows:
        p = float(r["params_stored"])
        if "experts" in r["op"]:
            exp_params += p
            n_exp_layers += r["op"] == "mlp.experts.gate_up_proj"
        else:
            non_params += p
    tile = (exp_params * BITS / 8 + non_params * 1.0) / TILES
    expert_b = 3 * m["H"] * m["I"] * BITS / 8
    spare = DDR_BYTES - tile - reserve
    r_max = int(spare // (n_exp_layers * expert_b))
    return dict(tile_bytes=tile, spare=spare, expert_bytes=expert_b, n_exp_layers=n_exp_layers, r_max=r_max)


def repl_loads(sens, E, K, tiles, s, r_list, trials, seed, balance=True, ignore_pop=False):
    """mean max tile load for every (placement, r); the same random draws are used for every r."""
    rng = random.Random(seed)
    maps = {k: sens.placement_map(k, E, tiles, random.Random(seed + 7)) for k in ("clustered", "balanced")}
    rmaps = [sens.placement_map("random", E, tiles, random.Random(seed + 100 + i)) for i in range(NPERM_E)]
    lw = [-s * math.log(x + 1) for x in range(E)]
    tot = {(k, r): 0 for k in maps for r in r_list}
    rtot = {(i, r): 0 for i in range(NPERM_E) for r in r_list}

    def maxload(mp, ranks, r):
        cnt = [0] * tiles
        rep = []
        for x in ranks:
            if x < r:
                rep.append(x)
            else:
                cnt[mp[x]] += 1
        for x in rep:
            t = cnt.index(min(cnt)) if balance else mp[x]
            cnt[t] += 1
        return max(cnt)

    for _ in range(trials):
        if s == 0 or ignore_pop:
            ranks = rng.sample(range(E), K)
        else:
            keys = [lw[x] - math.log(-math.log(rng.random() or 1e-300)) for x in range(E)]
            ranks = sens.heapq.nlargest(K, range(E), key=keys.__getitem__)
        for r in r_list:
            for k, mp in maps.items():
                tot[(k, r)] += maxload(mp, ranks, r)
            for i, mp in enumerate(rmaps):
                rtot[(i, r)] += maxload(mp, ranks, r)
    out = {}
    for r in r_list:
        for k in maps:
            out[(k, r)] = tot[(k, r)] / trials
        out[("random", r)] = sum(rtot[(i, r)] for i in range(NPERM_E)) / NPERM_E / trials
        out[("random_worst", r)] = max(rtot[(i, r)] for i in range(NPERM_E)) / trials
    return out


def part_e(sens, tm, m, cap, **kw):
    r_list = sorted({0, 2, 4, 8, cap["r_max"]})
    return r_list, {s: repl_loads(sens, m["E"], m["K"], TILES, s, r_list, TRIALS_E, SEED, **kw) for s in ZIPF}


# ------------------------------------------------------------------ report
def report(sens, tm, m, cfg, rows):
    s_ser = tm.PAYLOAD_BYTES / tm.PORT_BW
    print(f"== Part D link payload (P=16 KB, serialisation {s_ser * 1e6:.3f} us/hop at 56 GB/s; hops per phase: ring 16, 3+1 unidirectional 31)")
    for payload, tag in ((tm.PAYLOAD_BYTES, "16 KB"), (4 * tm.PAYLOAD_BYTES, "64 KB (4-token MTP verify)")):
        for t_hop in (0.1e-6, 0.5e-6, 1e-6):
            for eff in (0.7, 1.0):
                parts = []
                for mode in MODES:
                    r = link_tok(tm, m, eff, mode, t_hop, payload)
                    parts.append(f"{mode}: " + " ".join(f"{k.split()[0]}={v:5.2f}" for k, v in r.items()))
                print(f"  P={tag:<26} t_hop={t_hop * 1e6:3.1f}us eff={eff:.1f} | " + " | ".join(parts))
    for eff in (0.7, 1.0):
        be = {mode: breakeven(tm, m, eff, mode, tm.PAYLOAD_BYTES) for mode in MODES}
        print(f"  break-even t_hop (3+1 uni <= 2+2), eff={eff:.1f}, P=16 KB: " + ", ".join(f"{k}={v * 1e6:.2f}us" for k, v in be.items()))
    cap = capacity(tm, m, rows)
    print(f"== Part E replication (DDR {DDR_BYTES / 1e9:.0f} GB, reserve {RESERVE_BYTES / 1e9:.0f} GB: tile weights {cap['tile_bytes'] / 1e9:.2f} GB, "
          f"spare {cap['spare'] / 1e9:.2f} GB, expert {cap['expert_bytes'] / 1e6:.2f} MB x {cap['n_exp_layers']} expert layers -> r_max={cap['r_max']} copies/layer/tile)")
    r_list, res = part_e(sens, tm, m, cap)
    for s, d in res.items():
        for k in ("clustered", "random", "random_worst", "balanced"):
            cells = []
            for r in r_list:
                ml = d[(k, r)]
                t70 = tm.tok_s(m, TILES, 3, 0.7, BITS, ml)[0]
                cells.append(f"r={r}: {ml:.2f} ({t70:4.1f})")
            print(f"  zipf s={s:<3} {k:<12} max load (tok/s eff70) " + "  ".join(cells))
    return cap, r_list, res


def run_checks(sens, tm, m, cfg, rows, res=None, **kw):
    s_ser = tm.PAYLOAD_BYTES / tm.PORT_BW
    hop_c = kw.get("hop_c", TILES - 1)
    for eff, ea, eb, ec in ((0.7, 13.04, 19.20, 18.23), (1.0, 18.33, 26.78, 24.93)):          # D1 = sensitivity part B
        r = link_tok(tm, m, eff, "lump", 1e-6, tm.PAYLOAD_BYTES, hop_c=hop_c)
        for lab, exp in (("A 2w+2L ring", ea), ("B 3w+2L ring", eb), ("C 3w+1L unidirectional", ec)):
            assert abs(r[lab] - exp) <= 0.02, f"D1 {lab} eff{eff}: {r[lab]:.2f} vs {exp}"
        assert abs(r["D 2w@1.5x+2L ring"] - r["B 3w+2L ring"]) < 1e-9, "D2 case D equals case B"
        for t_hop in (0.1e-6, 1e-6):                                                             # D3 ordering and D4 closed form
            lump = link_tok(tm, m, eff, "lump", t_hop, tm.PAYLOAD_BYTES, hop_c=hop_c)
            cut = link_tok(tm, m, eff, "cut", t_hop, tm.PAYLOAD_BYTES, hop_c=hop_c,
                           bw=kw.get("bw"))
            saf = link_tok(tm, m, eff, "saf", t_hop, tm.PAYLOAD_BYTES, hop_c=hop_c, saf_as_cut=kw.get("saf_as_cut", False),
                           bw=kw.get("bw"))
            for lab in lump:
                assert lump[lab] > cut[lab] - 1e-12 and cut[lab] >= saf[lab] - 1e-12, f"D3 order {lab}"
            tw = tm.tok_s(m, TILES, 3, eff, BITS, ML1)[1]
            exp_cut = 1.0 / (tw / eff + 2 * m["L"] * (TILES // 2 * t_hop + s_ser))
            assert abs(cut["B 3w+2L ring"] - exp_cut) / exp_cut < 1e-9, "D4 cut-through adds exactly one serialisation per phase"
            exp_saf = 1.0 / (tw / eff + 2 * m["L"] * (TILES // 2) * (t_hop + s_ser))
            assert abs(saf["B 3w+2L ring"] - exp_saf) / exp_saf < 1e-9, "D4 store-and-forward adds one per hop"
        for mode in MODES:                                                                       # D5 break-even identity
            be = breakeven(tm, m, eff, mode, tm.PAYLOAD_BYTES, hop_c=hop_c)
            ra = link_tok(tm, m, eff, mode, be, tm.PAYLOAD_BYTES, hop_c=hop_c)
            assert abs(ra["C 3w+1L unidirectional"] - ra["A 2w+2L ring"]) < 1e-6, f"D5 break-even {mode} eff{eff}"
    be_l = breakeven(tm, m, 0.7, "lump", tm.PAYLOAD_BYTES, hop_c=hop_c)                          # D6 pinned (corrected) values
    assert abs(be_l * 1e6 - 8.90) <= 0.05, f"D6 lump break-even eff70 {be_l * 1e6:.2f} vs 8.90 us"
    saf70 = link_tok(tm, m, 0.7, "saf", 1e-6, tm.PAYLOAD_BYTES, hop_c=hop_c, saf_as_cut=kw.get("saf_as_cut", False))["B 3w+2L ring"]
    assert abs(saf70 - 18.88) <= 0.03, f"D6 B under store-and-forward eff70 {saf70:.2f} vs 18.88"
    cap = capacity(tm, m, rows, reserve=RESERVE_BYTES * kw.get("reserve_mult", 1.0))
    assert abs(cap["tile_bytes"] / 1e9 - CAP_TILE_GB) <= 0.05 and cap["r_max"] == CAP_RMAX, \
        f"E3 capacity {cap['tile_bytes'] / 1e9:.2f} GB r_max {cap['r_max']} vs {CAP_TILE_GB} / {CAP_RMAX}"
    if res is None:
        _, res = part_e(sens, tm, m, cap, **{k: v for k, v in kw.items() if k in ("balance", "ignore_pop")})
    r_list = sorted({0, 2, 4, 8, cap["r_max"]})
    assert abs(res[1.0][("clustered", 0)] - 4.28) <= 0.2, f"E1 clustered s=1 r=0: {res[1.0][('clustered', 0)]:.2f}"
    assert res[1.5][("random_worst", 0)] > res[1.5][("random", 0)] + 0.05, "E1 unlucky permutation visible without replication"
    for s in ZIPF:
        for k in ("clustered", "random", "random_worst", "balanced"):
            seq = [res[s][(k, r)] for r in r_list]
            assert all(b <= a + 0.05 for a, b in zip(seq, seq[1:])), f"E2 non-monotone in r: s={s} {k} {seq}"
    top = r_list[-1]
    assert res[1.5][("clustered", top)] <= 0.5 * res[1.5][("clustered", 0)], "E4 full capacity must at least halve the clustered load"
    assert res[1.5][("random_worst", top)] <= res[1.5][("random_worst", 0)] - 0.25, "E4 unlucky permutation must improve"
    return res


CAP_TILE_GB, CAP_RMAX = 39.00, 8             # pinned from the first run (tile weights 39.00 GB, spare 21.00 GB, 25.17 MB x 93 expert layers)


def self_check(sens, tm, m, cfg, rows):
    res = run_checks(sens, tm, m, cfg, rows)
    print("regression checks D1-D6, E1-E4 OK")
    muts = [("D payload serialisation ignored (bw huge)", dict(bw=1e18)), ("D store-and-forward treated as cut-through", dict(saf_as_cut=True)),
            ("D 3+1 hops per phase 31->62 (the earlier bug)", dict(hop_c=62)), ("E replication does not balance", dict(balance=False)),
            ("E popularity ignored", dict(ignore_pop=True)), ("E reserve halved (capacity wrong)", dict(reserve_mult=0.5))]
    bad = 0
    for label, kw in muts:
        try:
            run_checks(sens, tm, m, cfg, rows, **kw)
        except AssertionError as e:
            print(f"  mutation DETECTED  {label}: {str(e)[:80]}")
        else:
            print(f"  mutation MISSED    {label}")
            bad += 1
    assert bad == 0, f"{bad} mutation(s) missed"
    print(f"mutations detected all ({len(muts)})")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    sens, tm, m, cfg, rows = setup()
    if a.check:
        self_check(sens, tm, m, cfg, rows)
    else:
        report(sens, tm, m, cfg, rows)


if __name__ == "__main__":
    sys.exit(main())
