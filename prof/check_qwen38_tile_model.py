#!/usr/bin/env python3
"""Regression + mutation check of prof/qwen38_tile_model.py (theory model, uncalibrated, nothing measured).

R1  max-load statistics (seed 1, 40000 trials) within 1% of the handoff values and of the exact value
R2  tok/s table (5 handoff cases x eff 100/75/70) within 1% (+0.05 for the table's own rounding)
R3  every sweep row equals prof/qwen38_reference_calc.py computed with the same random stream
R4  model constants read from config.json equal the pinned per-model list (lesson R15)
Mutations (each must break R1-R3): ports 3->2, PORT_BW, efficiency applied wrongly, t_rs, collision load
ignored (two ways), lm_head term dropped, expert bits ignored.
usage: python3 -I check_qwen38_tile_model.py
"""
import importlib.util
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OPMAP = os.path.join(HERE, "qwen38_opmap.csv")
CONFIG = os.path.join(HERE, "qwen38_config.json")
TRIALS, SEED = 40000, 1

HANDOFF_LOAD = {32: (1.863, 0.775), 64: (1.499, 0.481)}
HANDOFF_TOKS = {  # (tiles, ports, expert_bits) -> tok/s at eff 100/75/70
    (32, 3, 4): (26.8, 20.5, 19.2), (32, 2, 4): (18.3, 13.9, 13.0), (64, 3, 4): (32.3, 25.5, 24.0),
    (64, 2, 4): (23.0, 17.9, 16.8), (64, 2, 8): (13.4, 10.3, 9.6)}
PIN = dict(H=8192, I=2048, E=512, K=10, L=92)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rel(a, b):
    return abs(a - b) / abs(b)


def run_checks(mod, ref):
    m = mod.load_model(CONFIG, OPMAP)
    for k, v in PIN.items():                                               # R4
        assert m[k] == v, f"R4 constant {k}: {m[k]} != {v}"
    stats, rows = mod.sweep(m, TRIALS, SEED)
    for t, (ml, pc) in HANDOFF_LOAD.items():                               # R1
        assert rel(stats[t][0], ml) <= 0.01, f"R1 mean max load tiles={t}: {stats[t][0]:.4f} vs {ml}"
        assert rel(stats[t][1], pc) <= 0.01, f"R1 collision prob tiles={t}: {stats[t][1]:.4f} vs {pc}"
        ex = mod.exact_max_load(m["E"], m["K"], t)
        assert rel(stats[t][0], ex[0]) <= 0.01, f"R1 MC vs exact tiles={t}: {stats[t][0]:.4f} vs {ex[0]:.4f}"
    for (tiles, ports, bits), exp in HANDOFF_TOKS.items():                 # R2
        for eff, e in zip((1.0, 0.75, 0.70), exp):
            r = [x for x in rows if (x["tiles"], x["ports"], x["expert_bits"], x["dram_eff"]) ==
                 (tiles, ports, bits, eff)]
            assert len(r) == 1, f"R2 missing row {(tiles, ports, bits, eff)}"
            assert abs(r[0]["tok_s"] - e) <= max(0.01 * e, 0.05), f"R2 {(tiles, ports, bits, eff)}: {r[0]['tok_s']} vs {e}"
    nl, head = ref.load_opmap(OPMAP)                                       # R3
    rng = random.Random(SEED)
    ml = {t: ref.mean_max_load(t, TRIALS, rng) for t in (32, 64)}
    for x in rows:
        v = ref.toks(x["tiles"], x["ports"], x["dram_eff"], x["expert_bits"], nl, head, ml[x["tiles"]][0])[0]
        if x["t_rs_us"] == 1.0 and not x["state_kv"]:
            assert rel(x["tok_s"], v) <= 1e-4, f"R3 {x['case']} eff {x['dram_eff']}: {x['tok_s']} vs ref {v:.4f}"
    return len(rows)


def mutant(name):
    mod = load(os.path.join(HERE, "qwen38_tile_model.py"), "mut_" + name.replace(" ", "_"))
    if name == "ports 3->2":
        mod.CASES = [(l, t, 2 if p == 3 else p, b) for l, t, p, b in mod.CASES]
    elif name == "PORT_BW 56->50 GB/s":
        mod.PORT_BW = 50e9
    elif name == "t_rs 1->2 us":
        mod.T_RS = 2e-6
    elif name == "efficiency also scales comm":
        orig = mod.tok_s

        def tok_s(m, tiles, ports, eff, exp_bits, maxload, t_rs=None, state_kv=False):
            v, tw, tc = orig(m, tiles, ports, eff, exp_bits, maxload, t_rs, state_kv)
            return 1.0 / ((tw + tc) / eff), tw, tc
        mod.tok_s = tok_s
    elif name == "efficiency ignored":
        orig = mod.tok_s
        mod.tok_s = lambda m, tiles, ports, eff, *a, **k: orig(m, tiles, ports, 1.0, *a, **k)
    elif name == "collision load ignored (max load = 1)":
        mod.mc_max_load = lambda E, K, tiles, trials, rng: (1.0, 0.0)
    elif name == "collision load ignored (mean load K/tiles)":
        mod.mc_max_load = lambda E, K, tiles, trials, rng: (K / tiles, 0.0)
    elif name == "lm_head term dropped":
        orig = mod.load_model

        def load_model(c, o):
            m = orig(c, o)
            m["head_bytes"] = 0.0
            return m
        mod.load_model = load_model
    elif name == "expert bits ignored (always 4)":
        orig = mod.tok_s
        mod.tok_s = lambda m, tiles, ports, eff, bits, *a, **k: orig(m, tiles, ports, eff, 4, *a, **k)
    else:
        raise KeyError(name)
    return mod


MUTATIONS = ["ports 3->2", "PORT_BW 56->50 GB/s", "t_rs 1->2 us", "efficiency also scales comm",
             "efficiency ignored", "collision load ignored (max load = 1)",
             "collision load ignored (mean load K/tiles)", "lm_head term dropped",
             "expert bits ignored (always 4)"]


def main():
    ref = load(os.path.join(HERE, "qwen38_reference_calc.py"), "qref")
    good = load(os.path.join(HERE, "qwen38_tile_model.py"), "good")
    n = run_checks(good, ref)
    print(f"OK  R1-R4 on {n} sweep rows (regression vs handoff +-1%, vs reference_calc, MC vs exact)")
    ok = True
    for name in MUTATIONS:
        try:
            run_checks(mutant(name), ref)
            print(f"  mutation MISSED    {name}")
            ok = False
        except AssertionError as e:
            print(f"  mutation DETECTED  {name}: {e}")
    print(f"mutations detected {'all' if ok else 'NOT all'} ({len(MUTATIONS)})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
