#!/usr/bin/env python3
"""Compute / long-context terms missing from the bandwidth-only Qwen3.8 tile model (theory, nothing measured).

Part A (Stories260K, POST-HOC and NOT blind: the stage table was read before this was written):
  is the measured ctx growth linear in positions, per stage? Fit a + b*(ctx-1) on ctx1 and ctx128 per region of
  prof/ddr_full_d2/summary.json, predict ctx512. Diagnostic pass line 10% per region that matters (>=1% of total).
Part B (Qwen): per-token KV read bytes, attention MACs and exp count vs context, the tok/s effect of the KV+GDN-state
  read traffic on top of the base tile model (ideal sharding; 4 KV heads over 32 tiles is an OPEN item), and the
  MAC rate a tile must sustain. KV element size is an assumption (1 B and 2 B shown).
usage: python3 -I qwen38_compute_term.py [--check]
"""
import argparse
import importlib.util
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CTXS = (8192, 32768, 131072, 262144)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def part_a(summary):
    out = []
    tot = {c: summary[str(c)]["fw_measured_cycles"] for c in (1, 128, 512)}
    for name in summary["1"]["regions"]:
        r = {c: summary[str(c)]["regions"][name]["cycles"] for c in (1, 128, 512)}
        b = (r[128] - r[1]) / 127
        pred = r[1] + b * 511
        err = (pred - r[512]) / r[512] if r[512] else 0.0
        out.append((name, r[1], b, pred, r[512], err, r[512] / tot[512]))
    b_tot = (tot[128] - tot[1]) / 127
    pred_tot = tot[1] + b_tot * 511
    return out, (b_tot, pred_tot, tot[512], (pred_tot - tot[512]) / tot[512])


def qwen_terms(cfg, opmap_rows, ctx, kv_bytes):
    L = cfg["num_hidden_layers"]
    n_full = sum(1 for i in range(L) if (i + 1) % cfg["full_attention_interval"] == 0)
    nh, nkv, hd = cfg["num_attention_heads"], cfg["num_key_value_heads"], cfg["head_dim"]
    kv = n_full * ctx * 2 * nkv * hd * kv_bytes
    attn_macs = n_full * 2 * nh * hd * ctx
    exps = n_full * nh * ctx
    state = sum(float(r["state_rw_bytes"]) for r in opmap_rows if r["layer"].isdigit())
    base_macs = sum(float(r["macs_per_tok"]) for r in opmap_rows
                    if r["layer"].isdigit() and not r["op"].endswith("qk_av"))
    return dict(kv_bytes=kv, attn_macs=attn_macs, exps=exps, state_bytes=state, base_macs=base_macs, n_full=n_full)


def part_b():
    tm = load(os.path.join(HERE, "qwen38_tile_model.py"), "tm")
    cfgp, opp = os.path.join(HERE, "qwen38_config.json"), os.path.join(HERE, "qwen38_opmap.csv")
    m = tm.load_model(cfgp, opp)
    cfg = json.load(open(cfgp, encoding="utf-8"))
    import csv
    rows = list(csv.DictReader(open(opp, newline="", encoding="utf-8")))
    rng = random.Random(1)
    ml = {t: tm.mc_max_load(m["E"], m["K"], t, 40000, rng)[0] for t in (32, 64)}
    res = []
    for kvb in (1, 2):
        for ctx in CTXS:
            q = qwen_terms(cfg, rows, ctx, kvb)
            for tiles, ports in ((32, 3), (32, 2)):
                base = {eff: tm.tok_s(m, tiles, ports, eff, 4, ml[tiles])[0] for eff in (1.0, 0.7)}
                bw = ports * tm.PORT_BW
                extra = (q["kv_bytes"] + q["state_bytes"]) / (tiles * bw)
                v = {}
                for eff in (1.0, 0.7):
                    _, tw, tc = tm.tok_s(m, tiles, ports, eff, 4, ml[tiles])
                    v[eff] = 1.0 / ((tw + extra) / eff + tc)
                # worst bound: KV cache only on the 4 tiles that own the 4 KV heads (state still ideal-sharded)
                extra4 = q["kv_bytes"] / (cfg["num_key_value_heads"] * bw) + q["state_bytes"] / (tiles * bw)
                _, tw, tc = tm.tok_s(m, tiles, ports, 0.7, 4, ml[tiles])
                v4 = 1.0 / ((tw + extra4) / 0.7 + tc)
                macs = q["base_macs"] + q["attn_macs"]
                res.append(dict(kv_bytes_per_elem=kvb, ctx=ctx, tiles=tiles, ports=ports,
                                kv_gb=q["kv_bytes"] / 1e9, attn_gmac=q["attn_macs"] / 1e9,
                                total_gmac=macs / 1e9, exp_m=q["exps"] / 1e6,
                                base_tok_s_70=base[0.7], tok_s_70=v[0.7], tok_s_100=v[1.0], tok_s_70_kv4=v4,
                                gmac_s_per_tile_at_tok_s_70=macs * v[0.7] / tiles / 1e9))
    return res


