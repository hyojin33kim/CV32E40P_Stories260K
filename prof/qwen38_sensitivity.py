#!/usr/bin/env python3
"""Sensitivity of the Qwen3.8 tile model to three open assumptions (theory, uncalibrated, nothing measured).

Part A  routing skew: popularity of experts ~ Zipf(s) instead of uniform. Mean max tile load and tok/s for 32 tiles,
        4-bit experts, 3 weight ports, under three placements of the 16 experts/tile:
          clustered (hot experts have adjacent ids = same tile, worst), random (one fixed permutation), balanced
          (snake assignment by popularity rank, the placement a profiler could produce).
        Same popularity profile in every layer is assumed (the max load of one layer is what is averaged).
Part B  weight ports vs ring links: the owner's 4-port tile cannot have 3 weight ports and 2 ring links. Cases:
          A 2 weight + 2 ring links (4 ports), B 3 weight + 2 links (5 ports), C 3 weight + 1 link unidirectional
          (4 ports; worst case 31 hops per phase = 62 per layer, against 16 per phase = 32 per layer on the
          bidirectional ring), D 2 weight ports at 1.5x speed + 2 links. `hops` below always means hops PER PHASE
          (dispatch and combine are two phases, the formula is 2 * L * hops * t_rs).
        t_rs sweep and the closed-form break-even t_rs between cases.
        (Corrected 2026-12-10: the first version passed 62 (a per-layer count) as hops per phase for case C and had a
        bogus "round-trip best" case, which doubled the comm cost of C; see docs/QWEN38_PROFILE.md.)
Part C  MTP effective multiplier at the confirmed 512 GMAC/s, v1 ctx 32K: verifying n tokens per step reads the UNION
        of experts (memory) but computes every (token, expert) pair (compute); draft layers are sequential.
        tau = 1 + p + ... + p^(n-1) tokens per step for a chain acceptance p. Experts of the n tokens are drawn
        independently (pessimistic for memory) or fully correlated (optimistic bound).
usage: python3 -I qwen38_sensitivity.py [--check]
"""
import argparse
import csv
import heapq
import importlib.util
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TILES, BITS, ZIPF = 32, 4, (0.0, 0.5, 1.0, 1.5)
PLACEMENTS = ("clustered", "random", "balanced")
TRIALS_A, TRIALS_C, SEED = 10000, 20000, 1
RATE = 512e9
CTX, KVB = 32768, 1


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def setup():
    tm = load(os.path.join(HERE, "qwen38_tile_model.py"), "tm_s")
    ct = load(os.path.join(HERE, "qwen38_compute_term.py"), "ct_s")
    cfgp, opp = os.path.join(HERE, "qwen38_config.json"), os.path.join(HERE, "qwen38_opmap.csv")
    m = tm.load_model(cfgp, opp)
    cfg = json.load(open(cfgp, encoding="utf-8"))
    rows = list(csv.DictReader(open(opp, newline="", encoding="utf-8")))
    return tm, ct, m, cfg, rows


