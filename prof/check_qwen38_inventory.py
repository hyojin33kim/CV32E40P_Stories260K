#!/usr/bin/env python3
"""Check the Qwen3.8-2.4T-A95B operator inventory against an independent closed form and an oracle.

Theory-level, no weights, nothing measured. Oracle = total_size of the HF model.safetensors.index.json
(4,892,365,451,008 B, 2 B/param) as quoted in the handoff -- NOT re-read from the original file (HF access
is blocked here); config.json is a transcription. So "oracle matches" means "transcribed config and quoted
total_size agree", not "the original files were checked".

Checks (all must hold):
  C1  pinned model constants (lesson R15: the per-model list below) equal the config
  C2  closed-form parameter total (written here from the config, independent of the generator) == oracle/2
  C3  generator opmap total params == C2, diff 0 (and main + mtp split)
  C4  closed-form active params/token and decode weight bytes == opmap sums
  C5  inventory CSV aggregates == opmap (resident bytes, cold bytes, MACs, calls)
  C6  committed opmap/inventory are byte-identical to a fresh regeneration
Then deliberate faults (mutations) must each be detected.
usage: python3 -I check_qwen38_inventory.py [--no-mutations]
"""
import argparse
import csv
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "qwen38_config.json")
OPMAP = os.path.join(HERE, "qwen38_opmap.csv")
INVENTORY = os.path.join(HERE, "qwen38_matrix_inventory.csv")
GEN = os.path.join(HERE, "qwen38_config2opmap.py")
INV = os.path.join(HERE, "qwen38_inventory.py")

ORACLE_TOTAL_BYTES = 4_892_365_451_008
ORACLE_DTYPE_BYTES = 2
DEFAULT_FLAGS = dict(bits_expert=4, bits_other=8, no_mtp_fc=False, ctx=8192)

# Model-specific constants (R15). Changing the model means changing this table on purpose.
PINNED = dict(num_hidden_layers=92, hidden_size=8192, vocab_size=248320, tie_word_embeddings=False,
              num_attention_heads=64, num_key_value_heads=4, head_dim=256, full_attention_interval=4,
              linear_num_key_heads=16, linear_key_head_dim=128, linear_num_value_heads=128,
              linear_value_head_dim=128, linear_conv_kernel_dim=4, num_experts=512,
              num_experts_per_tok=10, moe_intermediate_size=2048, shared_expert_intermediate_size=2048,
              mtp_num_hidden_layers=1)


def closed_form(c, mtp_fc=True):
    """Independent parameter count from the config (shapes after transformers qwen3_5_moe)."""
    H, L, V = c["hidden_size"], c["num_hidden_layers"], c["vocab_size"]
    nh, nkv, hd = c["num_attention_heads"], c["num_key_value_heads"], c["head_dim"]
    nk, kd, nv, vd = (c["linear_num_key_heads"], c["linear_key_head_dim"],
                      c["linear_num_value_heads"], c["linear_value_head_dim"])
    cw, E, K = c["linear_conv_kernel_dim"], c["num_experts"], c["num_experts_per_tok"]
    I, Is = c["moe_intermediate_size"], c["shared_expert_intermediate_size"]
    conv = 2 * nk * kd + nv * vd
    attn = H * nh * hd * 2 + 2 * H * nkv * hd + nh * hd * H + 2 * H + 2 * hd
    gdn = (H * conv + H * nv * vd + 2 * H * nv + conv * cw + nv * vd * H + 2 * H + vd + 2 * nv)
    moe_shared_part = H * E + 3 * H * Is + H            # router + shared expert + its gate
    moe_routed = E * 3 * H * I
    n_full = sum(1 for i in range(L) if (i + 1) % c["full_attention_interval"] == 0)
    n_gdn = L - n_full
    main = (n_full * attn + n_gdn * gdn + L * (moe_shared_part + moe_routed) + V * H + H * V + H)
    mtp = c["mtp_num_hidden_layers"] * (attn + moe_shared_part + moe_routed +
                                        ((2 * H * H + 3 * H) if mtp_fc else 0))
    active_main = (n_full * attn + n_gdn * gdn + L * (moe_shared_part + K * 3 * H * I) + H * V + H)
    return dict(main=main, mtp=mtp, total=main + mtp, active_main=active_main, n_full=n_full, n_gdn=n_gdn,
                expert_active=L * K * 3 * H * I)