def critical_macs(cfg, rows, ctx, tiles, ml, ml_override=None):
    """MACs on the critical-path tile per token (layers run in sequence, the slowest tile sets each layer):
    experts = max_tile_load * L * 3*H*I ; non-expert = (opmap MACs except experts and qk_av) / tiles ;
    attention (head split) = full layers * 2 * (q heads per tile) * head_dim * ctx."""
    L, H, I = cfg["num_hidden_layers"], cfg["hidden_size"], cfg["moe_intermediate_size"]
    ml = ml if ml_override is None else ml_override
    exp = ml * L * 3 * H * I
    non = sum(float(r["macs_per_tok"]) for r in rows
              if r["layer"].isdigit() and "experts" not in r["op"] and not r["op"].endswith("qk_av")) / tiles
    n_full = sum(1 for i in range(L) if (i + 1) % cfg["full_attention_interval"] == 0)
    qh = cfg["num_attention_heads"] / tiles
    att = n_full * 2 * qh * cfg["head_dim"] * ctx
    return dict(exp=exp, non=non, att=att, total=exp + non + att)


def part_c(ctx=32768, kvb=1, tiles=32, ports=3, rates=(336e9, 512e9), effs=(1.0, 0.7)):
    """v1 decision: head split, KV on the 4 KV-head tiles (worst-case KV read), MAC rate vs memory time."""
    tm = load(os.path.join(HERE, "qwen38_tile_model.py"), "tm_c")
    cfgp, opp = os.path.join(HERE, "qwen38_config.json"), os.path.join(HERE, "qwen38_opmap.csv")
    m = tm.load_model(cfgp, opp)
    cfg = json.load(open(cfgp, encoding="utf-8"))
    import csv
    rows = list(csv.DictReader(open(opp, newline="", encoding="utf-8")))
    ml = tm.mc_max_load(m["E"], m["K"], tiles, 40000, random.Random(1))[0]
    q = qwen_terms(cfg, rows, ctx, kvb)
    bw = ports * tm.PORT_BW
    out = []
    for eff in effs:
        _, tw, tc = tm.tok_s(m, tiles, ports, eff, 4, ml)
        extra = q["kv_bytes"] / (cfg["num_key_value_heads"] * bw) + q["state_bytes"] / (tiles * bw)
        t_mem = (tw + extra) / eff
        cm = critical_macs(cfg, rows, ctx, tiles, ml)
        for rate in rates:
            t_cmp = cm["total"] / rate
            out.append(dict(eff=eff, rate=rate / 1e9, macs_g=cm["total"] / 1e9, t_mem_ms=t_mem * 1e3,
                            t_cmp_ms=t_cmp * 1e3, comm_ms=tc * 1e3,
                            overlap=1 / (max(t_mem, t_cmp) + tc), serial=1 / (t_mem + t_cmp + tc),
                            mem_only=1 / (t_mem + tc)))
    return out, cm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-root", default=ROOT)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    summary = json.load(open(os.path.join(a.repo_root, "prof", "ddr_full_d2", "summary.json"), encoding="utf-8"))
    rows, tot = part_a(summary)
    print("PART A (post-hoc, not blind): fit a+b*(ctx-1) on ctx1,ctx128 per stage; predict ctx512")
    print(f"{'stage':28s} {'ctx1':>9s} {'b/pos':>9s} {'pred512':>11s} {'meas512':>11s} {'err':>7s} {'share':>6s}")
    for n, c1, b, p, m5, e, sh in rows:
        if sh >= 0.01:
            print(f"{n:28s} {c1:9,d} {b:9.1f} {p:11,.0f} {m5:11,d} {100*e:6.1f}% {100*sh:5.1f}%")
    print(f"{'TOTAL':28s} {'':9s} {tot[0]:9.1f} {tot[1]:11,.0f} {tot[2]:11,d} {100*tot[3]:6.1f}%")
    big = [r for r in rows if r[6] >= 0.01]
    ok = all(abs(r[5]) <= 0.10 for r in big) and abs(tot[3]) <= 0.10
    print("PART A verdict (diagnostic, 10% per stage >=1% of total):", "PASS" if ok else "FAIL")
    w0 = summary["1"]["regions"]
    print("\nPART B (Qwen, theory): KV+GDN-state traffic and compute vs context, 4-bit expert")
    res = part_b()
    print("kvB ctx      tiles/ports  KV GB/tok  attnGMAC  totGMAC  exp(M)  tok/s@70 (base)  tok/s@100  GMAC/s/tile@70  tok/s@70 KV-on-4-tiles")
    for r in res:
        print(f"{r['kv_bytes_per_elem']:3d} {r['ctx']:7d}  {r['tiles']}T/{r['ports']}p   {r['kv_gb']:9.2f}  {r['attn_gmac']:8.1f}  "
              f"{r['total_gmac']:7.1f}  {r['exp_m']:6.1f}  {r['tok_s_70']:6.1f} ({r['base_tok_s_70']:.1f})   {r['tok_s_100']:6.1f}  "
              f"{r['gmac_s_per_tile_at_tok_s_70']:8.1f}   {r['tok_s_70_kv4']:8.1f}")
    print("\nPART C (v1 decision: ctx 32K, head split, KV on 4 tiles, 32T/3p, 4-bit expert, KV 1 B): MAC rate vs memory")
    outc, cm = part_c()
    print(f"critical-path MACs/token/tile: experts {cm['exp']/1e9:.2f} G (max-load straggler) + non-expert {cm['non']/1e9:.2f} G "
          f"+ attention {cm['att']/1e9:.2f} G = {cm['total']/1e9:.2f} G")
    print("eff   rate GMAC/s  t_mem ms  t_cmp ms  tok/s mem-only  overlapped  fully-serial")
    for r in outc:
        print(f"{r['eff']:.2f}  {r['rate']:9.0f}  {r['t_mem_ms']:8.1f}  {r['t_cmp_ms']:8.1f}  {r['mem_only']:13.1f}  "
              f"{r['overlap']:10.1f}  {r['serial']:12.1f}")
    if a.check:
        return self_check(summary, res)
    return 0


