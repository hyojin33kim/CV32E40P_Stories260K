#!/usr/bin/env python3
"""Compare the transcribed Qwen3.8 config and the operator map with the ORIGINAL files (nothing measured).

The original files are read from directories given on the command line; they are never copied into the repository.
  --orig DIR  holds config.json and model.safetensors.index.json (as published)
  --hdr  DIR  holds <shard>.header.json = the JSON header of a safetensors shard (8-byte length, then JSON)

O1  every key of prof/qwen38_config.json equals the original config.json value
O2  layer_types follows "every 4th layer is full attention" and each layer's tensor family agrees with it
O3  the index tensor-name set equals the set derived independently from the config (1609 names, 213 shards)
O4  every tensor found in the headers is BF16 with the shape derived independently from the config
O5  sum of derived shapes x 2 bytes == index metadata total_size (closed form, independent of the operator map)
O6  header shapes agree with prof/qwen38_opmap.csv (in_dim x out_dim x n_mats) for the mapped operators
--selftest additionally applies 9 in-memory mutations; each must make one of the checks fail.
usage: python3 -I check_qwen38_original.py --orig DIR --hdr DIR [--selftest]
"""
import argparse
import copy
import csv
import glob
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PIN_TOTAL_SIZE = 4892365451008        # value quoted by the owner; compared with the original index here
PIN_TENSORS, PIN_SHARDS = 1609, 213


def derive(cfg):
    """Expected {tensor name: shape} from the config alone (no operator map, no headers)."""
    H, V = cfg["hidden_size"], cfg["vocab_size"]
    E, I = cfg["num_experts"], cfg["moe_intermediate_size"]
    Is = cfg["shared_expert_intermediate_size"]
    nh, nkv, hd = cfg["num_attention_heads"], cfg["num_key_value_heads"], cfg["head_dim"]
    nk, kd = cfg["linear_num_key_heads"], cfg["linear_key_head_dim"]
    nv, vd = cfg["linear_num_value_heads"], cfg["linear_value_head_dim"]
    qkv = 2 * nk * kd + nv * vd
    conv = cfg["linear_conv_kernel_dim"]
    kinds = cfg["layer_types"]
    out = {"model.embed_tokens.weight": [V, H], "model.norm.weight": [H], "lm_head.weight": [V, H]}

    def block(p, full):
        t = {p + "input_layernorm.weight": [H], p + "post_attention_layernorm.weight": [H],
             p + "mlp.gate.weight": [E, H], p + "mlp.experts.gate_up_proj": [E, 2 * I, H],
             p + "mlp.experts.down_proj": [E, H, I], p + "mlp.shared_expert.gate_proj.weight": [Is, H],
             p + "mlp.shared_expert.up_proj.weight": [Is, H], p + "mlp.shared_expert.down_proj.weight": [H, Is],
             p + "mlp.shared_expert_gate.weight": [1, H]}
        if full:
            t.update({p + "self_attn.q_proj.weight": [2 * nh * hd, H], p + "self_attn.k_proj.weight": [nkv * hd, H],
                      p + "self_attn.v_proj.weight": [nkv * hd, H], p + "self_attn.o_proj.weight": [H, nh * hd],
                      p + "self_attn.q_norm.weight": [hd], p + "self_attn.k_norm.weight": [hd]})
        else:
            t.update({p + "linear_attn.A_log": [nv], p + "linear_attn.dt_bias": [nv],
                      p + "linear_attn.conv1d.weight": [qkv, 1, conv], p + "linear_attn.in_proj_a.weight": [nv, H],
                      p + "linear_attn.in_proj_b.weight": [nv, H], p + "linear_attn.in_proj_qkv.weight": [qkv, H],
                      p + "linear_attn.in_proj_z.weight": [nv * vd, H], p + "linear_attn.norm.weight": [vd],
                      p + "linear_attn.out_proj.weight": [H, nv * vd]})
        return t

    for i, k in enumerate(kinds):
        out.update(block(f"model.layers.{i}.", k == "full_attention"))
    if cfg["mtp_num_hidden_layers"] == 1:           # the MTP block is a full-attention + MoE layer (names confirmed)
        out.update(block("mtp.layers.0.", True))
        out.update({"mtp.fc.weight": [H, 2 * H], "mtp.norm.weight": [H],
                    "mtp.pre_fc_norm_embedding.weight": [H], "mtp.pre_fc_norm_hidden.weight": [H]})
    return out


