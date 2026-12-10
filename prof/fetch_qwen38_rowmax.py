#!/usr/bin/env python3
"""Samples the row maxima of Qwen3.8 expert gate_up_proj tensors with small HTTP Range requests (network access, needs the owner's approval).

For every (layer, expert) it reads NRUN runs of RUNLEN consecutive channels at random aligned positions, from the gate half (rows j) and the up half
(rows 2048 + j) of the fused gate_up_proj [512, 4096, 8192] BF16 tensor, and keeps ONLY the maximum absolute value of each row. The downloaded bytes are
discarded; the result is a small JSON that qwen38_dead_channel_stats.py analyses offline.
    layers 20 evenly spread over 0..91, 4 experts each (seeded), 8 runs x 8 channels x 2 halves x 16 KB = 2 MB per expert, about 160 MB in total.
usage: python3 -I fetch_qwen38_rowmax.py --index model.safetensors.index.json --hdr HDR_DIR --out rowmax.json [--layers 20 --experts 4] [--only L:E] [--dry-run]
The shard headers are cached in HDR_DIR as <shard>.header.json (same convention as the earlier E57/E64 downloads)."""
import argparse
import json
import random
import struct
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np

BASE = "https://huggingface.co/Qwen/Qwen3.8-2.4T-A95B/resolve/main/"
NRUN, RUNLEN, HALF, K = 8, 8, 2048, 8192
ROWB = K * 2
META = {}


def get(f, a, b, tries=4):
    last = None
    for i in range(tries):
        try:
            r = urllib.request.Request(BASE + f, headers={"Range": f"bytes={a}-{b}"})
            with urllib.request.urlopen(r, timeout=120) as x:
                assert x.status == 206, x.status
                META.setdefault("repo_commit", x.headers.get("x-repo-commit"))
                data = x.read()
            assert len(data) == b - a + 1, (len(data), b - a + 1)
            return data
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"range request failed {f} {a}-{b}: {last}")


def header(hdr, f):
    p = f"{hdr}/{f}.header.json"
    try:
        raw = open(p, "rb").read()
        n = len(raw)
    except FileNotFoundError:
        n = struct.unpack("<Q", get(f, 0, 7))[0]
        assert n < 20 * 1024 * 1024, n
        raw = get(f, 8, 8 + n - 1)
        open(p, "wb").write(raw)
    return json.loads(raw), 8 + n


def plan(layers, experts, seed=1):
    rng = random.Random(seed)
    ls = sorted({int(round(x)) for x in np.linspace(0, 91, layers)})
    out = []
    for L in ls:
        for e in sorted(rng.sample(range(512), experts)):
            starts = sorted(rng.sample(range(HALF // RUNLEN), NRUN))
            out.append((L, e, [s * RUNLEN for s in starts]))
    return out


def rowmax(blob):
    u = np.frombuffer(blob, dtype=np.uint16).astype(np.uint32) << 16
    a = np.abs(u.view(np.float32).reshape(-1, K))
    return a.max(axis=1).astype(np.float64).tolist()


def one(task, wm, hdr):
    L, e, starts = task
    name = f"model.layers.{L}.mlp.experts.gate_up_proj"
    f = wm[name]
    h, dstart = header(hdr, f)
    t = h[name]
    assert t["dtype"] == "BF16" and t["shape"] == [512, 4096, K], t
    a, b = t["data_offsets"]
    per = (b - a) // 512
    base = dstart + a + e * per
    res = {"gate": {}, "up": {}}
    nbytes = 0
    for half, off in (("gate", 0), ("up", HALF)):
        for s in starts:
            lo = base + (off + s) * ROWB
            blob = get(f, lo, lo + RUNLEN * ROWB - 1)
            nbytes += len(blob)
            for i, m in enumerate(rowmax(blob)):
                res[half][str(s + i)] = m
    return {"layer": L, "expert": e, "starts": starts, "shard": f, **res}, nbytes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", required=True)
    ap.add_argument("--hdr", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--layers", type=int, default=20)
    ap.add_argument("--experts", type=int, default=4)
    ap.add_argument("--only", help="L:E, a single expert (test run)")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    wm = json.load(open(a.index))["weight_map"]
    tasks = plan(a.layers, a.experts)
    if a.only:
        L, e = map(int, a.only.split(":"))
        tasks = [t for t in tasks if t[0] == L and t[1] == e] or [(L, e, plan(1, 1)[0][2])]
    per = 2 * NRUN * RUNLEN * ROWB
    print(f"{len(tasks)} experts, {per / 1e6:.2f} MB each, {len(tasks) * per / 1e6:.1f} MB in total; layers {sorted({t[0] for t in tasks})}")
    if a.dry_run:
        return 0
    t0 = time.time()
    results, total = [], 0
    with ThreadPoolExecutor(max_workers=a.threads) as ex:
        for i, (r, nb) in enumerate(ex.map(lambda t: one(t, wm, a.hdr), tasks)):
            results.append(r)
            total += nb
            if (i + 1) % 8 == 0 or i + 1 == len(tasks):
                print(f"  {i + 1}/{len(tasks)} experts, {total / 1e6:.1f} MB, {time.time() - t0:.0f} s", flush=True)
    json.dump({"meta": {"repo_commit": META.get("repo_commit"), "nrun": NRUN, "runlen": RUNLEN, "bytes": total, "seed": 1,
                        "note": "row maxima of sampled gate_up_proj rows; downloaded bytes discarded"}, "experts": results}, open(a.out, "w"))
    print("total bytes", total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
