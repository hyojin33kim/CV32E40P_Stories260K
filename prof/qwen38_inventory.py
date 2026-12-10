#!/usr/bin/env python3
"""Aggregate qwen38_opmap.csv (per layer) into prof/qwen38_matrix_inventory.csv.

Columns follow prof/deepseek_matrix_inventory.csv (m = output dim, n = input dim, as in the DeepSeek file):
  operator, m, n, calls_per_decode, stored_copies, reference_weight_dtype,
  mac_per_decode, cold_weight_bytes_per_decode, resident_weight_bytes
One row per (kind, op) over all layers; MTP rows are kept apart ("mtp." prefix) and are not in the
main decode totals. reference_weight_dtype is the PROPOSED storage (routed experts fp4, everything else fp8),
not the checkpoint dtype (the checkpoint total_size oracle assumes 2 bytes/param).
Not carried over: GDN state R/W and KV read bytes (they stay in qwen38_opmap.csv).
Theory-level inventory from a transcribed config; no weights, nothing measured.
usage: python3 -I qwen38_inventory.py --opmap qwen38_opmap.csv --out qwen38_matrix_inventory.csv
"""
import argparse
import csv
import sys
from collections import OrderedDict

COLS = ["operator", "m", "n", "calls_per_decode", "stored_copies", "reference_weight_dtype",
        "mac_per_decode", "cold_weight_bytes_per_decode", "resident_weight_bytes"]
KIND_PREFIX = {"full_attention": "full_attn", "linear_attention": "gdn"}


def operator_name(row):
    layer = row["layer"]
    op = row["op"]
    if op == "norms/small" and row["note"].startswith("inferred"):
        op = "mtp.fc.norms/small"  # inferred MTP fc norms (3H): kept apart from the attention norms
    if layer.startswith("mtp"):
        return op if op.startswith("mtp.") else "mtp." + op
    if layer in ("embed", "head"):
        return op
    return KIND_PREFIX[row["kind"]] + "." + op


def dtype_of(row):
    if float(row["params_stored"]) == 0:
        return "none"
    return "fp4" if "experts" in row["op"] else "fp8"


def aggregate(opmap_path):
    agg = OrderedDict()
    with open(opmap_path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            k = operator_name(r)
            g = agg.get(k)
            if g is None:
                g = agg[k] = dict(operator=k, m=int(r["out_dim"]), n=int(r["in_dim"]), calls=0, copies=0,
                                  dtype=dtype_of(r), mac=0, cold=0.0, resident=0.0)
            assert (g["m"], g["n"], g["dtype"]) == (int(r["out_dim"]), int(r["in_dim"]), dtype_of(r)), \
                f"{k}: shape/dtype differs across layers"
            g["calls"] += int(r["n_active"])
            g["copies"] += int(r["n_mats"])
            g["mac"] += int(float(r["macs_per_tok"]))
            g["cold"] += float(r["bytes_active"])
            g["resident"] += float(r["bytes_stored"])
    rows = []
    for g in agg.values():
        rows.append([g["operator"], g["m"], g["n"], g["calls"], g["copies"], g["dtype"], g["mac"],
                     int(g["cold"]), int(g["resident"])])
    return rows


def write(rows, out):
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLS)
        w.writerows(rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--opmap", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    rows = aggregate(a.opmap)
    write(rows, a.out)
    print(f"{len(rows)} operators -> {a.out}")


if __name__ == "__main__":
    sys.exit(main())
