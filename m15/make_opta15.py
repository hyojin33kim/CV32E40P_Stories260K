#!/usr/bin/env python3
"""Option A for another head_size: copies opta/run_opta.c, softmax2.h, exp2q.h into m15/opta15 with OPTA_K = fp32(log2(e) / sqrt(head_size)) (the 1/sqrt(head_size)
of the attention scores is folded into OPTA_K; opta/ has head_size 8, Stories260K), generates the int8-weight variant and a host_gen copy that includes them.
usage: m15/make_opta15.py [head_size=48]"""
import re, subprocess, sys
from pathlib import Path
import numpy as np

W = Path(__file__).resolve().parent.parent
hs = int(sys.argv[1]) if len(sys.argv) > 1 else 48
D = W / 'm15' / 'opta15'; D.mkdir(exist_ok=True)
for f in ('run_opta.c', 'softmax2.h', 'exp2q.h'):
    (D / f).write_text((W / 'opta' / f).read_text())
k = np.float32(np.float32(np.log2(np.e)) / np.sqrt(np.float32(hs)))       # fp32(log2e / sqrt(hs)), as test_exp2q.c checks for hs = 8
h = float(k).hex().rstrip('0')
lit = h.replace('0x1.p', '0x1.0p') + 'f'
t = (D / 'exp2q.h').read_text()
m = re.search(r'#define OPTA_K [^\n]*', t)
assert m, 'OPTA_K not found'
(D / 'exp2q.h').write_text(t.replace(m.group(0), f'#define OPTA_K {lit}   /* log2(e)/sqrt({hs}) in fp32, m15/make_opta15.py (opta/ has the head_size 8 value) */'))
subprocess.run(['python3', str(W / 'w8' / 'make_run_w8.py'), str(D / 'run_opta.c'), str(D / 'run_opta_w8.c')], check=True, capture_output=True)
g = (W / 'gen' / 'host_gen.c').read_text()
g = g.replace('"../w8/run_opta_w8.c"', '"opta15/run_opta_w8.c"').replace('"../opta/run_opta.c"', '"opta15/run_opta.c"')
g = g.replace('"../w8/run_w8.c"', '"../w8/run_w8.c"')
(W / 'm15' / 'host_gen15.c').write_text(g)
print(f'head_size {hs}: OPTA_K = {lit} ({float(k):.8f})')