def rows_of(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def generate(cfg_path, out_dir, flags):
    """Run the generator and the inventory aggregator as separate processes (no shared state)."""
    op = os.path.join(out_dir, "opmap.csv")
    inv = os.path.join(out_dir, "inventory.csv")
    cmd = [sys.executable, "-I", GEN, "--config", cfg_path, "--out", op, "--ctx", str(flags["ctx"]),
           "--bits-expert", str(flags["bits_expert"]), "--bits-other", str(flags["bits_other"])]
    if flags["no_mtp_fc"]:
        cmd.append("--no-mtp-fc")
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable, "-I", INV, "--opmap", op, "--out", inv], check=True,
                   stdout=subprocess.DEVNULL)
    return op, inv


def check(cfg_path, opmap_path, inv_path, flags, pin=True, oracle_dtype_bytes=ORACLE_DTYPE_BYTES,
          regen_compare=True):
    with open(cfg_path, encoding="utf-8") as f:
        c = json.load(f)
    if pin:                                                                    # C1
        for k, v in PINNED.items():
            assert c[k] == v, f"C1 pinned constant {k}: config {c[k]} != {v}"
    cf = closed_form(c)
    assert ORACLE_TOTAL_BYTES % oracle_dtype_bytes == 0
    oracle = ORACLE_TOTAL_BYTES // oracle_dtype_bytes
    assert cf["total"] == oracle, f"C2 closed form {cf['total']} != oracle {oracle}"
    ops = rows_of(opmap_path)
    body = [r for r in ops if not r["layer"].startswith("mtp")]
    mtp = [r for r in ops if r["layer"].startswith("mtp")]
    s = lambda rs, k: sum(float(r[k]) for r in rs)
    assert s(body, "params_stored") == cf["main"], "C3 main params"
    assert s(mtp, "params_stored") == cf["mtp"], "C3 mtp params"
    assert s(ops, "params_stored") - oracle == 0, "C3 total diff"
    assert s(body, "params_active") == cf["active_main"], "C4 active params"
    be, bo = flags["bits_expert"], flags["bits_other"]
    exp_active_bytes = cf["expert_active"] * be / 8
    assert s([r for r in body if "experts" in r["op"]], "bytes_active") == exp_active_bytes, "C4 expert bytes"
    nonexp_active = cf["active_main"] - cf["expert_active"]
    assert s([r for r in body if "experts" not in r["op"]], "bytes_active") == nonexp_active * bo / 8, \
        "C4 non-expert bytes"
    inv = rows_of(inv_path)                                                    # C5
    assert len(inv) == len({r["operator"] for r in inv}), "C5 duplicate operator"
    main_inv = [r for r in inv if not r["operator"].startswith("mtp.")]
    assert s(inv, "resident_weight_bytes") == s(ops, "bytes_stored"), "C5 resident"
    assert s(main_inv, "cold_weight_bytes_per_decode") == s(body, "bytes_active"), "C5 cold"
    assert s(inv, "mac_per_decode") == s(ops, "macs_per_tok"), "C5 macs"
    routed = [r for r in main_inv if "experts" in r["operator"]]
    assert {r["calls_per_decode"] for r in routed} == {str(cf["n_full"] * c["num_experts_per_tok"]),
                                                       str(cf["n_gdn"] * c["num_experts_per_tok"]),
                                                       }, "C5 routed calls"
    assert all(r["reference_weight_dtype"] == "fp4" for r in routed), "C5 expert dtype label"
    if regen_compare:                                                          # C6
        with tempfile.TemporaryDirectory() as d:
            op2, inv2 = generate(cfg_path, d, flags)
            for a, b, n in ((opmap_path, op2, "opmap"), (inv_path, inv2, "inventory")):
                with open(a, "rb") as fa, open(b, "rb") as fb:
                    assert fa.read() == fb.read(), f"C6 {n} differs from fresh regeneration"
    return cf


