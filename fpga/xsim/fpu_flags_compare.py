#!/usr/bin/env python3
"""Compare the FPU exception flags (V-F2) with the expected flags (fpu_flags_expect.c).
usage: fpu_flags_compare.py <vec.hex> <expect_flags.hex> <cat.txt or -> <tag=flags.hex> [...]     (flags files: one 2-digit hex per line)
Prints "<tag>: <ok>/<total> flags correct", per failing category the count and the first mismatches. Exit status 1 if anything is wrong or missing."""
import sys
vec = [l.split() for l in open(sys.argv[1])]
exp = open(sys.argv[2]).read().split()
cat = open(sys.argv[3]).read().split('\n')[:len(exp)] if sys.argv[3] != '-' else ['?'] * len(exp)
NAMES = [(0x10, 'NV'), (0x08, 'DZ'), (0x04, 'OF'), (0x02, 'UF'), (0x01, 'NX')]
fmt = lambda h: '|'.join(n for m, n in NAMES if int(h, 16) & m) or '-'
bad_total = 0
for spec in sys.argv[4:]:
    tag, path = spec.split('=', 1)
    try: res = open(path).read().split()
    except FileNotFoundError: print(f'{tag}: flags file missing ({path})'); bad_total += 1; continue
    bad = [i for i in range(len(exp)) if i >= len(res) or int(res[i], 16) != int(exp[i], 16)]
    bad_total += len(bad)
    print(f'{tag}: {len(exp) - len(bad)}/{len(exp)} flags correct' + ('' if len(res) == len(exp) else f' (lines {len(res)}, expected {len(exp)})'))
    by = {}
    for i in bad: by.setdefault(cat[i], []).append(i)
    for c, idx in sorted(by.items()):
        print(f'   {c}: {len(idx)} wrong of {sum(1 for x in cat if x == c)}')
        for i in idx[:3]:
            print(f'      #{i} op/a/b/c={" ".join(vec[i][:4])} -> {fmt(res[i]) if i < len(res) else None}, expected {fmt(exp[i])}')
sys.exit(1 if bad_total else 0)