# ---------------------------------------------------------------- Part A
def placement_map(kind, E, tiles, rng, swap=False):
    """tile of the expert with popularity rank r."""
    per = E // tiles
    if swap:
        kind = {"clustered": "balanced", "balanced": "clustered"}.get(kind, kind)
    if kind == "clustered":
        return [r // per for r in range(E)]
    if kind == "random":
        perm = list(range(E))
        rng.shuffle(perm)
        return [perm[r] // per for r in range(E)]
    return [(r % tiles) if (r // tiles) % 2 == 0 else tiles - 1 - (r % tiles) for r in range(E)]


NPERM = 16   # random placement = mean (and worst) over this many fixed random permutations


def skew_loads(E, K, tiles, s, trials, seed, ignore_pop=False, swap=False):
    """mean max tile load per placement; 'random' is the mean over NPERM permutations, 'random_worst' the worst one."""
    rng = random.Random(seed)
    maps = {k: placement_map(k, E, tiles, random.Random(seed + 7), swap) for k in ("clustered", "balanced")}
    rmaps = [placement_map("random", E, tiles, random.Random(seed + 100 + i)) for i in range(NPERM)]
    lw = [-s * math.log(r + 1) for r in range(E)]
    tot = dict.fromkeys(maps, 0)
    rtot = [0] * NPERM
    for _ in range(trials):
        if s == 0 or ignore_pop:
            ranks = rng.sample(range(E), K)
        else:
            keys = [lw[r] - math.log(-math.log(rng.random() or 1e-300)) for r in range(E)]
            ranks = heapq.nlargest(K, range(E), key=keys.__getitem__)
        for k, mp in maps.items():
            cnt = {}
            for r in ranks:
                cnt[mp[r]] = cnt.get(mp[r], 0) + 1
            tot[k] += max(cnt.values())
        for i, mp in enumerate(rmaps):
            cnt = {}
            for r in ranks:
                cnt[mp[r]] = cnt.get(mp[r], 0) + 1
            rtot[i] += max(cnt.values())
    out = {k: v / trials for k, v in tot.items()}
    out["random"] = sum(rtot) / NPERM / trials
    out["random_worst"] = max(rtot) / trials
    return out


def part_a(tm, m, **kw):
    res = {}
    for s in ZIPF:
        res[s] = skew_loads(m["E"], m["K"], TILES, s, TRIALS_A, SEED, **kw)
    return res


# ---------------------------------------------------------------- Part B
def comm(m, hops, t_rs):
    return 2 * m["L"] * hops * t_rs


def part_b(tm, m, ml, eff, t_rs=None, hop_c=TILES - 1):
    t_rs = tm.T_RS if t_rs is None else t_rs
    tw = {p: tm.tok_s(m, TILES, p, eff, BITS, ml)[1] for p in (2, 3)}
    cases = [("A 2w+2L ring (4 ports)", 2, TILES // 2), ("B 3w+2L ring (5 ports)", 3, TILES // 2),
             ("C 3w+1L unidirectional worst (4 ports)", 3, hop_c),
             ("D 2w@1.5x+2L ring (4 ports)", 3, TILES // 2)]
    out = [(lab, 1.0 / (tw[p] / eff + comm(m, h, t_rs))) for lab, p, h in cases]
    # C beats A while t_rs < (tw2 - tw3) / (eff * (hops_C - hops_A) * 2L)
    dh = hop_c - TILES // 2
    be = (tw[2] - tw[3]) / (eff * dh * 2 * m["L"]) if dh else float("inf")   # equal hops: C is never slower than A
    return out, be


# ---------------------------------------------------------------- Part C
def union_loads(E, K, tiles, n, trials, seed, correlated=False):
    """mean over trials of max distinct experts on a tile (memory) and max (token,expert) pairs on a tile (compute)."""
    rng = random.Random(seed)
    per = E // tiles
    dist = pairs = 0
    for _ in range(trials):
        picks = [rng.sample(range(E), K)] * n if correlated else [rng.sample(range(E), K) for _ in range(n)]
        d, p = {}, {}
        seen = set()
        for pk in picks:
            for e in pk:
                t = e // per
                p[t] = p.get(t, 0) + 1
                if e not in seen:
                    seen.add(e)
                    d[t] = d.get(t, 0) + 1
        dist += max(d.values())
        pairs += max(p.values())
    return dist / trials, pairs / trials


def tau(n, p):
    return sum(p ** i for i in range(n))


def solve_p(n, target):
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if tau(n, mid) < target else (lo, mid)
    return (lo + hi) / 2


def step_time(tm, ct, m, cfg, rows, eff, n, dist, pairs, rate=RATE, mem_pairs=False, no_cmp_scale=False,
              no_draft=False, t_rs=None):
    """seconds per verify step of n tokens (+ n-1 sequential MTP draft layers), compute overlapped with weight reads."""
    t_rs = tm.T_RS if t_rs is None else t_rs
    bw = 3 * tm.PORT_BW
    L, H, I = m["L"], m["H"], m["I"]
    exp_b = 3 * H * I * BITS / 8
    q = ct.qwen_terms(cfg, rows, CTX, KVB)
    extra = q["kv_bytes"] / (cfg["num_key_value_heads"] * bw) + q["state_bytes"] / (TILES * bw)
    t_mem = (L * ((pairs if mem_pairs else dist) * exp_b / bw + m["non_exp_layer"] / (TILES * bw))
             + m["head_bytes"] / (TILES * bw) + extra) / eff
    non = sum(float(r["macs_per_tok"]) for r in rows if r["layer"].isdigit() and "experts" not in r["op"]
              and not r["op"].endswith("qk_av")) / TILES
    n_full = q["n_full"]
    att = n_full * 2 * (cfg["num_attention_heads"] / TILES) * cfg["head_dim"] * CTX
    scale = 1 if no_cmp_scale else n
    macs = pairs * L * 3 * H * I + scale * (non + att)
    t_cmp = macs / rate
    t_comm = 2 * L * (TILES / 2) * t_rs
    t_layer = max(t_mem, t_cmp) / L + 2 * (TILES / 2) * t_rs     # one MTP layer ~ one main layer at n=1 loads
    return max(t_mem, t_cmp) + t_comm + (0 if no_draft else (n - 1) * t_layer), t_mem, t_cmp


def part_c(tm, ct, m, cfg, rows, **kw):
    out = {}
    for corr in (False, True):
        loads = {n: union_loads(m["E"], m["K"], TILES, n, TRIALS_C, SEED, corr) for n in (1, 2, 3, 4)}
        for eff in (1.0, 0.7):
            base, _, _ = step_time(tm, ct, m, cfg, rows, eff, 1, *loads[1], **kw)
            for n in (2, 3, 4):
                t, tmem, tcmp = step_time(tm, ct, m, cfg, rows, eff, n, *loads[n], **kw)
                p = solve_p(n, 2.3) if n >= 3 else None        # n=2 can reach tau<=2 only
                out[(corr, eff, n)] = dict(base_tok=1 / base, step_ms=t * 1e3, mem_ms=tmem * 1e3, cmp_ms=tcmp * 1e3,
                                           dist=loads[n][0], pairs=loads[n][1], p23=p,
                                           mult23=None if p is None else tau(n, p) * base / t,
                                           mult_p80=tau(n, 0.8) * base / t)
    return out


# ---------------------------------------------------------------- report / check
def report(tm, ct, m, cfg, rows):
    ml1 = tm.mc_max_load(m["E"], m["K"], TILES, 40000, random.Random(1))[0]
    print(f"== Part A routing skew (32T, 4-bit, 3 ports, DDR eff 70% / 100%; uniform MC max load {ml1:.3f})")
    ra = part_a(tm, m)
    for s, d in ra.items():
        for k, ml in d.items():
            t70 = tm.tok_s(m, TILES, 3, 0.7, BITS, ml)[0]
            t100 = tm.tok_s(m, TILES, 3, 1.0, BITS, ml)[0]
            print(f"  zipf s={s:<3} {k:<9} max_load={ml:.3f}  tok/s eff70={t70:5.2f} eff100={t100:5.2f}")
    print("== Part B ports vs ring (t_rs sweep, tok/s at eff 70% / 100%)")
    for t_rs in (0.5e-6, 1e-6, 2e-6, 4e-6):
        for eff in (0.7, 1.0):
            res, be = part_b(tm, m, ml1, eff, t_rs)
            print(f"  t_rs={t_rs * 1e6:3.1f}us eff={eff:.2f} " + " | ".join(f"{lab.split(' (')[0]}={v:5.2f}" for lab, v in res)
                  + f"   break-even t_rs(C worst vs A)={be * 1e6:.2f}us")
    print("== Part C MTP multiplier at 512 GMAC/s, ctx 32K (tau=2.3 per n via chain acceptance p; also p=0.8)")
    rc = part_c(tm, ct, m, cfg, rows)
    for (corr, eff, n), v in rc.items():
        t23 = "tau=2.3 not reachable (tau<=2)" if v["p23"] is None else f"p(tau=2.3)={v['p23']:.2f} -> x{v['mult23']:.2f}"
        print(f"  {'correlated' if corr else 'independent':<11} eff={eff:.1f} n={n}: base {v['base_tok']:.1f} tok/s, step {v['step_ms']:.1f} ms "
              f"(mem {v['mem_ms']:.1f}, cmp {v['cmp_ms']:.1f}), union/tile {v['dist']:.2f} pairs/tile {v['pairs']:.2f}, "
              f"{t23}; p=0.8 -> x{v['mult_p80']:.2f}")
    return ml1, ra, rc


def run_checks(tm, ct, m, cfg, rows, ra=None, rc=None, tag="", **kw):
    """returns on success; raises AssertionError. kw are mutation switches."""
    ra = part_a(tm, m, **{k: v for k, v in kw.items() if k in ("ignore_pop", "swap")}) if ra is None else ra
    s0 = ra[0.0]
    for k in PLACEMENTS:                                                   # A1 uniform == handoff max load 1.863
        assert abs(s0[k] - 1.863) / 1.863 <= 0.02, f"A1 uniform {k}: {s0[k]:.3f} vs 1.863"
    assert ra[1.0]["clustered"] >= ra[1.0]["random"] - 0.02 >= ra[1.0]["balanced"] - 0.04, f"A2 order at s=1: {ra[1.0]}"
    assert ra[1.5]["clustered"] > ra[1.0]["clustered"] > ra[0.5]["clustered"] > s0["clustered"] - 0.02, "A3 monotone in s"
    assert ra[1.0]["balanced"] < ra[1.0]["clustered"] - 0.5, f"A4 balanced must beat clustered clearly at s=1: {ra[1.0]}"
    assert abs(ra[1.0]["clustered"] - 4.28) <= 0.15, f"A5 clustered at s=1: {ra[1.0]['clustered']:.3f} vs 4.28"
    assert ra[1.5]["random_worst"] > ra[1.5]["random"] + 0.2, "A6 one unlucky random permutation must be visibly worse"
    ml1 = 1.863
    for eff, exp2, exp3, expc in ((1.0, 18.3, 26.8, 24.93), (0.7, 13.0, 19.2, 18.23)):   # B1 equals the handoff table
        res, be = part_b(tm, m, ml1, eff, hop_c=kw.get("hop_c", TILES - 1))
        d = {lab.split(" (")[0]: v for lab, v in res}
        assert abs(d["C 3w+1L unidirectional worst"] - expc) <= 0.2, \
            f"B5 C worst at eff{eff}: {d['C 3w+1L unidirectional worst']:.2f} vs {expc}"
        assert abs(d["A 2w+2L ring"] - exp2) <= max(0.01 * exp2, 0.05), f"B1 A at eff{eff}: {d['A 2w+2L ring']:.2f} vs {exp2}"
        assert abs(d["B 3w+2L ring"] - exp3) <= max(0.01 * exp3, 0.05), f"B1 B at eff{eff}: {d['B 3w+2L ring']:.2f} vs {exp3}"
        assert abs(d["D 2w@1.5x+2L ring"] - d["B 3w+2L ring"]) < 1e-9, "B2 D equals B"
        assert d["C 3w+1L unidirectional worst"] < d["B 3w+2L ring"], "B3 one link cannot beat two"
        t_a = 1.0 / d["A 2w+2L ring"]
        tw2 = tm.tok_s(m, TILES, 2, eff, BITS, ml1)[1]
        tw3 = tm.tok_s(m, TILES, 3, eff, BITS, ml1)[1]
        t_c = tw3 / eff + comm(m, kw.get("hop_c", TILES - 1), be)          # B4 at the break-even t_rs C == A
        t_a2 = tw2 / eff + comm(m, TILES // 2, be)
        assert abs(t_c - t_a2) / t_a2 < 1e-9, "B4 break-even identity"
        assert t_a > 0
    rc = part_c(tm, ct, m, cfg, rows, **{k: v for k, v in kw.items() if k in ("mem_pairs", "no_cmp_scale", "no_draft")}) \
        if rc is None else rc
    base = rc[(False, 1.0, 2)]["base_tok"]
    assert abs(base - 25.1) <= 0.3, f"C1 base overlapped tok/s eff100 {base:.2f} vs 25.1 (compute_term Part C)"
    base70 = rc[(False, 0.7, 2)]["base_tok"]
    assert abs(base70 - 18.0) <= 0.3, f"C1 base eff70 {base70:.2f} vs 18.0"
    for (corr, eff, n), v in rc.items():
        assert v["mult_p80"] < tau(n, 0.8) + 1e-9, "C3 multiplier must stay below tau (extra cost >= 0)"
        if n >= 3:
            assert abs(tau(n, v["p23"]) - 2.3) < 1e-6 and v["mult23"] < 2.3, f"C2 tau=2.3 chain n={n}"
    ind, cor = rc[(False, 0.7, 3)], rc[(True, 0.7, 3)]
    assert ind["mem_ms"] > cor["mem_ms"], "C4 independent routing reads more experts than correlated"
    assert rc[(False, 0.7, 3)]["cmp_ms"] > rc[(False, 0.7, 2)]["cmp_ms"], "C5 compute grows with n"
    for key, exp in (((False, 1.0, 3), 1.523), ((True, 1.0, 3), 1.353), ((False, 1.0, 4), 1.338)):   # C6 pinned values
        assert abs(rc[key]["mult23"] - exp) <= 0.015, f"C6 {key}: x{rc[key]['mult23']:.3f} vs {exp}"
    return ra, rc


def self_check(tm, ct, m, cfg, rows):
    ra, rc = run_checks(tm, ct, m, cfg, rows)
    print("regression checks A1-A6, B1-B5, C1-C6 OK")
    muts = [("A popularity ignored (uniform)", dict(ignore_pop=True)), ("A clustered/balanced swapped", dict(swap=True)),
            ("B unidirectional hops 31->16 per phase", dict(hop_c=16)), ("C memory counts pairs not union", dict(mem_pairs=True)),
            ("C compute not scaled by n", dict(no_cmp_scale=True)), ("C draft layers free", dict(no_draft=True))]
    bad = 0
    for label, kw in muts:
        try:
            run_checks(tm, ct, m, cfg, rows, **kw)
        except AssertionError as e:
            print(f"  mutation DETECTED  {label}: {str(e)[:80]}")
        else:
            print(f"  mutation MISSED    {label}")
            bad += 1
    assert bad == 0, f"{bad} mutation(s) missed"
    print(f"mutations detected all ({len(muts)})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    tm, ct, m, cfg, rows = setup()
    if a.check:
        self_check(tm, ct, m, cfg, rows)
    else:
        report(tm, ct, m, cfg, rows)


if __name__ == "__main__":
    sys.exit(main())
