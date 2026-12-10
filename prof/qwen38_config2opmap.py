#!/usr/bin/env python3
"""config.json -> per-layer op table for Qwen3.5-MoE-style hybrid models (GDN + gated GQA + MoE).

Shapes follow transformers modeling_qwen3_5_moe.py; tensor names were cross-checked
against the HF model.safetensors.index.json. No weights are needed.

Usage:
  python3 -I config2opmap.py --config config.json --out opmap.csv \
      [--ctx 8192] [--kv-bytes 1] [--bits-expert 4] [--bits-other 8] [--bits-state 32] \
      [--ref-total-bytes 4892365451008] [--ref-dtype-bytes 2] [--no-mtp-fc]
"""
import argparse
import csv
import json
import sys
from collections import OrderedDict

COLS = ["layer", "kind", "op", "in_dim", "out_dim", "n_mats", "n_active",
        "params_stored", "params_active", "macs_per_tok", "bytes_stored", "bytes_active",
        "state_rw_bytes", "kv_read_bytes", "note"]


def load_cfg(path):
    with open(path, encoding="utf-8") as f:
        c = json.load(f)
    return c.get("text_config", c)


def layer_types(c):
    n = c["num_hidden_layers"]
    lt = c.get("layer_types")
    if lt:
        return lt
    k = c.get("full_attention_interval", 4)
    return ["full_attention" if (i + 1) % k == 0 else "linear_attention" for i in range(n)]