def self_check(summary, res):
    # hand-derived anchors
    # KV @ctx8192, 1 B: 23 full layers * 8192 * 2 * 4 * 256 B = 385,875,968 B ; attn MACs = 23*2*64*256*8192
    r = [x for x in res if x["kv_bytes_per_elem"] == 1 and x["ctx"] == 8192 and (x["tiles"], x["ports"]) == (32, 3)][0]
    assert abs(r["kv_gb"] - 0.385875968) < 1e-9, r["kv_gb"]
    assert abs(r["attn_gmac"] - 23 * 2 * 64 * 256 * 8192 / 1e9) < 1e-9
    r2 = [x for x in res if x["kv_bytes_per_elem"] == 2 and x["ctx"] == 262144 and (x["tiles"], x["ports"]) == (32, 3)][0]
    assert abs(r2["kv_gb"] - 23 * 262144 * 2 * 4 * 256 * 2 / 1e9) < 1e-6
    assert r2["tok_s_70"] < r["tok_s_70"] and r2["tok_s_70"] < 19.2
    print("\nself-check OK: KV bytes and attention MACs pinned; tok/s falls with ctx")
    ok = True
    import csv
    cfgp, opp = os.path.join(HERE, "qwen38_config.json"), os.path.join(HERE, "qwen38_opmap.csv")
    cfg = json.load(open(cfgp, encoding="utf-8"))
    rows = list(csv.DictReader(open(opp, newline="", encoding="utf-8")))

    def pinned(c, kvb):
        q = qwen_terms(c, rows, 8192, kvb)
        assert q["kv_bytes"] == 385875968, "KV bytes"
        assert q["attn_macs"] == 23 * 2 * 64 * 256 * 8192, "attn MACs"
    pinned(cfg, 1)
    for name, c, kvb in (("GQA ignored (kv heads 4->64)", dict(cfg, num_key_value_heads=64), 1),
                         ("KV element size 1->2 B", cfg, 2),
                         ("attention heads 64->32", dict(cfg, num_attention_heads=32), 1),
                         ("full-attention interval 4->2", dict(cfg, full_attention_interval=2), 1)):
        try:
            pinned(c, kvb)
            print(f"  mutation MISSED    {name}")
            ok = False
        except AssertionError as e:
            print(f"  mutation DETECTED  {name}: {e}")
    # Part C pins: critical-path expert MACs use the straggler (max load), not the mean
    cm = critical_macs(cfg, rows, 32768, 32, 1.862725)
    assert abs(cm["exp"] - 1.862725 * 92 * 3 * 8192 * 2048) < 1.0
    assert abs(cm["att"] - 23 * 2 * 2 * 256 * 32768) < 1.0, "attention MACs/tile"
    assert cm["exp"] > 4.0e9, "expert straggler MACs"
    for name, kw in (("expert straggler ignored (mean load K/tiles)", dict(ml_override=10 / 32)),
                     ("attention heads not split (64 per tile)", dict(cfg=dict(cfg, num_attention_heads=64 * 32)))):
        try:
            c2 = kw.pop("cfg", cfg)
            cm2 = critical_macs(c2, rows, 32768, 32, 1.862725, **kw)
            assert cm2["exp"] > 4.0e9 and abs(cm2["att"] - 23 * 2 * 2 * 256 * 32768) < 1.0
            print(f"  mutation MISSED    {name}")
            ok = False
        except AssertionError:
            print(f"  mutation DETECTED  {name}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