# header tensor name suffix -> (operator name in the opmap, tensor suffixes whose sizes add up to the operator)
OPMAP_LINK = {
    "linear_attn.in_proj_qkv.weight": ("linear_attn.in_proj_qkv", ["linear_attn.in_proj_qkv.weight"]),
    "linear_attn.in_proj_z.weight": ("linear_attn.in_proj_z", ["linear_attn.in_proj_z.weight"]),
    "linear_attn.in_proj_a.weight": ("linear_attn.in_proj_a", ["linear_attn.in_proj_a.weight"]),
    "linear_attn.in_proj_b.weight": ("linear_attn.in_proj_b", ["linear_attn.in_proj_b.weight"]),
    "linear_attn.out_proj.weight": ("linear_attn.out_proj", ["linear_attn.out_proj.weight"]),
    "linear_attn.conv1d.weight": ("linear_attn.conv1d(depthwise)", ["linear_attn.conv1d.weight"]),
    "self_attn.q_proj.weight": ("self_attn.q_proj(+gate)", ["self_attn.q_proj.weight"]),
    "self_attn.k_proj.weight": ("self_attn.k_proj", ["self_attn.k_proj.weight"]),
    "self_attn.v_proj.weight": ("self_attn.v_proj", ["self_attn.v_proj.weight"]),
    "self_attn.o_proj.weight": ("self_attn.o_proj", ["self_attn.o_proj.weight"]),
    "mlp.gate.weight": ("mlp.gate(router)", ["mlp.gate.weight"]),
    "mlp.experts.gate_up_proj": ("mlp.experts.gate_up_proj", ["mlp.experts.gate_up_proj"]),
    "mlp.experts.down_proj": ("mlp.experts.down_proj", ["mlp.experts.down_proj"]),
    "mlp.shared_expert.down_proj.weight": ("mlp.shared_expert.down_proj", ["mlp.shared_expert.down_proj.weight"]),
    "mlp.shared_expert_gate.weight": ("mlp.shared_expert_gate", ["mlp.shared_expert_gate.weight"]),
}


def load_opmap(path):
    rows = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows[(r["layer"], r["op"])] = int(r["in_dim"]) * int(r["out_dim"]) * int(r["n_mats"])
    return rows


def prod(s):
    return math.prod(s)