def build(c, a):
    H, L, V = c["hidden_size"], c["num_hidden_layers"], c["vocab_size"]
    nh, nkv, hd = c["num_attention_heads"], c["num_key_value_heads"], c["head_dim"]
    nk, kd = c["linear_num_key_heads"], c["linear_key_head_dim"]
    nv, vd = c["linear_num_value_heads"], c["linear_value_head_dim"]
    cw = c["linear_conv_kernel_dim"]
    E, K = c["num_experts"], c["num_experts_per_tok"]
    I, Is = c["moe_intermediate_size"], c["shared_expert_intermediate_size"]
    Kd, Vd = nk * kd, nv * vd
    conv = 2 * Kd + Vd
    rows = []

    def add(layer, kind, op, i, o, n=1, n_act=None, routed=False, macs=None,
            state_rw=0, kv_read=0, note=""):
        n_act = n if n_act is None else n_act
        stored, act = n * i * o, n_act * i * o
        bits = a.bits_expert if routed else a.bits_other
        rows.append(dict(layer=layer, kind=kind, op=op, in_dim=i, out_dim=o, n_mats=n,
                         n_active=n_act, params_stored=stored, params_active=act,
                         macs_per_tok=act if macs is None else macs,
                         bytes_stored=stored * bits / 8, bytes_active=act * bits / 8,
                         state_rw_bytes=state_rw, kv_read_bytes=kv_read, note=note))

    def small(layer, kind, n, note):
        add(layer, kind, "norms/small", n, 1, macs=0, note=note)

    def moe(layer, kind):
        add(layer, kind, "mlp.gate(router)", H, E)
        add(layer, kind, "mlp.experts.gate_up_proj", H, 2 * I, n=E, n_act=K, routed=True,
            note=f"fused [{E},{2*I},{H}]")
        add(layer, kind, "mlp.experts.down_proj", I, H, n=E, n_act=K, routed=True,
            note=f"fused [{E},{H},{I}]")
        add(layer, kind, "mlp.shared_expert.gate_up", H, 2 * Is, note="gate_proj+up_proj")
        add(layer, kind, "mlp.shared_expert.down_proj", Is, H)
        add(layer, kind, "mlp.shared_expert_gate", H, 1)

    def attn(layer, kind):
        add(layer, kind, "self_attn.q_proj(+gate)", H, nh * hd * 2, note="output = q and gate")
        add(layer, kind, "self_attn.k_proj", H, nkv * hd)
        add(layer, kind, "self_attn.v_proj", H, nkv * hd)
        add(layer, kind, "self_attn.qk_av", nh * hd, a.ctx, n=1, macs=2 * nh * hd * a.ctx,
            kv_read=a.ctx * 2 * nkv * hd * a.kv_bytes,
            note=f"ctx={a.ctx}; params 0 (shape fields are nominal)")
        rows[-1]["params_stored"] = rows[-1]["params_active"] = 0
        rows[-1]["bytes_stored"] = rows[-1]["bytes_active"] = 0
        add(layer, kind, "self_attn.o_proj", nh * hd, H)
        small(layer, kind, 2 * H + 2 * hd, "input/post LN + q_norm,k_norm")

    def gdn(layer, kind):
        add(layer, kind, "linear_attn.in_proj_qkv", H, conv)
        add(layer, kind, "linear_attn.in_proj_z", H, Vd)
        add(layer, kind, "linear_attn.in_proj_b", H, nv)
        add(layer, kind, "linear_attn.in_proj_a", H, nv)
        add(layer, kind, "linear_attn.conv1d(depthwise)", conv, cw)
        add(layer, kind, "linear_attn.delta_rule", nk * kd, vd, macs=3 * nv * kd * vd,
            state_rw=2 * nv * kd * vd * a.bits_state // 8,
            note=f"state [{nv},{kd},{vd}] read+write per token; params 0 (nominal)")
        rows[-1]["params_stored"] = rows[-1]["params_active"] = 0
        rows[-1]["bytes_stored"] = rows[-1]["bytes_active"] = 0
        add(layer, kind, "linear_attn.out_proj", Vd, H)
        small(layer, kind, 2 * H + vd + 2 * nv, "input/post LN + norm + A_log + dt_bias")

    for i, kind in enumerate(layer_types(c)):
        (attn if kind == "full_attention" else gdn)(i, kind)
        moe(i, kind)

    add("embed", "-", "embed_tokens", V, H, n_act=0, macs=0, note="lookup: one row per token")
    add("head", "-", "lm_head", H, V)
    small("head", "-", H, "final norm")

    for m in range(c.get("mtp_num_hidden_layers", 0)):
        tag = f"mtp{m}"
        attn(tag, "mtp(assumed full_attention)")
        moe(tag, "mtp(assumed full_attention)")
        if not a.no_mtp_fc:
            add(tag, "mtp", "mtp.fc(2H->H)", 2 * H, H,
                note="inferred: closes total_size gap to 24,576 params; tensor names unverified")
            small(tag, "mtp", 3 * H, "inferred: 3 hidden-size norms (pre_fc x2 + final)")
    return rows


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    p.add_argument("--out", default="opmap.csv")
    p.add_argument("--ctx", type=int, default=8192)
    p.add_argument("--kv-bytes", type=float, default=1.0, help="bytes per KV element")
    p.add_argument("--bits-expert", type=int, default=4)
    p.add_argument("--bits-other", type=int, default=8)
    p.add_argument("--bits-state", type=int, default=32)
    p.add_argument("--ref-total-bytes", type=int, default=4892365451008)
    p.add_argument("--ref-dtype-bytes", type=int, default=2)
    p.add_argument("--no-mtp-fc", action="store_true", help="drop inferred MTP fc + norms")
    a = p.parse_args()

    c = load_cfg(a.config)
    rows = build(c, a)
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)

    body = [r for r in rows if not str(r["layer"]).startswith("mtp")]
    mtp = [r for r in rows if str(r["layer"]).startswith("mtp")]
    s = lambda rs, k: sum(r[k] for r in rs)
    tot_b, tot_m = s(body, "params_stored"), s(mtp, "params_stored")
    ref = a.ref_total_bytes / a.ref_dtype_bytes
    print(f"[total params] main={tot_b/1e9:,.2f}B  mtp={tot_m/1e9:,.2f}B  sum={(tot_b+tot_m)/1e9:,.2f}B")
    print(f"[ref  params ] total_size/{a.ref_dtype_bytes} = {ref/1e9:,.2f}B  "
          f"diff(sum-ref) = {tot_b+tot_m-ref:,.0f} params ({(tot_b+tot_m-ref)/ref*100:+.4f}%)")
    act = s(body, "params_active")
    print(f"[active/token] main={act/1e9:,.2f}B (+mtp {s(mtp,'params_active')/1e9:,.2f}B if used)")
    exp = lambda r: "experts" in r["op"]
    print(f"[expert share] routed experts = {sum(r['params_stored'] for r in body if exp(r))/(tot_b)*100:.2f}% of main params")
    nonexp = sum(r["params_stored"] for r in body if not exp(r))
    print(f"[non-expert  ] stored = {nonexp/1e9:,.2f}B (incl. embed+lm_head)")
    print(f"[decode/token] weight bytes (exp {a.bits_expert}b / other {a.bits_other}b) = {s(body,'bytes_active')/1e9:,.2f} GB, "
          f"GDN state R+W = {s(body,'state_rw_bytes')/1e9:,.3f} GB, KV read @ctx={a.ctx} = {s(body,'kv_read_bytes')/1e9:,.3f} GB")
    print(f"[stored bytes] {s(body,'bytes_stored')/1e12:,.3f} TB (exp {a.bits_expert}b / other {a.bits_other}b)")

    agg = OrderedDict()
    for r in body:
        k = (r["kind"], r["op"])
        g = agg.setdefault(k, [0, r["in_dim"], r["out_dim"], r["n_mats"], 0, 0.0])
        g[0] += 1
        g[4] += r["params_stored"]
        g[5] += r["macs_per_tok"]
    print("\nkind / op : layers x (in,out,n_mats) -> params_stored, MACs/token")
    for (kind, op), g in agg.items():
        print(f"{kind:16s} {op:32s} x{g[0]:<3d} ({g[1]},{g[2]},{g[3]}) -> {g[4]/1e9:8.3f}B  {g[5]/1e9:8.3f}G")


if __name__ == "__main__":
    sys.exit(main())
