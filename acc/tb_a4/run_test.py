#!/usr/bin/env python3
"""V-A4: register interface boundaries of gemv_acc and vfu (acc/tb_a4/test_a4.c) on the SoC RTL sim.
usage: acc/tb_a4/run_test.py [scenarios 1..6]     env: TEST_SIM (default obj_soc/Vsoc_top), TEST_OUT
PASS per scenario: finished, no timeout, result words right, no busy after a non-start write, untouched buffer unchanged, register read-back right, no error bit,
and for the busy scenarios (1, 4) the cycles of the disturbed run are within 8 cycles of the undisturbed calibration run."""
import os, struct, subprocess, sys
from pathlib import Path
W = Path(__file__).resolve().parent.parent.parent
O = Path(os.environ.get('TEST_OUT', W / '.scratch' / 'a4')); O.mkdir(parents=True, exist_ok=True)
SIM = os.environ.get('TEST_SIM', str(W / 'obj_soc/Vsoc_top'))
subprocess.run(['env', 'SRC=acc/tb_a4/test_a4.c', f'OUT={O}/test_a4', 'CFLAGS_EXTRA=-O2', str(W / 'build.sh')], cwd=W, check=True, capture_output=True)
elf = (O / 'test_a4.elf').read_bytes()
phoff = struct.unpack_from('<I', elf, 28)[0]; sz, num = struct.unpack_from('<HH', elf, 42)
base = bytearray(0x1020000)
for i in range(num):
    typ, off, va, pa, fs, ms, fl, al = struct.unpack_from('<8I', elf, phoff + i * sz)
    if typ == 1: base[pa:pa + fs] = elf[off:off + fs]
names = {1: 'GEMV write while busy + second start', 2: 'GEMV CTRL without start bit', 3: 'GEMV unused offsets',
         4: 'VFU write while busy + second start', 5: 'VFU CTRL without cmd bits', 6: 'VFU unused offsets'}
rc = 0
for s in [int(a) for a in sys.argv[1:]] or [1, 2, 3, 4, 5, 6]:
    m = bytearray(base); struct.pack_into('<I', m, 0x1afff0, s)
    img, dump = O / f'img{s}.bin', O / f'dump{s}.bin'; img.write_bytes(m)
    r = subprocess.run([SIM, str(img), str(dump), os.environ.get('TEST_MAXCYC', '30000000')], capture_output=True)
    if not dump.exists(): print(f'scenario {s} ({names[s]}): FAIL (no dump)'); rc = 1; continue
    d = dump.read_bytes(); sc, bad, c0, c1, mark, busy, untouched, rb, errs = struct.unpack_from('<9I', d, 0x1aff00)
    ok = mark == 0x600d600d and bad == 0 and busy == 0 and untouched == 0 and rb == 0 and errs == 0
    if s in (1, 4): ok = ok and abs(c1 - c0) <= 8
    print(f"scenario {s} ({names[s]}): result mismatches {bad & 0x7fffffff}{' TIMEOUT' if bad >> 31 else ''}, busy after non-start {busy}, untouched-buffer changes {untouched}, "
          f"register read-back mismatches {rb}, err {errs}, cycles calibration {c0} / scenario {c1} -> {'PASS' if ok else 'FAIL'}")
    rc |= 0 if ok else 1
sys.exit(rc)