def run_checks(pin, orig, idx, hdrs, opmap):
    stats = {}
    for k, v in pin.items():                                                       # O1
        if not k.startswith("_"):
            assert orig.get(k, "<missing>") == v, f"O1 {k}: transcribed {v!r} vs original {orig.get(k, '<missing>')!r}"
    n = orig["num_hidden_layers"]
    lt = orig["layer_types"]
    full_rule = ["full_attention" if (i + 1) % orig["full_attention_interval"] == 0 else "linear_attention"
                 for i in range(n)]
    assert lt == full_rule, "O2 layer_types differs from the every-4th-layer rule"                  # O2
    wm = idx["weight_map"]
    for i in range(n):
        has_full = f"model.layers.{i}.self_attn.q_proj.weight" in wm
        has_lin = f"model.layers.{i}.linear_attn.in_proj_qkv.weight" in wm
        assert has_full == (lt[i] == "full_attention") and has_lin == (lt[i] == "linear_attention"), \
            f"O2 layer {i}: tensor family disagrees with layer_types"
    want = derive(orig)
    assert set(wm) == set(want), (f"O3 name sets differ: missing from index {sorted(set(want) - set(wm))[:3]}, "
                                  f"unexpected {sorted(set(wm) - set(want))[:3]}")                  # O3
    assert len(wm) == PIN_TENSORS, f"O3 tensor count {len(wm)} != {PIN_TENSORS}"
    assert len(set(wm.values())) == PIN_SHARDS, f"O3 shard count {len(set(wm.values()))} != {PIN_SHARDS}"
    for name, h in hdrs.items():                                                   # O4
        assert name in want, f"O4 header tensor {name} not derived from config"
        assert h["dtype"] == "BF16", f"O4 {name} dtype {h['dtype']}"
        assert h["shape"] == want[name], f"O4 {name} shape {h['shape']} != derived {want[name]}"
    kinds = {"embed_tokens": 0, "lm_head": 0, "linear_attn": 0, "self_attn": 0, "mlp.gate.weight": 0,
             "experts.gate_up_proj": 0, "mtp.fc": 0}
    for name in hdrs:
        for k in kinds:
            kinds[k] += k in name
    assert all(v > 0 for v in kinds.values()), f"O4 header coverage missing a family: {kinds}"
    total = 2 * sum(prod(s) for s in want.values())                                # O5
    assert total == idx["metadata"]["total_size"], f"O5 derived bytes {total} != total_size {idx['metadata']['total_size']}"
    assert idx["metadata"]["total_size"] == PIN_TOTAL_SIZE, "O5 total_size differs from the quoted value"
    linked = 0
    for name, h in hdrs.items():                                                   # O6
        m = re.match(r"(?:model\.layers\.(\d+)|mtp\.layers\.(0))\.(.+)$", name)
        if not m:
            continue
        layer = m.group(1) if m.group(1) is not None else "mtp0"
        suffix = m.group(3)
        if suffix not in OPMAP_LINK:
            continue
        op, _ = OPMAP_LINK[suffix]
        assert (layer, op) in opmap, f"O6 operator ({layer}, {op}) not in the operator map"
        assert opmap[(layer, op)] == prod(h["shape"]), \
            f"O6 {name}: header {prod(h['shape'])} params vs operator map {opmap[(layer, op)]}"
        linked += 1
    for layer, a, b in (("mtp0", "mtp.fc.weight", "mtp.fc(2H->H)"), ("embed", "model.embed_tokens.weight", "embed_tokens"),
                        ("head", "lm_head.weight", "lm_head")):
        if a in hdrs:
            assert opmap[(layer, b)] == prod(hdrs[a]["shape"]), f"O6 {a} vs operator map"
            linked += 1
    assert linked > 0, "O6 linked no tensors"
    stats.update(tensors=len(wm), shards=len(set(wm.values())), header_tensors=len(hdrs), opmap_links=linked,
                 total_size=idx["metadata"]["total_size"], derived_params=total // 2)
    return stats


def mutations(pin, orig, idx, hdrs, opmap):
    def m1(): o = copy.deepcopy(orig); o["hidden_size"] = 8190; return pin, o, idx, hdrs, opmap
    def m2(): o = copy.deepcopy(orig); o["layer_types"][3] = "linear_attention"; return pin, o, idx, hdrs, opmap
    def m3(): i = copy.deepcopy(idx); i["metadata"]["total_size"] += 2; return pin, orig, i, hdrs, opmap
    def m4(): i = copy.deepcopy(idx); del i["weight_map"]["mtp.fc.weight"]; return pin, orig, i, hdrs, opmap
    def m5(): h = copy.deepcopy(hdrs); h["model.layers.3.self_attn.q_proj.weight"]["shape"] = [16384, 8192]; return pin, orig, idx, h, opmap
    def m6(): h = copy.deepcopy(hdrs); h["lm_head.weight"]["dtype"] = "F16"; return pin, orig, idx, h, opmap
    def m7(): h = copy.deepcopy(hdrs); h["mtp.fc.weight"]["shape"] = [8192, 8192]; return pin, orig, idx, h, opmap
    def m8(): o = copy.deepcopy(opmap); o[("3", "self_attn.q_proj(+gate)")] += 1; return pin, orig, idx, hdrs, o
    def m9(): p = dict(pin); p["num_experts_per_tok"] = 8; return p, orig, idx, hdrs, opmap
    return [("O1 hidden_size 8192->8190", m1), ("O2 layer 3 made linear", m2), ("O5 total_size +2", m3),
            ("O3 index drops mtp.fc.weight", m4), ("O4 q_proj shape halved", m5), ("O4 lm_head dtype F16", m6),
            ("O4 mtp.fc shape H x H", m7), ("O6 operator map q_proj +1", m8), ("O1 pinned top-k 10->8", m9)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--orig", required=True)
    ap.add_argument("--hdr", required=True)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    pin = json.load(open(os.path.join(HERE, "qwen38_config.json"), encoding="utf-8"))
    orig = json.load(open(os.path.join(a.orig, "config.json"), encoding="utf-8"))
    idx = json.load(open(os.path.join(a.orig, "model.safetensors.index.json"), encoding="utf-8"))
    hdrs = {}
    for p in sorted(glob.glob(os.path.join(a.hdr, "*.header.json"))):
        for k, v in json.load(open(p, encoding="utf-8")).items():
            if k != "__metadata__":
                hdrs[k] = {"dtype": v["dtype"], "shape": v["shape"]}
    opmap = load_opmap(os.path.join(HERE, "qwen38_opmap.csv"))
    st = run_checks(pin, orig, idx, hdrs, opmap)
    print("O1-O6 OK:", json.dumps(st))
    if a.selftest:
        bad = 0
        for label, mk in mutations(pin, orig, idx, hdrs, opmap):
            try:
                run_checks(*mk())
            except AssertionError as e:
                print(f"  mutation detected: {label} -> {str(e)[:70]}")
            else:
                print(f"  MUTATION MISSED: {label}")
                bad += 1
        assert bad == 0, f"{bad} mutation(s) not detected"
        print("selftest OK: 9/9 mutations detected")


if __name__ == "__main__":
    sys.exit(main())
