#!/usr/bin/env python3
"""Check analytical accounting, including deliberate accounting faults.

This does not execute the upstream model, a tokenizer, or RTL.
"""
import subprocess
import sys
from pathlib import Path

from deepseek_budget import context_budget, matrix_rows, summary, weight_bytes


def main():
    s = summary()
    rows = {r['operator']: r for r in matrix_rows()}
    # Independent dense GEMV accounting, deliberately not summing generated rows.
    ffn = 40*7*3*5120*2304
    attention = 40*(5120*1280 + 1280*32768 + 5120*512
                    + 32768*1024 + 8192*5120)
    other = 78643200 + 18350080 + 43515904 + 314572800 + 39321600 + 661913600
    assert s['matrix_mac_per_decode'] == ffn + attention + other
    assert s['matrix_cold_weight_bytes_per_decode'] == 15729942528
    assert rows['routed.w2']['stored_copies'] == 15360
    assert rows['routed.w2']['calls_per_decode'] == 240
    assert rows['attention.o_a.group']['mac_per_decode'] == 1342177280
    assert weight_bytes(1, 33, 'fp4') == 19  # packed nibble plus two scale bytes
    assert weight_bytes(33, 33, 'fp8') == 1093  # four block scales
    assert s['engram_table_bytes'] == 202758032400
    assert s['engram_lookup_bytes_per_decode'] == 12672
    assert context_budget(1)['packed_global_kv_bytes'] == 356
    assert context_budget(2)['packed_global_kv_bytes'] == 1780
    assert context_budget(1048576)['packed_global_kv_bytes'] == 933232640
    assert context_budget(1048576)['reference_global_kv_bytes'] == 3355443200
    assert context_budget(4096)['candidate_only_index_mac'] == context_budget(4096)['reference_index_mac']
    assert context_budget(1048576)['candidate_only_index_mac'] == 11005853696
    assert context_budget(1048576)['reference_index_mac'] == 27917287424
    assert context_budget(32768)['attention_mac'] == context_budget(1048576)['attention_mac']
    try:
        context_budget(0)
    except ValueError:
        pass
    else:
        raise AssertionError('zero context accepted')
    print('ARITHMETIC PASS: independent sums, grouped output, expert calls/storage, scale padding, lookup bytes, context boundaries')
    script = Path(__file__).with_name('deepseek_budget.py')
    normal = subprocess.run([sys.executable, str(script), '--check'], capture_output=True, text=True)
    assert normal.returncode == 0, normal.stderr
    print('NORMAL CLI PASS')
    for mutation, expected in (
        ('kv-scale', '890 bytes/token'),
        ('expert-topk', 'matrix MAC inventory'),
        ('grouped-output', 'matrix MAC inventory'),
    ):
        r = subprocess.run([sys.executable, str(script), '--check', '--mutate', mutation],
                           capture_output=True, text=True)
        assert r.returncode != 0 and expected in r.stderr, (mutation, r.stderr)
        print(f'MUTATION DETECTED: {mutation} (nonzero exit, expected diagnostic)')
    print('PASS: static accounting only; no model trace or RTL execution')


if __name__ == '__main__':
    main()