def expect_fail(name, fn):
    try:
        fn()
    except AssertionError as e:
        print(f"  mutation DETECTED  {name}: {e}")
        return True
    print(f"  mutation MISSED    {name}")
    return False


def mutate_config(base, **kv):
    c = dict(base)
    c.update(kv)
    return c


def run_mutations():
    with open(CONFIG, encoding="utf-8") as f:
        base = json.load(f)
    results = []
    with tempfile.TemporaryDirectory() as d:
        # Config mutations: the pin is switched OFF so the oracle/closed-form itself must catch them.
        for name, kv in (("num_experts 512->256", dict(num_experts=256)),
                         ("moe_intermediate_size 2048->2047", dict(moe_intermediate_size=2047)),
                         ("linear_num_value_heads 128->64", dict(linear_num_value_heads=64)),
                         ("num_hidden_layers 92->88", dict(num_hidden_layers=88))):
            cp = os.path.join(d, "c.json")
            with open(cp, "w") as f:
                json.dump(mutate_config(base, **kv), f)
            op, inv = generate(cp, d, DEFAULT_FLAGS)
            results.append(expect_fail(name + " (pin off)", lambda: check(cp, op, inv, DEFAULT_FLAGS, pin=False)))
            results.append(expect_fail(name + " (pin on)", lambda: check(cp, op, inv, DEFAULT_FLAGS, pin=True)))
        # dtype bytes: oracle bytes/param 2 -> 1 (the total no longer matches the parameter count)
        results.append(expect_fail("oracle dtype bytes 2->1", lambda: check(
            CONFIG, OPMAP, INVENTORY, DEFAULT_FLAGS, oracle_dtype_bytes=1, regen_compare=False)))
        # dtype bytes: storage bits changed in the generator, checker still expects 4/8
        for name, fl in (("expert bits 4->8", dict(DEFAULT_FLAGS, bits_expert=8)),
                         ("non-expert bits 8->16", dict(DEFAULT_FLAGS, bits_other=16))):
            op, inv = generate(CONFIG, d, fl)
            results.append(expect_fail(name, lambda: check(CONFIG, op, inv, DEFAULT_FLAGS)))
        # MTP fc + inferred norms removed
        fl = dict(DEFAULT_FLAGS, no_mtp_fc=True)
        op, inv = generate(CONFIG, d, fl)
        results.append(expect_fail("MTP fc removed", lambda: check(CONFIG, op, inv, DEFAULT_FLAGS)))
        # Tampered committed files: one number in opmap / inventory changed
        for name, src, which in (("opmap tampered", OPMAP, "op"), ("inventory tampered", INVENTORY, "inv")):
            with open(src, newline="", encoding="utf-8") as f:
                text = f.read()
            bad = text.replace("167772160", "167772161", 1) if which == "op" else text.replace("11576279040", "11576279041", 1)
            assert bad != text
            p = os.path.join(d, "t.csv")
            with open(p, "w", newline="", encoding="utf-8") as f:
                f.write(bad)
            o, i = (p, INVENTORY) if which == "op" else (OPMAP, p)
            results.append(expect_fail(name, lambda: check(CONFIG, o, i, DEFAULT_FLAGS)))
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-mutations", action="store_true")
    a = ap.parse_args()
    cf = check(CONFIG, OPMAP, INVENTORY, DEFAULT_FLAGS)
    print(f"OK  C1-C6: total {cf['total']:,} params (main {cf['main']:,} + mtp {cf['mtp']:,}) == oracle "
          f"{ORACLE_TOTAL_BYTES:,} B / {ORACLE_DTYPE_BYTES}; diff 0")
    print(f"    active/token (main) {cf['active_main']:,} params; layers full_attn {cf['n_full']} + gdn {cf['n_gdn']}")
    if a.no_mutations:
        return 0
    res = run_mutations()
    print(f"mutations detected {sum(res)}/{len(res)}")
    return 0 if all(res) else 1


if __name__ == "__main__":
    sys.exit(main())
