#!/usr/bin/env python3
"""Static batch-1 decode budget; no weights, GPU, network, or RTL execution.

Selected dimensions were transcribed from the official inference/config.json,
and formulas inspected in inference/model.py. This is our cost model, not a
copy of the upstream implementation. Traffic assumes no inter-token weight
cache and ideal reuse across query heads. See docs/DEEPSEEK_PROFILE_ANALYSIS.md.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

REVISION = '314113f8a7dadb388215396ba5fbee2c610a04d6'
D, F, L, H, HD, Q, G, O = 5120, 2304, 40, 64, 512, 1280, 8, 1024
E, K, V, HC = 384, 6, 129280, 4
KV_SOURCES = (2, 8, 14, 20)
INDEX_SOURCES = (2, 8, 14, 20, 24, 28, 32, 36)


def weight_bytes(m, n, dtype):
    if dtype == 'fp4':
        return m * ((n + 1) // 2) + m * ((n + 31) // 32)
    if dtype == 'fp8':
        return m * n + ((m + 31) // 32) * ((n + 31) // 32)
    return m * n * {'bf16': 2, 'fp32': 4}[dtype]


def matrix_rows():
    rows = []

    def add(name, m, n, calls, copies, dtype):
        b = weight_bytes(m, n, dtype)
        rows.append(dict(operator=name, m=m, n=n, calls_per_decode=calls,
                         stored_copies=copies, reference_weight_dtype=dtype,
                         mac_per_decode=m*n*calls,
                         cold_weight_bytes_per_decode=b*calls,
                         resident_weight_bytes=b*copies))

    add('routed.w1+w3', F, D, L*K*2, L*E*2, 'fp4')
    add('routed.w2', D, F, L*K, L*E, 'fp4')
    add('shared.w1+w3', F, D, L*2, L*2, 'fp8')
    add('shared.w2', D, F, L, L, 'fp8')
    add('attention.q_a', Q, D, L, L, 'fp8')
    add('attention.q_b', H*HD, Q, L, L, 'fp8')
    add('attention.window_kv', HD, D, L, L, 'fp8')
    # Grouped output is block diagonal, not one dense [G*O, H*HD].
    add('attention.o_a.group', O, H*HD//G, L*G, L*G, 'bf16')
    add('attention.o_b', D, G*O, L, L, 'fp8')
    add('router', E, D, L, L, 'bf16')
    add('compress.ratio2.kv+gate', HD, D, 3*2, 3*2, 'fp32')
    add('compress.ratio1.kv', HD, D, 1, 1, 'bf16')
    add('index.q', 32*128, Q, 8, 8, 'fp8')
    add('index.weights', 32, D, 8, 8, 'bf16')
    # At even context lengths all four sources emit an entry. Odd lengths emit
    # only the decoder entry; this table is the even-context case.
    add('index.key', 128, HD, 4, 4, 'bf16')
    add('engram.projection', D*(HC+1), 3*8*256, 2, 2, 'fp8')
    add('hc.mix', (2+HC)*HC, HC*D, 2*L, 2*L, 'fp32')
    add('lm_head', V, D, 1, 1, 'fp32')
    return rows


def context_budget(t):
    if t <= 0:
        raise ValueError('context must be positive')
    enc = t // 2
    main_entries = 3*enc + t
    # Main KV: 512 FP4 values + one byte scale per 16. Index K:
    # 128 FP4 values + one byte scale per 32. Packed layout is a proposal.
    main_b, index_b, window_b = 288, 68, 528
    win = min(t, 128)
    selected = 18*min(512, enc) + 20*min(512, t)
    all_positions = 3*enc + 5*t
    candidate_positions = 3*enc + t + 4*min(t, 2048*8)
    return dict(context=t,
        packed_global_kv_bytes=main_entries*(main_b+index_b),
        reference_global_kv_bytes=main_entries*(HD+128)*2,
        packed_window_capacity_bytes=L*128*window_b,
        reference_window_capacity_bytes=L*128*HD*2,
        attention_mac=2*H*HD*(L*win+selected),
        reference_index_mac=32*128*all_positions,
        candidate_only_index_mac=32*128*candidate_positions,
        packed_selected_kv_read_bytes=selected*main_b + L*win*window_b,
        packed_candidate_index_read_bytes=candidate_positions*index_b,
        reference_index_read_bytes=all_positions*128*2,
        # torch.cat([window, compressed]) copies the entire prefix per CSA2
        # layer. Count compressed input read + output write; omit window part.
        reference_concat_compressed_copy_bytes=2*HD*2*(18*enc+20*t),
        reference_largest_index_score_tensor_bytes=32*t*4)


def summary():
    rows = matrix_rows()
    return dict(evidence='static calculation; not model or RTL execution',
        revision=REVISION,
        scope='text batch1 decode, even context, no DSpark/vision',
        matrix_mac_per_decode=sum(r['mac_per_decode'] for r in rows),
        matrix_cold_weight_bytes_per_decode=sum(r['cold_weight_bytes_per_decode'] for r in rows),
        enumerated_matrix_resident_bytes=sum(r['resident_weight_bytes'] for r in rows),
        # Engram lookup has row scales, unlike fp8 matrix block scales.
        engram_table_bytes=sum((384006168, 384016682))*(256+256//32),
        engram_lookup_bytes_per_decode=2*3*8*(256+256//32),
        embedding_table_bytes=V*D*2,
        embedding_lookup_bytes_per_decode=D*2,
        residual_bf16_bytes=HC*D*2,
        query_bf16_bytes=H*HD*2,
        logits_fp32_bytes=V*4,
        omitted='norm/bias/sink parameters, nonlinear/reduction/quantization ops, temporary traffic, allocator and padding, tokenizer, DSpark, vision')


def validate(s, contexts):
    """Independent arithmetic anchors; protects key layout/shape distinctions."""
    if s['matrix_mac_per_decode'] != 16129982464:
        raise ValueError('matrix MAC inventory differs from reviewed anchor')
    if s['engram_lookup_bytes_per_decode'] != 12672:
        raise ValueError('Engram row/scale accounting differs')
    for c in contexts:
        t = c['context']
        if t % 2 == 0 and c['packed_global_kv_bytes'] != 890*t:
            raise ValueError('packed KV storage must be 890 bytes/token at even contexts')
        if c['candidate_only_index_mac'] > c['reference_index_mac']:
            raise ValueError('candidate restriction increased work')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--csv', type=Path, help='write matrix inventory')
    p.add_argument('--check', action='store_true')
    p.add_argument('--mutate', choices=['kv-scale', 'expert-topk', 'grouped-output'],
                   help='deliberately corrupt computed output before validation; requires --check')
    args = p.parse_args()
    if args.mutate and not args.check:
        p.error('--mutate requires --check')
    s = summary()
    cs = [context_budget(t) for t in (128, 4096, 32768, 131072, 1048576)]
    if args.mutate == 'kv-scale':
        cs[0]['packed_global_kv_bytes'] -= 32*(3*64+128)
    elif args.mutate == 'expert-topk':
        s['matrix_mac_per_decode'] -= L*3*D*F
    elif args.mutate == 'grouped-output':
        s['matrix_mac_per_decode'] += L*(G-1)*H*HD*O
    if args.check:
        validate(s, cs)
    if args.csv:
        rows = matrix_rows()
        with args.csv.open('w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
    print(json.dumps(dict(summary=s, contexts=cs), indent=2))
    if args.check:
        print('STATIC CHECK PASS (not model/RTL verification)', file=sys.stderr)


if __name__ == '__main__':
    main()
